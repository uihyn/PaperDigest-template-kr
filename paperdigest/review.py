"""일일 메일과 정기 메일(주간·월간·분기·반기·연간)의 평가·요약을 AI 와 주고받는다 (AI 의 API 없이, 각자 쓰는 구독이나 무료 채팅으로).

저장소에서 명령을 돌릴 수 있는 AI(Claude 예약 작업, Gemini 의 Antigravity 등)는 이렇게 일한다 (.claude/skills/paper-review/SKILL.md):

  python3 -m paperdigest review pending          요약을 기다리는 메일 (예: daily-2026-12-16, weekly-2026-12-21)
  python3 -m paperdigest review collect          새벽에 오늘 논문을 아직 모으지 않았으면 Actions 를 깨워 모은다 (wake.py)
  python3 -m paperdigest review start <이름>      후보와 기준을 보여 주고 review/<이름>.json 틀을 만든다
      → AI 가 모든 후보의 점수(0~10)와 한 줄 이유를 채운다
  python3 -m paperdigest review check <이름>      점수대로 요약할 논문을 정하고 요약 칸을 더한다
      → AI 가 요약(핵심 결론·주요 결과·내 연구와의 관련성)과 핵심 주제(정기 메일만)를 채운다
  python3 -m paperdigest review check <이름>      '통과'가 나오면 review/<이름>.json 만 자기 작업 갈래(claude/… 등)에 올린다

명령을 돌리지 못하는 AI(ChatGPT 예약 작업, 채팅)는 부탁 글(ask.py)을 읽고, 답(answer.py)을 main 의 review/ 에 파일 하나로 남긴다.

Actions 는 원격 갈래의 review/*.json 을 data 갈래(reviews/)로 옮기고, 요약만 담긴 갈래와 main 의 답 파일은 지운다.
일일 메일은 요약을 기다리지 않는다: 보내는 시각까지 온 요약만 싣고, 늦게 온 요약은 주간 메일의 평가에 이어 쓴다.
다만 명령 없이 온 답은 사람이 붙여 넣었거나 저장을 허락한 것이라, 늦었으면 요약본 메일을 한 번 더 보낸다 (run.send_daily_again).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import answer, periods
from .config import Config, PeriodConfig
from .interests import Interests, Profile
from .lang import many, say
from .match import score_text
from .models import Paper, normalize_title
from .periods import Period, show_date
from .store import DATA_BRANCH, MAIN_BRANCH, Store, commit_onto, git, git_bytes

log = logging.getLogger(__name__)

REVIEW_DIR = "review"
FILL_FLOOR = 4          # 주간 메일에서 최소 편수를 채울 때도 이 점수 아래는 고르지 않는다. 일일 메일은 이 점수부터 요약한다
BASES = ("full_text", "abstract")
SUMMARY_KEYS = ("basis", "conclusions", "results", "relevance")
AI_NAMES = {"Claude": ("claude", "anthropic"), "ChatGPT": ("gpt", "codex", "openai"),
            "Gemini": ("gemini", "antigravity", "google")}
HELPER_DAYS = 35        # 이 안에 제시간에 온 요약이 있으면 그 AI 를 '요즘 쓰는 AI' 로 본다 (월간 메일만 켠 사람도 이어지게)


def ai_name(*hints: object) -> str:
    """요약을 쓴 AI 의 이름 (메일에 'ChatGPT 8/10' 처럼 보임). 앞의 단서(파일의 by, 갈래 이름)부터 보고, 모르는 이름이면 'AI'."""
    for hint in hints:
        text = str(hint or "").lower()
        for name, words in AI_NAMES.items():
            if any(w in text for w in words):
                return name
    return "AI"


def try_again() -> str:
    """읽지 못한 답을 어떻게 다시 받는지."""
    return say("AI 에게 '메일용으로 다시 줘' 라고 해서 나온 상자를 통째로 다시 붙여 넣어 주세요",
               "Say 'Give it to me for the mail again' to the AI and paste the whole box it returns")


def written_by(data: dict | None, theme: str) -> str:
    """이 테마의 평가를 쓴 AI 이름 (테마마다 다른 AI 가 답했으면 섹션에 적혀 있다)."""
    return ai_name((section_data(data, theme) or {}).get("by"), (data or {}).get("by"))


# --------------------------------------------------------------------------- 후보와 고르기


@dataclass
class Section:
    """메일 하나의 테마 하나 (테마를 나누지 않았으면 테마 "")."""

    period: Period
    profile: Profile
    candidates: list[Paper]
    earlier_scores: dict[str, dict] = field(default_factory=dict)      # 앞선(더 짧은 기간의) 메일에서 매긴 점수
    earlier_summaries: dict[str, dict] = field(default_factory=dict)   # 앞선 메일에서 쓴 요약
    full_text: set[str] = field(default_factory=set)                   # 전문을 받아 둔 후보
    total: int = 0                                                     # 이 기간에 모은 논문 모두 (후보는 그 일부일 수 있다)
    same_as: Period | None = None                                      # 논문이 똑같아 이 메일 대신 보내는 더 짧은 메일 (그때 후보는 비어 있다)

    @property
    def theme(self) -> str:
        return self.profile.name

    def keyword_score(self, key: str) -> float:
        p = next((x for x in self.candidates if x.key == key), None)
        return p.match(self.theme).score if p else 0.0


def _breadth(pid: str) -> tuple[int, str]:
    """메일 이름을 좁게 견준 것부터 늘어놓는 차례: 일일 < 주간 < 월간 < 분기 < 반기 < 연간."""
    kind, _, day = pid.partition("-")
    return periods.KINDS.index(kind) if kind in periods.KINDS else -1, day


def _earlier(reviews: list[tuple[str, dict]], theme: str, before: str) -> tuple[dict[str, dict], dict[str, dict]]:
    """앞선 메일의 점수와 요약. 같은 논문이 여럿에 있으면 더 넓게 견준 쪽을 쓴다."""
    scores: dict[str, dict] = {}
    summaries: dict[str, dict] = {}
    for pid, data in sorted(reviews, key=lambda x: _breadth(x[0])):
        if pid == before:
            continue
        for sec in data.get("sections", []):
            if sec.get("theme", "") != theme:
                continue
            for key, v in (sec.get("scores") or {}).items():
                if isinstance(v, dict) and isinstance(v.get("score"), int):
                    scores[key] = {"score": v["score"], "reason": v.get("reason", ""), "from": pid}
            for key, v in (sec.get("summaries") or {}).items():
                if isinstance(v, dict) and v.get("conclusions") and v.get("results"):
                    summaries[key] = dict(v, **{"from": pid})
    return scores, summaries


def section_data(data: dict | None, theme: str) -> dict | None:
    """review 파일에서 이 테마의 섹션."""
    secs = (data or {}).get("sections")
    return next((s for s in secs if isinstance(s, dict) and s.get("theme", "") == theme), None) \
        if isinstance(secs, list) else None


def drafts(repo: Path) -> list[tuple[str, dict]]:
    """작업 폴더에서 방금 쓴 요약 (기록으로 옮겨지기 전). 1월 1일처럼 여러 메일을 잇달아 요약할 때, 앞 메일의 점수와 요약을 다음 메일이 이어 쓴다."""
    out = []
    for path in sorted((repo / REVIEW_DIR).glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if isinstance(data, dict) and isinstance(data.get("sections"), list) and all(isinstance(s, dict) for s in data["sections"]):
            out.append((path.stem, data))
    return out


def _once(papers: list[Paper]) -> list[Paper]:
    """프리프린트가 같은 기간에 학술지에도 실렸으면 학술지 논문만 남긴다 (긴 기간의 메일에 같은 연구가 두 번 실리지 않게)."""
    published = {normalize_title(p.title) for p in papers if not p.preprint}
    return [p for p in papers if not (p.preprint and normalize_title(p.title) in published)]


def _same_mail(cfg: Config, profile: Profile, period: Period, papers: list[Paper]) -> Period | None:
    """같은 날 받는 더 짧은 메일(월간부터) 가운데 논문이 이 메일과 똑같은 것. 프로그램을 쓰기 시작한 지 얼마 안 되면 지난달의 논문이
    지난 분기, 지난 반기, 지난해의 논문 전부라서, 같은 메일이 여러 통 가지 않게 짧은 것 하나만 보낸다."""
    shorter = periods.KINDS[periods.KINDS.index("monthly"):periods.KINDS.index(period.kind)]
    return next((x for x in periods.due_on(period.send_date, cfg)
                 if x.kind in shorter and x.kind in profile.mails and papers and all(x.contains(p.day) for p in papers)), None)


def build_section(store: Store, cfg: Config, profile: Profile, period: Period, data: dict | None = None,
                  fresh: list[tuple[str, dict]] | None = None) -> Section:
    """이 메일의 후보. data(이미 쓴 review 파일)를 주면 거기서 평가한 논문은 꼭 넣는다
    (평가한 뒤에 다른 요약이 도착해 후보 순위가 달라져도 고른 논문이 바뀌지 않게). fresh 는 아직 기록에 없는 다른 메일의 요약(drafts)."""
    papers = _once([p for p in store.papers(period.start, period.end) if profile.name in p.themes])
    papers.sort(key=lambda p: (-p.match(profile.name).score, p.day, p.key))
    if same := _same_mail(cfg, profile, period, papers):
        return Section(period, profile, [], total=len(papers), same_as=same)
    scores, summaries = ({}, {}) if period.kind == "daily" else _earlier(store.reviews() + (fresh or []), profile.name, period.id)
    scored = sorted((p for p in papers if p.key in scores), key=lambda p: -scores[p.key]["score"])      # 같은 점수면 관심사 점수 순 그대로
    unscored = [p for p in papers if p.key not in scores][:cfg.review_candidates]
    rule = cfg.period(period.kind)
    limit = max(cfg.review_candidates, rule.max_picks * 3)
    if rule.only_must_read:            # 꼭 볼 논문은 아무리 많아도 빠뜨리지 않는다
        limit = max(limit, sum(scores[p.key]["score"] >= cfg.must_read_score for p in scored))
    chosen = scored[:limit] + unscored
    reviewed = (section_data(data, profile.name) or {}).get("scores") or {}
    have = {p.key for p in chosen}
    chosen += [p for p in papers if p.key in reviewed and p.key not in have]
    return Section(period, profile, chosen, earlier_scores=scores, earlier_summaries=summaries,
                   full_text={p.key for p in chosen if store.has_fulltext(p.key)}, total=len(papers))


def build_sections(store: Store, cfg: Config, interests: Interests, period: Period,
                   data: dict | None = None, fresh: list[tuple[str, dict]] | None = None) -> list[Section]:
    out = []
    for profile in interests.profiles:
        if period.kind not in profile.mails:
            continue
        sec = build_section(store, cfg, profile, period, data, fresh)
        if sec.candidates:
            out.append(sec)
    return out


def reading_list(sec: Section, limit: int) -> list[Paper]:
    """전문을 받아 두면 좋은 논문: 앞서 FILL_FLOOR 점 이상 받은 논문(점수 순)과 아직 점수가 없는 논문(관심사 점수 순)을
    limit 편씩. 이미 전문을 읽고 요약한 논문은 뺀다."""
    def score(p: Paper) -> int:
        return sec.earlier_scores[p.key]["score"]

    scored = sorted((p for p in sec.candidates if p.key in sec.earlier_scores), key=lambda p: -score(p))
    again = [p for p in scored if score(p) >= FILL_FLOOR][:limit]
    fresh = [p for p in sec.candidates if p.key not in sec.earlier_scores][:limit]
    return [p for p in again if sec.earlier_summaries.get(p.key, {}).get("basis") != "full_text"] + fresh


def _ranked(section: Section, scores: dict[str, int]) -> list[str]:
    """점수를 매긴 후보, 점수 높은 순 (같으면 관심사 점수 순)."""
    keys = [p.key for p in section.candidates if isinstance(scores.get(p.key), int)]
    return sorted(keys, key=lambda k: (-scores[k], -section.keyword_score(k), k))


def choose(section: Section, scores: dict[str, int], rule: PeriodConfig, threshold: int) -> list[str]:
    """점수대로 꼭 볼 논문: 기준 이상을 최대 편수까지, 모자라면 다음 점수 순으로 최소 편수까지 (FILL_FLOOR 이상만).
    꼭 볼 논문만 싣는 메일은 최소 편수가 0 이라 채우지 않는다."""
    ranked = _ranked(section, scores)
    picks = [k for k in ranked if scores[k] >= threshold][:rule.max_picks]
    if len(picks) < rule.min_picks:   # 기준 이상이 모자라면 (점수 순이라 기준 이상은 이미 앞에 있음)
        picks = [k for k in ranked if scores[k] >= FILL_FLOOR][:rule.min_picks]
    return picks


def could_be_picked(period: Period, cfg: Config) -> int:
    """앞선 점수가 이만큼은 되어야 이번 메일에서 요약할 논문이 될 수 있다 (그 아래는 읽을거리를 주지 않는다).
    꼭 볼 논문만 싣는 메일은 기준 바로 아래부터: 그 기간 전체와 견줘 올릴 수 있는 논문까지."""
    return cfg.must_read_score - 1 if cfg.period(period.kind).only_must_read else FILL_FLOOR


def related_floor(cfg: Config) -> int:
    """일일 메일에서 '관련 논문'으로 요약하는 가장 낮은 점수."""
    return min(FILL_FLOOR, cfg.must_read_score)


def picks_of(section: Section, sec_data: dict, cfg: Config) -> list[str]:
    """review 파일의 점수로 정한 요약할 논문. 정기 메일은 꼭 볼 논문만, 일일 메일은 관련 논문과 주목 저자의 논문까지
    (주목 저자는 사용자가 소식을 받겠다고 적은 사람이므로 주제가 달라도 무엇을 냈는지는 알려 준다)."""
    scores, rule = scores_of(sec_data), cfg.period(section.period.kind)
    if section.period.kind != "daily":
        return choose(section, scores, rule, cfg.must_read_score)
    noted = {p.key for p in section.candidates if p.match(section.theme).noted}
    return [k for k in _ranked(section, scores) if scores[k] >= related_floor(cfg) or k in noted][:rule.max_picks]


def scores_of(sec_data: dict) -> dict[str, int]:
    out = {}
    for key, v in (sec_data.get("scores") or {}).items():
        if isinstance(v, dict) and isinstance(v.get("score"), int) and not isinstance(v.get("score"), bool) and not skipped(v):
            out[key] = v["score"]
    return out


def with_earlier(section: Section, sec_data: dict) -> dict:
    """정기 메일에 실을 평가: 이 메일의 평가에 없는 후보(그 뒤에 후보가 됐거나 AI 가 건너뛴 논문)는 앞선 메일의 점수와 요약으로 채운다."""
    rated, earlier, written = scores_of(sec_data), section.earlier_scores, section.earlier_summaries
    missing = [p.key for p in section.candidates if p.key in earlier and p.key not in rated]
    return dict(sec_data, scores={**(sec_data.get("scores") or {}), **{k: earlier[k] for k in missing}},
                summaries={**{k: _carried(written[k]) for k in missing if k in written}, **(sec_data.get("summaries") or {})})


def skipped(cell: object) -> bool:
    """AI 의 안전장치가 글을 멈춰서 건너뛴 칸인지: 점수나 요약 자리에 {"skip": true} 라고 적는다."""
    return isinstance(cell, dict) and cell.get("skip") is True


def without_skipped(data: dict) -> dict:
    """기록에 남길 모양: 건너뛴 칸을 빼면 메일에 '평가 전'이나 요약 없는 논문으로 실리고, 점수가 없는 논문은 다음 정기 메일의 후보가 된다."""
    def rest(sec: dict, part: str) -> dict:
        return {k: v for k, v in (sec.get(part) or {}).items() if not skipped(v)}

    return dict(data, sections=[dict(s, scores=rest(s, "scores"), summaries=rest(s, "summaries")) for s in data["sections"]])


# --------------------------------------------------------------------------- 검사


def _strings(value, lo: int, hi: int, name: str, key: str, problems: list[str], max_len: int = 400) -> None:
    if not isinstance(value, list) or not all(isinstance(x, str) and x.strip() for x in value):
        problems.append(say(f"{key}: {name} 은(는) 비어 있지 않은 문장들의 목록이어야 합니다.",
                            f"{key}: {name} must be a list of non-empty sentences."))
        return
    if not lo <= len(value) <= hi:
        problems.append(say(f"{key}: {name} 은(는) {lo}~{hi}개여야 합니다 (지금 {len(value)}개).",
                            f"{key}: {name} needs {lo}–{hi} entries (now {len(value)})."))
    for x in value:
        if len(x) > max_len:
            problems.append(say(f"{key}: {name} 의 문장이 너무 깁니다 ({len(x)}자, {max_len}자 이하로).",
                                f"{key}: a sentence in {name} is too long ({len(x)} characters; keep it to {max_len} or "
                                "fewer)."))


def _carried(earlier: dict) -> dict:
    """앞선 메일에서 쓴 요약을 이번 메일로 옮길 때 가져갈 칸."""
    return {k: earlier[k] for k in SUMMARY_KEYS if k in earlier}


def validate(data: dict, sections: list[Section], cfg: Config, fill: bool = False) -> tuple[list[str], list[str]]:
    """review 파일 검사. → (고칠 점, 알림). fill=True 면(AI 가 쓰는 중) 요약할 논문의 요약 칸을 data 에 더한다."""
    problems: list[str] = []
    notes: list[str] = []
    if not isinstance(data, dict) or not isinstance(data.get("sections"), list):
        return [say("파일 맨 위에 \"sections\": [...] 가 있어야 합니다. review start 로 틀을 다시 만드세요.",
                    "The top of the file needs \"sections\": [...]. Make a fresh template with review start.")], notes
    if fill and not str(data.get("by") or "").strip():
        problems.append(say("by 에 이 요약을 쓰는 AI 이름을 적으세요 (Claude, ChatGPT, Gemini). 메일의 점수 앞에 보입니다.",
                            "Put the name of the AI writing this summary in by (Claude, ChatGPT, Gemini). It appears in "
                            "front of the scores in the mail."))
    by_theme = {s.get("theme", ""): s for s in data["sections"] if isinstance(s, dict)}
    for sec in sections:
        name = say(f"[테마 {sec.theme}] ", f"[Theme {sec.theme}] ") if sec.theme else ""
        sd = by_theme.get(sec.theme)
        if sd is None:
            problems.append(say(f"{name}이 테마의 섹션이 없습니다. review start 로 틀을 다시 만드세요.",
                                f"{name}The section for this theme is missing. Make a fresh template with review start."))
            continue
        daily = sec.period.kind == "daily"
        papers = {p.key: p for p in sec.candidates}
        raw_scores = sd.get("scores") or {}
        # 요약을 쓴 뒤에 후보가 된 논문은 (받는 쪽에서 볼 때) 틀에 없다: 그 논문만 '평가 전'으로 두고 나머지는 살린다
        absent = set() if fill or not any(k in raw_scores for k in papers) else {k for k in papers if k not in raw_scores}
        for key in sorted(absent):
            notes.append(say(f"{name}{key}: 평가한 뒤에 들어온 후보라 점수 없이 둡니다.",
                             f"{name}{key}: became a candidate after the rating, so it stays without a score."))
        unrated = [k for k in papers if skipped(raw_scores.get(k))]
        for key in unrated:
            notes.append(say(f"{name}{key}: 평가를 건너뛰어 점수 없이 싣습니다.", f"{name}{key}: skipped, so it goes out without a score."))
        cand_keys = [k for k in papers if k not in absent and k not in unrated]
        for key in cand_keys:
            v = raw_scores.get(key)
            if not isinstance(v, dict) or not isinstance(v.get("score"), int) or isinstance(v.get("score"), bool) \
                    or not 0 <= v["score"] <= 10:
                problems.append(say(f"{name}{key}: score 에 0~10 정수를 넣으세요.",
                                    f"{name}{key}: put a whole number from 0 to 10 in score."))
            elif not str(v.get("reason", "")).strip():
                problems.append(say(f"{name}{key}: reason 에 한 줄 이유를 넣으세요.", f"{name}{key}: put a one-line reason in reason."))
        for key in raw_scores:
            if key not in papers:
                notes.append(say(f"{name}{key}: 후보가 아니라 무시합니다.", f"{name}{key}: not a candidate, so it is ignored."))
        scores = scores_of(sd)
        if any(k not in scores for k in cand_keys):
            continue   # 점수를 다 채운 뒤에 요약할 논문을 정한다
        picks = picks_of(sec, sd, cfg)
        summaries = sd.setdefault("summaries", {}) if fill else (sd.get("summaries") or {})
        for key in picks:
            s = summaries.get(key)
            must = not daily or scores[key] >= cfg.must_read_score
            want = 5 if must else 3      # 권하는 주요 결과 수
            if skipped(s):
                notes.append(say(f"{name}{key}: 요약을 건너뛰어 점수와 초록에서 고른 문장으로 싣습니다.",
                                 f"{name}{key}: summary skipped, so it goes out with its score and sentences from the abstract."))
                continue
            if not isinstance(s, dict):
                if fill:
                    earlier = sec.earlier_summaries.get(key)
                    summaries[key] = (_carried(earlier) if earlier else
                                      {"basis": "", "conclusions": [], "results": [], "relevance": []})
                    if earlier:
                        notes.append(say(f"{name}{key}: {earlier.get('from')} 의 요약을 옮겨 두었습니다 (고쳐도 됩니다).",
                                         f"{name}{key}: copied in the summary from {earlier.get('from')} (you may edit it)."))
                what = (say("꼭 볼 논문", "a must-read paper") if must
                        else say("관련 논문", "a related paper") if scores[key] >= related_floor(cfg)
                        else say("주목 저자의 논문", "a paper by an author you follow"))
                problems.append(say(f"{name}{key}: {what}입니다. summaries 에 요약을 채우세요 (주요 결과 {want}개).",
                                    f"{name}{key}: this is {what}. Fill in its summary in summaries ({want} main results)."))
                continue
            if s.get("basis") not in BASES:
                problems.append(say(f"{name}{key}: basis 는 \"full_text\"(전문을 읽음) 또는 \"abstract\"(초록만) 입니다.",
                                    f"{name}{key}: basis is either \"full_text\" (you read the full text) or \"abstract\" "
                                    "(abstract only)."))
            # 초록도 전문도 없는 논문: 지어내지 않도록 결론·결과를 비워 두어도 된다
            blind = not papers[key].abstract and s.get("basis") != "full_text"
            for field_name, lo, hi, what in (
                    ("conclusions", 0 if blind else 1, 3, say("conclusions(핵심 결론)", "conclusions (key conclusions)")),
                    ("results", 0 if blind else 3, 5, say("results(주요 결과)", "results (main results)")),
                    ("relevance", 1, 2, say("relevance(내 연구와의 관련성)", "relevance (how it relates to my research)"))):
                _strings(s.get(field_name), lo, hi, what, f"{name}{key}", problems)
            if isinstance(s.get("results"), list) and 3 <= len(s["results"]) < want:
                notes.append(say(f"{name}{key}: 주요 결과는 {want}개를 권합니다 (지금 {len(s['results'])}개).",
                                 f"{name}{key}: {want} main results are recommended (now {len(s['results'])})."))
            if s.get("basis") == "abstract" and key in sec.full_text:
                notes.append(say(f"{name}{key}: 전문을 받아 두었습니다. 읽고 요약을 고친 뒤 basis 를 \"full_text\" 로 바꾸기를 권합니다.",
                                 f"{name}{key}: the full text is saved. Please read it, revise the summary and change basis "
                                 "to \"full_text\"."))
        for key in summaries:
            if key not in picks:
                notes.append(say(f"{name}{key}: 요약할 논문으로 뽑히지 않아 이 요약은 메일에 나오지 않습니다.",
                                 f"{name}{key}: not picked for a summary, so this summary will not appear in the mail."))
        topics = sd.get("topics")
        groupable = cand_keys
        if cfg.period(sec.period.kind).only_must_read:     # 싣는 논문으로만 묶는다. 이미 온 요약은 그 밖의 논문이 섞였어도 받고, 메일에서 뺀다
            must_read = [k for k in cand_keys if scores[k] >= cfg.must_read_score]
            groupable = must_read if fill or len(must_read) < 2 else cand_keys
        if len(groupable) >= 2 and not daily:     # 일일 메일에는 핵심 주제가 없다
            if not isinstance(topics, list) or not 1 <= len(topics) <= 5:
                problems.append(say(f"{name}topics(핵심 주제)를 2~4개 쓰세요 (최대 5개).",
                                    f"{name}Write 2–4 topics (key topics), 5 at most."))
            else:
                for i, t in enumerate(topics, 1):
                    if not isinstance(t, dict) or not str(t.get("name", "")).strip() or \
                            not str(t.get("summary", "")).strip():
                        problems.append(say(f"{name}topics {i}번째: name(이름)과 summary(한두 문장)를 채우세요.",
                                            f"{name}topics, no. {i}: fill in name and summary (one or two sentences)."))
                        continue
                    refs = t.get("papers") or []
                    if not isinstance(refs, list) or not refs or any(r not in groupable for r in refs):
                        problems.append(say(f"{name}topics {i}번째: papers 에 이 주제에 속한 {'후보' if groupable is cand_keys else '꼭 볼 논문'} id 를 "
                                            "적으세요.",
                                            f"{name}topics, no. {i}: list the ids of the "
                                            f"{'candidates' if groupable is cand_keys else 'must-read papers'} that belong to "
                                            "this topic in papers."))
        if fill:
            sd["picks"] = picks
    if not problems and sections and not any(scores_of(s) for s in by_theme.values()):
        problems.append(say("평가한 논문이 하나도 없습니다. 이 파일은 올리지 마세요 (메일은 초록에서 고른 문장으로 나갑니다).",
                            "No paper was rated. Do not push this file (the mail goes out with sentences from the abstracts)."))
    return problems, notes


# --------------------------------------------------------------------------- 파일


def skeleton(period: Period, sections: list[Section], existing: dict | None = None) -> dict:
    old = {s.get("theme", ""): s for s in (existing or {}).get("sections", []) if isinstance(s, dict)}
    by = (existing or {}).get("by") or ""
    if not by and os.environ.get("CLAUDECODE"):       # Claude Code 안이면 묻지 않고 채운다
        by = say("Claude 예약 작업", "Claude scheduled task")
    out = {"period": period.id, "kind": period.kind,
           "range": f"{period.start.isoformat()} ~ {period.end.isoformat()}", "by": by, "sections": []}
    for sec in sections:
        prev = old.get(sec.theme, {})
        prev_scores = prev.get("scores") or {}
        scores = {}
        for p in sec.candidates:
            if isinstance(prev_scores.get(p.key), dict):
                scores[p.key] = prev_scores[p.key]
            elif p.key in sec.earlier_scores:
                e = sec.earlier_scores[p.key]
                scores[p.key] = {"score": e["score"], "reason": e["reason"], "from": e["from"]}
            else:
                scores[p.key] = {"score": None, "reason": ""}
        out["sections"].append({"theme": sec.theme, "scores": scores, "summaries": prev.get("summaries") or {}})
        if prev.get("by"):
            out["sections"][-1]["by"] = prev["by"]
        if period.kind != "daily":
            out["sections"][-1]["topics"] = prev.get("topics") or []
    return out


def review_file(repo: Path, period_id: str) -> Path:
    return repo / REVIEW_DIR / f"{period_id}.json"


# --------------------------------------------------------------------------- 일일 메일에 실을 결과


def daily_results(store: Store, cfg: Config, profile: Profile, papers: list[Paper]) -> dict[str, dict]:
    """일일 메일에 실을 AI 평가: {논문 key: {"score", "reason", "summary", "by"}}. 논문을 모은 날의 요약(daily-<날짜>)에서
    찾으므로 며칠 치를 모아 보내도 된다. 요약하지 않은 논문은 summary 가 None, 평가 전인 논문은 빠진다."""
    out: dict[str, dict] = {}
    if not cfg.daily_reviewed:
        return out
    for day in sorted({p.day for p in papers if p.day}):
        period = periods.daily(dt.date.fromisoformat(day))
        data = store.review(period.id)
        sd = section_data(data, profile.name)
        if sd is None:
            continue
        sec = build_section(store, cfg, profile, period, data)
        picks, by = picks_of(sec, sd, cfg), written_by(data, profile.name)
        for key, score in scores_of(sd).items():
            out[key] = {"score": score, "reason": str(sd["scores"][key].get("reason", "")),
                        "summary": (sd.get("summaries") or {}).get(key) if key in picks else None, "by": by}
    shown = {p.key for p in papers}
    return {k: v for k, v in out.items() if k in shown}


def helper(store: Store, today: dt.date, days: int = HELPER_DAYS, kinds: tuple[str, ...] = periods.KINDS) -> str:
    """요즘 메일 시각에 맞춰 요약을 보내오는 AI 의 이름, 없으면 "". 메일이 나간 뒤에 온 요약은 치지 않는다.
    이름이 있으면 정기 메일은 그 요약을 저녁까지 기다리고, 일일 메일은 오늘 요약이 빠진 까닭을 한 줄 적는다."""
    latest = ("", "")
    for pid, data in store.reviews():
        kind, _, day = pid.partition("-")
        on_time = not store.state["reviews"].get(pid, {}).get("late")
        if kind in kinds and on_time and (today - dt.timedelta(days=days)).isoformat() <= day \
                <= (today + dt.timedelta(days=1)).isoformat():
            latest = max(latest, (day, ai_name(data.get("by"))))
    return latest[1]


def last_label(store: Store, today: dt.date) -> str:
    """점검에 보일 한 줄: 마지막으로 온 요약과 그것을 쓴 AI ("" 면 온 적 없음)."""
    got = [(day, pid, data) for pid, data in store.reviews() for _, _, day in [pid.partition("-")]]
    if not got:
        return ""
    day, pid, data = max(got, key=lambda x: x[:2])
    by, name, when = ai_name(data.get("by")), periods.parse_id(pid).name, show_date(min(dt.date.fromisoformat(day), today))
    late = store.state["reviews"].get(pid, {}).get("late")
    return (say(f"{by} · 마지막 {name} 요약 {when}", f"{by} · last: {name} summaries, {when}")
            + (say(" (메일이 나간 뒤에 옴)", " (arrived after the mail had gone out)") if late else ""))


# --------------------------------------------------------------------------- 채팅 답


def _place(sections: list[Section], theme: str, name: str) -> tuple[str, str] | None:
    """답에 적힌 논문 하나 → (테마, 후보 id). 'MED:' 를 빼먹거나 'PMID 41500001' 처럼 적은 것도 알아본다.
    테마를 적지 않았거나 모르는 테마면 그 논문이 한 테마에만 후보로 있을 때 받는다."""
    number = name.upper().replace(" ", ":").rsplit(":", 1)[-1]
    found = [(sec.theme, p.key) for sec in sections for p in sec.candidates
             if p.key == name or p.key.rsplit(":", 1)[-1].upper() == number]
    named = [x for x in found if x[0].casefold() == theme.casefold()]
    return named[0] if named else found[0] if len(found) == 1 else None


def from_answer(ans: answer.Answer, period: Period, sections: list[Section], existing: dict | None,
                cfg: Config) -> dict | None:
    """채팅 답을 review 파일 모양으로. 답에 없는 논문은 앞선 메일의 점수·요약이 있으면 이어 쓰고, 없으면 평가 전으로 둔다.
    모든 후보에 앞선 점수가 있는 테마는 답이 비어 있어도 '그대로 쓰라'는 뜻으로 본다. 답이 다루지 않은 테마는 existing(먼저 온 답)의
    것을 남긴다. 후보를 하나도 다루지 않은 답이면 None."""
    data = skeleton(period, sections, existing)
    data["by"] = by = ai_name(ans.by)
    by_theme = {sd["theme"]: sd for sd in data["sections"]}
    topics: dict[str, list[dict]] = {}
    answered = set()
    for r in ans.papers:
        if place := _place(sections, r.theme, r.id):
            theme, key = place
            by_theme[theme]["scores"][key] = {"score": r.score, "reason": r.reason}
            if r.summary:
                by_theme[theme]["summaries"][key] = r.summary
            answered.add(theme)
    for t in ans.topics if period.kind != "daily" else []:
        if refs := [place for x in t["papers"] if (place := _place(sections, t["theme"], x))]:
            theme = refs[0][0]
            topics.setdefault(theme, []).append({"name": t["name"], "summary": t["summary"],
                                                 "papers": [key for where, key in refs if where == theme]})
            answered.add(theme)
    kept = []
    for sec in sections:
        sd = by_theme[sec.theme]
        if not section_data(existing, sec.theme) and all(p.key in sec.earlier_scores for p in sec.candidates):
            answered.add(sec.theme)
        sd["scores"] = {k: v for k, v in sd["scores"].items() if isinstance(v.get("score"), int)}
        if not sd["scores"]:
            answered.discard(sec.theme)
        if sec.theme in answered:
            sd["by"] = by
            for key in picks_of(sec, sd, cfg):
                if key not in sd["summaries"] and key in sec.earlier_summaries:
                    sd["summaries"][key] = _carried(sec.earlier_summaries[key])
            if sec.theme in topics:
                sd["topics"] = topics[sec.theme][:answer.MAX_TOPICS]
        if sec.theme in answered or section_data(existing, sec.theme):
            kept.append(sd)
    data["sections"] = kept
    return data if answered else None


# --------------------------------------------------------------------------- 원격 갈래에 올라온 요약


def fetch_branches(repo: Path) -> list[str]:
    """요약이 올라올 수 있는 원격 갈래 (기록용 data 는 뺌). 작업 갈래의 이름은 AI 마다 다르다 (claude/…, codex/… 등)."""
    listed = git("ls-remote", "--heads", "origin", cwd=repo, check=False).stdout.splitlines()
    names = [line.split("\trefs/heads/", 1)[1] for line in listed if "\trefs/heads/" in line]
    names = [n for n in names if n != DATA_BRANCH]
    if names:
        shallow = git("rev-parse", "--is-shallow-repository", cwd=repo, check=False).stdout.strip() == "true"
        git("fetch", "-q", "--no-tags", *(["--depth=50"] if shallow else []), "origin",
            *(f"+refs/heads/{n}:refs/remotes/origin/{n}" for n in names), cwd=repo, check=False)
    return names


def _files(repo: Path, branch: str) -> dict[str, str]:
    """갈래 안의 review/<이름>.json → {경로: blob id}."""
    out = git("ls-tree", "-r", f"refs/remotes/origin/{branch}", "--", f"{REVIEW_DIR}/", cwd=repo, check=False)
    found = {}
    for line in out.stdout.splitlines():
        info, _, path = line.partition("\t")
        if path.endswith(".json") and path.count("/") == 1:
            found[path] = info.split()[2]
    return found


def _text(repo: Path, blob: str) -> str:
    return git_bytes(repo, "cat-file", "blob", blob).stdout.decode("utf-8", "replace")


def only_reviews(repo: Path, branch: str) -> bool:
    """갈래가 main 과 견줘 review/ 파일만 바꿨는지 (그래야 지워도 안전)."""
    diff = git("diff", "--name-only", f"refs/remotes/origin/{MAIN_BRANCH}...refs/remotes/origin/{branch}", cwd=repo, check=False)
    if branch == MAIN_BRANCH or diff.returncode != 0:
        return False
    files = [f for f in diff.stdout.split("\n") if f.strip()]
    return bool(files) and all(f.startswith(f"{REVIEW_DIR}/") for f in files)


def pushed_reviews(repo: Path) -> set[str]:
    return {Path(path).stem for branch in fetch_branches(repo) for path in _files(repo, branch)}


def mailed(store: Store, period: Period, theme: str) -> bool:
    """이 테마의 메일이 (요약 없이라도) 이미 나갔는지."""
    if period.kind == "daily":
        return store.state["daily"].get(theme, "") >= period.send_date.isoformat()
    return store.state["periodic"].get(period.id, {}).get(theme, {}).get("mode") in ("review", "fallback")


@dataclass
class Arrivals:
    """이번 실행에서 원격 갈래에서 받은 것."""
    taken: dict[str, str] = field(default_factory=dict)         # 옮긴 요약 {메일 이름: 쓴 AI}
    broken: list[str] = field(default_factory=list)             # 읽지 못한 답 (한 번 알리고 지움)
    flawed: list[str] = field(default_factory=list)             # 검사를 통과하지 못한 요약 (갈래에 두고, 고쳐 올리면 다시 봄)
    branches: dict[str, str] = field(default_factory=dict)      # 다 옮겨서 지울 갈래 {이름: 읽었을 때의 커밋}
    files: dict[str, str] = field(default_factory=dict)         # main 에서 지울 답 {경로: 읽었을 때의 blob}


def import_reviews(repo: Path, store: Store, cfg: Config, interests: Interests, now: dt.datetime) -> Arrivals:
    """원격 갈래의 요약을 data 갈래의 기록으로 옮긴다. 원격에서 지우는 일은 기록을 올린 뒤에 clean_up 이 한다."""
    got = Arrivals()
    for branch in fetch_branches(repo):
        found = _files(repo, branch)
        if not found:
            continue
        settled = True
        for path, blob in found.items():
            text = _text(repo, blob)
            digest = hashlib.sha256(f"{path}\n{text}".encode("utf-8")).hexdigest()[:16]
            if digest not in store.state["taken"]:
                if not _take(store, cfg, interests, now, branch, Path(path).stem, text, got):
                    settled = False
                    continue
                store.state["taken"][digest] = now.date().isoformat()
            if branch == MAIN_BRANCH:
                got.files[path] = blob
        if settled and only_reviews(repo, branch):
            got.branches[branch] = git("rev-parse", f"refs/remotes/origin/{branch}", cwd=repo, check=False).stdout.strip()
    return got


def _take(store: Store, cfg: Config, interests: Interests, now: dt.datetime, branch: str, name: str, text: str,
          got: Arrivals) -> bool:
    """파일 하나를 기록으로 옮긴다. → 다 봤는지 (False 면 갈래에 두고 다음 실행에서 다시 본다).
    모양이 어긋난 파일 하나 때문에 메일 보내기까지 멈추지 않게, 여기서 생긴 문제는 모두 got 에 적는다."""
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if branch == MAIN_BRANCH or not isinstance(data, dict) or "sections" not in data:
        _take_answers(store, cfg, interests, now, name, text, got)
        return True
    try:
        period = periods.parse_id(name)
        if store.review(name) == data:
            return True
        problems, _ = validate(data, build_sections(store, cfg, interests, period, data), cfg)
    except Exception as e:
        problems = [say(f"읽지 못했습니다: {e}", f"Could not read it: {e}")]
    if problems:
        log.warning(say("%s 의 %s 요약에 고칠 점이 있어 옮기지 않았습니다:\n  %s",
                        "On branch %s, the summary %s has problems, so it was not taken in:\n  %s"),
                    branch, name, "\n  ".join(problems[:10]))
        got.flawed.append(say(f"{branch} 갈래의 {name} 요약에 고칠 점이 {len(problems)}개 있어 메일에 싣지 못했습니다 (예: {problems[0]})",
                              f"The summary {name} on the branch {branch} has {many(len(problems), 'problem')}, so it could "
                              f"not go into the mail (for example: {problems[0]})"))
        return False
    data = without_skipped(data)
    data["by"] = str(data.get("by") or ai_name(branch))
    _save(store, now, period, data, [s.get("theme", "") for s in data["sections"]], got)
    return True


def _take_answers(store: Store, cfg: Config, interests: Interests, now: dt.datetime, name: str, text: str, got: Arrivals) -> None:
    """명령 없이 온 답 (파일 하나에 메일이 여럿일 수 있다): 너그럽게 읽고, 읽지 못하면 한 번만 알린다."""
    try:
        answers = answer.parse(text, name)
    except answer.AnswerError as e:
        got.broken.append(say(f"{REVIEW_DIR}/{name}.json 의 답을 메일로 옮기지 못했습니다: {e}. {try_again()}",
                              f"Could not turn the answer in {REVIEW_DIR}/{name}.json into a mail: {e}. {try_again()}"))
        return
    for ans in sorted(answers, key=lambda a: _breadth(a.period)):       # 일일부터: 주간은 방금 받은 일일의 점수와 요약을 이어 쓴다
        try:
            _take_answer(store, cfg, interests, now, ans, got)
        except Exception as e:
            log.info(say("%s 의 답을 옮기지 못했습니다", "Could not take in the answer in %s"), name, exc_info=True)
            got.broken.append(say(f"{ans.period or name} 의 답을 메일로 옮기지 못했습니다: {e}. {try_again()}",
                                  f"Could not turn the answer for {ans.period or name} into a mail: {e}. {try_again()}"))


def _take_answer(store: Store, cfg: Config, interests: Interests, now: dt.datetime, ans: answer.Answer, got: Arrivals) -> None:
    period = periods.parse_id(ans.period)
    before = store.review(period.id)
    data = from_answer(ans, period, build_sections(store, cfg, interests, period, before), before, cfg)
    if data is None and not (ans.papers or ans.topics):      # 평가할 논문이 없다는 답
        return
    if data is None:
        raise answer.AnswerError(say("이 메일의 후보 논문에 매긴 점수가 없습니다", "there are no scores for the candidate papers of this mail"))
    themes = [s["theme"] for s in data["sections"] if s != section_data(before, s["theme"])]
    if not themes:          # 이미 받은 답과 같다
        return
    for theme in themes:
        if mailed(store, period, theme) and period.kind == "daily":      # 이미 보낸 날의 답: 요약본을 한 번 더 (run.send_daily_again)
            again = store.state["daily_again"].setdefault(period.id, [])
            again += [theme] if theme not in again else []
        elif mailed(store, period, theme):                              # 정기 메일은 후보 메일만 나간 것처럼 되돌리면 요약본이 나간다
            store.state["periodic"][period.id][theme]["mode"] = "fallback"
    _save(store, now, period, data, themes, got)


def _save(store: Store, now: dt.datetime, period: Period, data: dict, themes: list[str], got: Arrivals) -> None:
    late = any(mailed(store, period, t) for t in themes)
    store.save_review(period.id, data)
    store.state["reviews"][period.id] = {"at": now.isoformat(timespec="minutes"), **({"late": True} if late else {})}
    got.taken[period.id] = ai_name(data.get("by"))
    log.info(say("%s 요약을 옮겼습니다: %s", "Took in the %s summary: %s"), got.taken[period.id], period.id)


def clean_up(repo: Path, got: Arrivals) -> None:
    """기록으로 다 옮긴 것을 원격에서 지운다. 읽은 뒤에 새로 올라온 것이 있으면(일일을 먼저, 주간을 나중에 올릴 때) 두고 다음 실행에 맡긴다."""
    for name, seen in got.branches.items():
        if git("push", "-q", f"--force-with-lease=refs/heads/{name}:{seen}", "origin", f":refs/heads/{name}",
               cwd=repo, check=False).returncode == 0:
            log.info(say("요약만 담긴 갈래를 지웠습니다: %s", "Deleted a branch that held only summaries: %s"), name)
    for attempt in range(1, 4):
        if not got.files:
            return
        if attempt > 1:
            time.sleep(3 * attempt)       # 그 사이 누가 main 을 고쳤으면 다시 받아서 지운다
            git("fetch", "-q", "--no-tags", "origin", f"+refs/heads/{MAIN_BRANCH}:refs/remotes/origin/{MAIN_BRANCH}",
                cwd=repo, check=False)
        there = _files(repo, MAIN_BRANCH)
        gone = {path: None for path, blob in got.files.items() if there.get(path) == blob}
        if not gone:
            return
        base = git("rev-parse", f"refs/remotes/origin/{MAIN_BRANCH}", cwd=repo).stdout.strip()
        commit = commit_onto(repo, base, gone, say("메일로 옮긴 요약 지움: ", "Remove summaries already taken in: ")
                             + ", ".join(Path(p).stem for p in gone))
        if git("push", "-q", "origin", f"{commit}:refs/heads/{MAIN_BRANCH}", cwd=repo, check=False).returncode == 0:
            log.info(say("main 에 있던 답을 기록으로 옮기고 지웠습니다: %s",
                         "Moved the answers on main into the records and deleted them: %s"), ", ".join(gone))
            return
    log.warning(say("main 의 %s/ 에 있는 답을 지우지 못했습니다. 기록에는 옮겼으니 직접 지워도 됩니다.",
                    "Could not delete the answers in %s/ on main. They are already in the records, so you may delete them "
                    "yourself."), REVIEW_DIR)


# --------------------------------------------------------------------------- 저장소에서 일하는 AI 가 쓰는 명령


def _status(store: Store, period: Period) -> dict:
    return store.state["periodic"].get(period.id, {})


def pending(repo: Path, store: Store, cfg: Config, interests: Interests, today: dt.date,
            collecting: bool = False) -> list[tuple[Period, list[Section]]]:
    """요약을 기다리는 메일 가운데 아직 아무도 올리지 않은 것 (waiting 참고)."""
    return waiting(store, cfg, interests, today, skip=pushed_reviews(repo), collecting=collecting)


def waiting(store: Store, cfg: Config, interests: Interests, today: dt.date, skip: set[str] | frozenset[str] = frozenset(),
            collecting: bool = False, sent_too: bool = False) -> list[tuple[Period, list[Section]]]:
    """요약을 기다리는 메일, 먼저 할 것부터 (일일은 보내는 시각까지 와야 실리므로 맨 앞).
    collecting: 오늘 논문을 곧 모을 참이면 True. 받는 날이 내일인 정기 메일은 오늘 논문까지 다루므로 모은 뒤로 미룬다.
    sent_too: 요약 없이 이미 나간 오늘 일일 메일도 넣는다 (답이 오면 요약본을 한 번 더 보내는 ask.py 의 부탁 글에)."""
    out = []
    day = periods.daily(today)
    if cfg.daily_reviewed and store.batch(today.isoformat()) is not None \
            and store.review(day.id) is None and day.id not in skip:
        sections = build_sections(store, cfg, interests, day)
        if sent_too and sections or any(not mailed(store, day, s.theme) for s in sections):
            out.append((day, sections))
    for period in periods.recent(today, cfg, back=6, ahead=1):
        if store.review(period.id) is not None or period.id in skip:
            continue
        if collecting and period.send_date > today:
            continue
        status = _status(store, period)
        sections = [s for s in build_sections(store, cfg, interests, period)
                    if status.get(s.theme, {}).get("mode") != "review"]
        if sections:
            out.append((period, sections))
    return out


def author_names(p: Paper) -> str:
    names = [a.short for a in p.authors]
    more = len(names) - 8
    return (", ".join(names[:8]) + (say(f" … 외 {more}명", f" … and {more} more") if more > 0 else "")) or say("(없음)", "(none)")


def kind_text(p: Paper) -> str:
    """후보 설명에 적는 논문의 종류."""
    if p.preprint:
        return say("프리프린트 (동료심사 전)", "preprint (not peer reviewed)")
    return say("리뷰 논문", "review article") if p.is_review else say("학술지 논문", "journal article")


def _full_text_line(store: Store, key: str) -> str:
    path = store.fulltext_path(key).relative_to(store.root.parent)
    return say(f"{path} ({len(store.fulltext(key)):,}자)", f"{path} ({len(store.fulltext(key)):,} characters)")


def _rule_text(sec: Section, cfg: Config) -> str:
    rule = cfg.period(sec.period.kind)
    if sec.period.kind == "daily":
        floor = related_floor(cfg)
        return say(f"[요약할 논문 규칙] {floor}점 이상과 주목 저자의 논문을 점수 높은 순으로 {rule.count_label} 요약합니다. "
                   f"{cfg.must_read_score}점 이상은 '꼭 볼 논문'(주요 결과 5개), 나머지는 주요 결과 3개로 짧게 씁니다. 주목 저자가 없는 "
                   f"{floor}점 미만 논문은 점수와 이유만 메일 맨 아래에 실립니다. 고르는 일은 프로그램이 점수로 합니다.",
                   f"[Which papers to summarize] Papers with {floor} points or more, and papers by authors to follow, in order "
                   f"of score ({rule.count_label}). {cfg.must_read_score} points or more is a 'must-read paper' (5 main results). "
                   f"Keep the others short, with 3 main results. Papers under {floor} points without an author to follow only "
                   "show their score and reason at the bottom of the mail. The program does the picking, by score.")
    if rule.only_must_read:
        return say(f"[꼭 볼 논문 규칙] 이 메일에는 {cfg.must_read_score}점 이상인 논문만 실립니다. 점수 높은 순으로 {rule.count_label} 요약하고, "
                   "그보다 많으면 나머지는 제목과 이유만 싣습니다. 모자라도 채우지 않으니, 편수를 맞추려고 점수를 올리지 마세요. 핵심 주제도 "
                   f"{cfg.must_read_score}점 이상인 논문으로만 묶습니다 (2편이 안 되면 쓰지 않음). 고르는 일은 프로그램이 점수로 합니다.",
                   f"[Must-read papers] This mail holds only papers with {cfg.must_read_score} points or more. In order of score, "
                   f"{rule.papers_label} get a summary, and any further ones are listed with their title and reason. Nothing is "
                   "added when there are few, so do not raise a score to fill the mail. Group only papers with "
                   f"{cfg.must_read_score} points or more in the key topics, too (none if there are fewer than 2). The program "
                   "does the picking, by score.")
    return say(f"[꼭 볼 논문 규칙] {rule.count_label}: {cfg.must_read_score}점 이상을 점수 높은 순으로 최대 "
               f"{rule.max_picks}편, 모자라면 {FILL_FLOOR}점 이상에서 다음 점수 순으로 {rule.min_picks}편까지 채움. "
               "고르는 일은 프로그램이 점수로 합니다.",
               f"[Must-read papers] {rule.papers_label}: up to {rule.max_picks} with {cfg.must_read_score} points or more, "
               f"in order of score. If there are too few, the next best with {FILL_FLOOR} points or more fill it up to "
               f"{rule.min_picks}. The program does the picking, by score.")


def _earlier_lines(sec: Section, store: Store, p: Paper, floor: int) -> list[str]:
    """앞선 메일에서 평가한 후보 하나: 점수·이유·결론. 새로 읽어야 할 것이 있으면 그것도 (floor 점 이상만)."""
    e = sec.earlier_scores[p.key]
    s = sec.earlier_summaries.get(p.key)
    lines = [say(f"- {p.key} · {e['score']}점 ({e['from']}) · {p.title} — {e['reason']}",
                 f"- {p.key} · {e['score']} points ({e['from']}) · {p.title} — {e['reason']}")]
    if s:
        read = s.get("basis") == "full_text"
        lines.append(say(f"    앞선 결론({'전문' if read else '초록'} 기준): ",
                         f"    Earlier conclusions (from the {'full text' if read else 'abstract'}): ")
                     + " / ".join(s["conclusions"]))
        if not read and p.key in sec.full_text:
            lines.append(say(f"    전문이 그 뒤에 들어왔습니다: {_full_text_line(store, p.key)}. 꼭 볼 논문이 되면 이 파일을 읽고 요약을 "
                             "고친 뒤 basis 를 \"full_text\" 로 바꾸세요.",
                             f"    The full text came in later: {_full_text_line(store, p.key)}. If this becomes a must-read "
                             "paper, read the file, revise the summary and change basis to \"full_text\"."))
    elif e["score"] >= floor:           # 아직 요약이 없는 논문: 꼭 볼 논문이 될 수 있으니 읽을거리를 준다
        if p.key in sec.full_text:
            lines.append(say(f"    전문: {_full_text_line(store, p.key)}, 이 파일을 읽으세요",
                             f"    Full text: {_full_text_line(store, p.key)}, please read this file"))
        lines += [say("    초록: ", "    Abstract: ") + (p.abstract or say("(초록 없음)", "(no abstract)")).replace("\n", " ")]
    return lines


def describe(sec: Section, store: Store, cfg: Config) -> str:
    """저장소에서 일하는 AI 가 읽을 후보 설명."""
    lines = []
    head = say(f"## 테마: {sec.theme}", f"## Theme: {sec.theme}") if sec.theme else say("## 내 관심사", "## My interests")
    lines += [head, "", say("[내 연구] (평가·요약의 기준)", "[My research] (the yardstick for scores and summaries)"),
              sec.profile.research_text() or say("(연구 요약이 비어 있음)", "(the research summary is empty)"), ""]
    lines.append(_rule_text(sec, cfg))
    earlier = [p for p in sec.candidates if p.key in sec.earlier_scores]
    fresh = [p for p in sec.candidates if p.key not in sec.earlier_scores]
    if earlier:
        lines += ["", say(f"[앞선 메일에서 이미 점수를 매긴 후보 {len(earlier)}편] 점수가 틀에 채워져 있습니다. "
                          "이 기간 전체를 견줘 보고 고칠 점수만 고치세요.",
                          f"[Candidates already scored in earlier mails: {len(earlier)}] Their scores are filled in. Compare "
                          "them across this whole period and change only the scores that need it.")]
        for p in earlier:
            lines += _earlier_lines(sec, store, p, could_be_picked(sec.period, cfg))
    lines += ["", say(f"[새로 평가할 후보 {len(fresh)}편]", f"[New candidates to rate: {len(fresh)}]")]
    for i, p in enumerate(fresh, 1):
        m = p.match(sec.theme)
        have = p.key in sec.full_text
        lines += [
            "",
            f"### {i}. {p.key}",
            say(f"제목: {p.title}", f"Title: {p.title}"),
            say(f"저자: {author_names(p)}", f"Authors: {author_names(p)}"),
            say("출처: ", "Source: ") + f"{p.journal or '?'} · {p.pub_date or p.index_date} · {kind_text(p)}"
            + (say(f" · 공개 전문 {p.pmcid}", f" · free full text {p.pmcid}") if p.pmcid and not have else ""),
            say(f"관심사 점수: {score_text(m.score)} · 겹친 관심사: {', '.join(m.labels) or '-'}",
                f"Interest score: {score_text(m.score)} · matched interests: {', '.join(m.labels) or '-'}"),
            say(f"전문: {_full_text_line(store, p.key)}, 이 파일을 읽으세요",
                f"Full text: {_full_text_line(store, p.key)}, please read this file") if have
            else say("전문: 없음 (초록만)", "Full text: none (abstract only)"),
            say("초록:", "Abstract:"),
            p.abstract or say("(초록 없음. 전문도 읽을 수 없으면 결론·결과는 비워 두고, 관련성에 제목만 보고 판단했다고 쓰세요)",
                              "(No abstract. If you cannot read the full text either, leave conclusions and results empty, "
                              "and say in relevance that you judged by the title alone)"),
        ]
    return "\n".join(lines)
