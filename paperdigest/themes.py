"""관심사를 여러 주제(테마)로 나누거나 이름을 바꿔도 지난 기록이 이어지게 한다.

모은 논문, AI 의 평가, 어디까지 보냈는지는 모두 테마 이름으로 적혀 있다. 그래서 하나이던 관심사를 둘로 나누거나 테마 이름을
고치면, 새 이름에는 지난 논문과 점수가 없어 주간·월간·분기 메일이 비어 버린다. 실행할 때마다 이름이 지난번 그대로인지 보고,
달라졌으면 한 번 이렇게 한다.

  1. 지난 논문(분기 메일이 돌아보는 만큼)을 지금의 관심사와 다시 견주어 새 이름을 붙인다
  2. 없어진 이름마다 그 논문을 가장 많이 잇는 테마(후임)를 정해 보낸 기록을 넘긴다
  3. AI 의 점수와 요약은 논문을 따라간다: 후임에게 그 논문이 있으면 후임에게, 없으면 그 논문을 데려간 테마에게.
     둘 다에 있는 논문의 점수를 새 테마에도 주지는 않는다 (다른 연구에 견준 점수라서. 그 논문은 AI 가 새로 매긴다)
  4. 이미 보낸 메일은 새 이름으로 다시 보내지 않게 적어 둔다
"""

from __future__ import annotations

import datetime as dt
from collections import Counter

from .answer import MAX_TOPICS
from .interests import Interests
from .lang import say
from .match import Matcher
from .models import Paper
from .store import Store

DAYS = 100                                  # 이만큼 지난 논문까지 새 이름을 붙인다 (분기 메일이 돌아보는 기간과 며칠)
HANDLED = ("review", "fallback", "empty")   # 정기 메일을 보냈거나 보낼 것이 없던 상태 (run.send_periodic)


def follow(store: Store, interests: Interests, now: dt.datetime) -> str:
    """테마 이름이 지난 실행과 달라졌으면 기록을 새 이름으로 잇는다. → 무엇을 이었는지 한 줄 (이을 것이 없으면 "")."""
    state, papers = store.state, None
    names = [p.name for p in interests.profiles]
    before = state.get("themes")
    if before is None:                      # 이름을 따로 적어 두지 않던 때(2026-12)의 기록: 남은 자취에서 알아낸다
        papers = store.recent(DAYS)
        before = [*state["daily"], *(n for got in state["periodic"].values() for n in got), *(n for p in papers for n in p.themes)]
    state["themes"] = names
    fresh, gone = [n for n in names if n not in before], [n for n in dict.fromkeys(before) if n not in names]
    if not before or not (fresh or gone):
        return ""
    heirs, homes = _retag(store, interests, store.recent(DAYS) if papers is None else papers, fresh, gone)
    for pid, data in store.reviews():
        if heirs and _move_ratings(data, heirs, homes):
            store.save_review(pid, data)
    _carry_state(state, heirs, fresh, gone, names, now)
    steps = [f"{old or say('(나누기 전)', '(undivided)')} → {new or say('(나누지 않음)', '(undivided)')}" for old, new in heirs.items()]
    steps += [say(f"새 주제 {n}", f"new topic {n}") for n in fresh if n and n not in heirs.values()]
    return say("관심사의 주제가 바뀌어 지난 기록을 이었습니다: ", "The topics in the interests changed, so earlier records were carried over: ") \
        + ", ".join(steps) if steps else ""


