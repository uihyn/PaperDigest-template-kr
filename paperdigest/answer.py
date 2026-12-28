"""채팅에서 받은 답(JSON) 읽기. AI 마다 모양이 조금씩 달라도, 알아들을 수 있으면 받아들인다.

부탁 글(ask.py)이 청하는 모양은 논문마다 한 덩어리다:

  {"period": "daily-2026-12-28", "by": "ChatGPT",
   "papers": [{"id": "MED:41500001", "score": 8, "reason": "…", "basis": "abstract",
               "conclusions": ["…"], "results": ["…"], "relevance": ["…"]}],
   "topics": [{"name": "…", "summary": "…", "papers": ["MED:41500001"]}]}

메일이 여럿이면 {"by": "…", "mails": [{"period": …, "papers": …}, …]}, 테마를 나눴으면 논문과 주제마다 "theme" 이 붙는다.
저장소에서 명령을 돌리는 AI 가 쓰는 모양({"sections": …}, review.py)이 와도 같은 것으로 읽는다.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from .lang import say

MAX_REASON = 300
MAX_LINE = 400
LISTS = {"conclusions": 3, "results": 5, "relevance": 2}      # 요약 칸마다 메일에 실을 최대 개수
MAX_TOPICS = 5


class AnswerError(ValueError):
    pass


@dataclass
class Rated:
    """논문 한 편의 평가. summary 는 {"basis", "conclusions", "results", "relevance"}, 요약하지 않은 논문이면 None."""
    id: str
    score: int
    reason: str = ""
    summary: dict | None = None
    theme: str = ""


@dataclass
class Answer:
    """메일 하나에 대한 답. period 는 메일 이름(daily-2026-12-28)."""
    period: str
    by: str = ""
    papers: list[Rated] = field(default_factory=list)
    topics: list[dict] = field(default_factory=list)          # {"theme", "name", "summary", "papers"}


def parse(text: str, name: str = "") -> list[Answer]:
    """답 글 → 메일마다 하나. 메일 이름이 적혀 있지 않으면 name(파일 이름)으로 본다. 읽지 못하면 AnswerError.
    논문도 주제도 없는 답은 메일 이름이 적혀 있을 때만 남긴다 (주간 메일의 '앞선 점수를 그대로' 일 수 있다)."""
    data = _load(text)
    if isinstance(data, list):         # 바깥 괄호를 빼먹고 논문(또는 메일) 목록만 준 답
        data = {"mails": data} if any(isinstance(x, dict) and _has_papers(x) for x in data) else {"papers": data}
    mails = data["mails"] if isinstance(data.get("mails"), list) else [data]
    mails = [m for m in mails if isinstance(m, dict) and _has_papers(m)]
    out = [Answer(period=str(m.get("period") or data.get("period") or name).strip(),
                  by=str(m.get("by") or data.get("by") or "").strip(), papers=_papers(m), topics=_topics(m)) for m in mails]
    if not mails or not any(a.papers or a.topics for a in out) and any(m.get("papers") or m.get("sections") for m in mails):
        raise AnswerError(say("논문마다의 점수가 보이지 않습니다", "No score per paper was found"))
    return [a for a, m in zip(out, mails) if a.papers or a.topics or m.get("period")]


def _load(text: str):
    """글에서 JSON 을 꺼낸다: 앞뒤 인사말, ``` 울타리, 끝에 남은 쉼표, 글 안의 줄바꿈은 봐준다."""
    s = text.replace("\ufeff", "").strip()
    fence = re.search(r"```\w*[ \t]*\n(.*?)```", s, re.S)
    if fence:
        s = fence.group(1).strip()
    opens = [i for i in (s.find("{"), s.find("[")) if i >= 0]
    end = max(s.rfind("}"), s.rfind("]"))
    if not opens or end < min(opens):
        raise AnswerError(say("JSON 이 들어 있지 않습니다", "There is no JSON in it"))
    s = s[min(opens):end + 1]
    error = None
    for candidate in (s, re.sub(r",(\s*[}\]])", r"\1", s)):
        try:
            return json.loads(candidate, strict=False)
        except json.JSONDecodeError as e:
            error = error or e
    raise AnswerError(say(f"JSON 모양이 어긋났습니다 ({error.lineno}번째 줄)", f"The JSON is broken (line {error.lineno})"))


def _has_papers(m: dict) -> bool:
    return isinstance(m.get("papers"), list) or isinstance(m.get("sections"), list)


def _papers(m: dict) -> list[Rated]:
    items: list[dict] = []
    for p in m.get("papers") or []:
        if isinstance(p, dict):
            inner = p.get("summary")
            items.append({"theme": m.get("theme", ""), **p, **(inner if isinstance(inner, dict) else {})})
    for sec in m.get("sections") or []:        # {"scores": {id: {…}}, "summaries": {id: {…}}} 모양
        if not isinstance(sec, dict) or not isinstance(sec.get("scores"), dict):
            continue
        summaries = sec.get("summaries") if isinstance(sec.get("summaries"), dict) else {}
        for key, v in sec["scores"].items():
            if isinstance(v, dict):
                s = summaries.get(key)
                items.append({"id": key, "theme": sec.get("theme", ""), **(s if isinstance(s, dict) else {}), **v})
    out = []
    for item in items:
        score = _score(item.get("score"))
        if item.get("id") and score is not None:
            out.append(Rated(id=str(item["id"]).strip(), score=score, reason=_clip(item.get("reason"), MAX_REASON),
                             summary=_summary(item), theme=str(item.get("theme") or "").strip()))
    return out


def _score(value) -> int | None:
    """8, 8.0, "8", "8/10", "8점" → 8. 0~10 을 벗어나거나 수가 아니면 None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        m = re.fullmatch(r"\s*(\d{1,2}(?:\.\d+)?)\s*(?:/\s*10|점)?\s*", value)
        value = float(m.group(1)) if m else None
    if not isinstance(value, (int, float)) or not 0 <= value <= 10:
        return None
    return int(value + 0.5)


def _clip(value, limit: int) -> str:
    s = " ".join(str(value or "").split())
    return s if len(s) <= limit else s[:limit - 1].rstrip() + "…"


def _lines(value, most: int) -> list[str]:
    """문장 목록. 글 하나로 왔으면 줄마다 나누고, 줄 앞의 글머리표나 번호는 뗀다."""
    items = value.splitlines() if isinstance(value, str) else value if isinstance(value, list) else []
    lines = [re.sub(r"^\s*(?:[-•*·]|\d{1,2}[.)])\s+", "", x) for x in items if isinstance(x, str)]
    return [_clip(x, MAX_LINE) for x in lines if x.strip()][:most]


def _summary(item: dict) -> dict | None:
    lists = {name: _lines(item.get(name), most) for name, most in LISTS.items()}
    if not any(lists.values()):
        return None
    basis = str(item.get("basis") or "").lower()
    return {"basis": "full_text" if "full" in basis or "전문" in basis else "abstract", **lists}


def _topics(m: dict) -> list[dict]:
    items = [dict(t, theme=t.get("theme") or m.get("theme", "")) for t in m.get("topics") or [] if isinstance(t, dict)]
    for sec in m.get("sections") or []:
        if isinstance(sec, dict):
            items += [dict(t, theme=sec.get("theme", "")) for t in sec.get("topics") or [] if isinstance(t, dict)]
    out = []
    for t in items:
        title, summary = _clip(t.get("name"), 80), _clip(t.get("summary"), MAX_LINE)
        if title and summary:
            refs = t.get("papers") if isinstance(t.get("papers"), list) else []
            out.append({"theme": str(t["theme"] or "").strip(), "name": title, "summary": summary,
                        "papers": [str(r).strip() for r in refs]})
    return out