def _retag(store: Store, interests: Interests, papers: list[Paper], fresh: list[str], gone: list[str]) -> tuple[dict[str, str], dict[str, list[str]]]:
    """지난 논문에 지금의 테마를 붙인다. → ({없어진 이름: 후임}, {논문 key: 지금의 테마들}).
    없어진 이름의 논문 가운데 절반은 지금의 관심사에도 걸려야 후임을 둔다 (그저 지운 주제에는 후임이 없다)."""
    matchers = {p.name: Matcher(p) for p in interests.profiles}
    names, new = list(matchers), {}
    had, kept, took = Counter(), Counter(), {n: Counter() for n in gone}       # 없어진 이름마다: 있던 논문, 지금도 걸리는 논문, 그것을 잇는 테마들
    for p in papers:
        old = [n for n in gone if n in p.themes]
        new[p.key] = {n: tm for n, m in matchers.items() if (n in fresh or old and n not in p.themes) and (tm := m.evaluate(p))}
        now = [n for n in names if n in new[p.key] or n in p.themes]
        for n in old:
            had[n] += 1
            kept[n] += bool(now)
            took[n].update(now)
    heirs = {n: max(took[n], key=lambda x: (took[n][x], -names.index(x))) for n in gone if kept[n] and kept[n] * 2 >= had[n]}
    changes, homes = {}, {}
    for p in papers:
        themes = {**{n: tm for n, tm in p.themes.items() if n not in heirs}, **new[p.key]}
        for n in heirs:                     # 낱말도 함께 고쳐서 이제 어디에도 걸리지 않는 논문은 후임이 그대로 데려간다
            if n in p.themes and not any(x in themes for x in names):
                themes[heirs[n]] = p.themes[n]
        homes[p.key] = [n for n in names if n in themes]
        if themes != p.themes:
            changes[p.key] = {"themes": {n: tm.to_dict() for n, tm in themes.items()}}
    store.update_papers(changes)
    return heirs, homes


def _move_ratings(data: dict, heirs: dict[str, str], homes: dict[str, list[str]]) -> bool:
    """AI 평가 파일 하나의 점수·요약·핵심 주제를 지금의 테마로 옮긴다. 이미 제 점수가 있으면 그것을 남긴다. → 바뀌었는지."""
    sections = [s for s in data.get("sections") or [] if isinstance(s, dict)]
    moving = [s for s in sections if s.get("theme", "") in heirs]
    out = {s.get("theme", ""): s for s in sections if s not in moving}
    for s in moving:
        heir = heirs[s.get("theme", "")]

        def to(key: str) -> list[str]:
            now = homes.get(key)
            return now if now and heir not in now else [heir]

        def box(name: str, what: str) -> dict | list:
            part = out.setdefault(name, {"theme": name, "scores": {}, "summaries": {}, **({"by": s["by"]} if s.get("by") else {})})
            part[what] = part.get(what) or ([] if what == "topics" else {})
            return part[what]

        for what in ("scores", "summaries"):
            for key, value in (s.get(what) or {}).items():
                for name in to(key):
                    box(name, what).setdefault(key, value)
        for topic in s.get("topics") or []:
            refs = topic["papers"] if isinstance(topic, dict) and isinstance(topic.get("papers"), list) else []
            for name in dict.fromkeys(n for r in refs for n in to(r)):
                if len(box(name, "topics")) < MAX_TOPICS:
                    box(name, "topics").append({**topic, "papers": [r for r in refs if name in to(r)]})
    data["sections"] = list(out.values())
    return bool(moving)


def _carry_state(state: dict, heirs: dict[str, str], fresh: list[str], gone: list[str], names: list[str], now: dt.datetime) -> None:
    """어디까지 보냈는지를 새 이름으로. 새 테마가 이미 지난 메일을 다시 보내지 않게 한다."""
    daily, again = state["daily"], state["daily_again"]
    left = max((daily[n] for n in gone if n in daily), default=max(daily.values(), default=""))
    for n in fresh:
        if day := max((daily[old] for old in heirs if heirs[old] == n and old in daily), default=left):
            daily[n] = day
    for got in state["periodic"].values():
        modes = {old: got[old] for old in gone if (got.get(old) or {}).get("mode") in HANDLED}
        handled = modes or not gone and any((x or {}).get("mode") in HANDLED for x in got.values())
        for n in fresh if handled else []:
            mine = [modes[old] for old in modes if heirs.get(old) == n]
            got[n] = min(mine, key=lambda x: HANDLED.index(x["mode"]), default={"mode": "empty", "at": now.isoformat(timespec="minutes")})
    for holder in (daily, *state["periodic"].values()):
        for old in heirs:
            holder.pop(old, None)
    for pid in list(again):
        again[pid] = [n for n in dict.fromkeys(heirs.get(n, n) for n in again[pid]) if n in names]
        if not again[pid]:
            del again[pid]
