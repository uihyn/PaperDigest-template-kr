"""관심사.md 읽기 (영어판에서는 interests.md. 어느 파일이든 한국어 제목과 영어 제목을 모두 읽는다).

    ## 연구 요약     자유 문단. AI 가 평가·요약할 때의 기준 (메일에는 나오지 않음)
    ## 연구 주제     한 줄에 하나
    ## 연구 주장     한 줄에 하나 (가설)
    ## 키워드        한 줄에 하나:   용어[, 같은 뜻의 용어 …] [(함께: 낱말, …)]
                                     이름: 용어, 용어 … [(함께: 낱말, …)]   ← 메일에 '이름'으로 보임
    ## 주목 저자     한 줄에 한 명:  Craig C. Mello  또는  Mello CC  [(함께: 낱말, …)]
    ## 제외어        한 줄에 하나:   용어[, 용어 …] [(예외: 낱말, …)]
    ## 받을 메일     (테마에서, 선택) 매일 / 주간 / 월간 / 분기 / 반기 / 연간 / 전부

    # 테마: 이름     여기부터 새 테마. 첫 테마 줄 위에 적은 것은 모든 테마에 공통.

영어 제목: ## Research summary / Research topics / Research claims / Keywords / Authors to follow / Exclude / Mails, # Theme: name.
조건은 (with: …), (unless: …).

'>' 로 시작하는 줄과 <!-- --> 안은 설명이라 읽지 않는다. 글머리표만 있는 빈칸 줄(`- `)도 건너뛴다
(빈칸을 남겨 둔 파일도 읽힌다).
예전 형식의 '## 주제어 묶음' (`이름: 용어, … / 함께: 낱말, …`) 도 키워드로 읽는다.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from .config import PERIODIC
from .lang import say

MAIL_KINDS = ("daily", *PERIODIC)
MAIL_NAMES = {"daily": ("매일", "daily"), "weekly": ("주간", "weekly"), "monthly": ("월간", "monthly"),
              "quarterly": ("분기", "quarterly"), "halfyearly": ("반기", "half-yearly"), "yearly": ("연간", "yearly")}


def interests_file() -> str:
    return say("관심사.md", "interests.md")


class InterestsError(ValueError):
    """관심사.md 를 읽을 수 없을 때. 메시지에 몇 번째 줄인지 적는다."""

    def __init__(self, problems: list[str]):
        super().__init__("\n".join(problems))
        self.problems = problems


@dataclass
class TermLine:
    label: str                 # 메일에 보일 이름 ('이름:' 이 있으면 그 이름, 없으면 첫 용어)
    terms: list[str]
    context: list[str]         # 이 낱말 중 하나가 함께 나와야 걸림 (비면 조건 없음)
    line: int = 0


@dataclass
class AuthorLine:
    name: str
    context: list[str] = field(default_factory=list)
    line: int = 0


@dataclass
class ExcludeLine:
    terms: list[str]
    unless: list[str] = field(default_factory=list)   # 이 낱말이 있으면 빼지 않음
    line: int = 0


@dataclass
class Profile:
    """테마 하나 (테마를 나누지 않았으면 관심사 전체가 테마 하나, 이름은 "")."""

    name: str = ""
    summary: str = ""
    topics: list[str] = field(default_factory=list)
    claims: list[str] = field(default_factory=list)
    keywords: list[TermLine] = field(default_factory=list)
    authors: list[AuthorLine] = field(default_factory=list)
    exclude: list[ExcludeLine] = field(default_factory=list)
    mails: set[str] = field(default_factory=lambda: set(MAIL_KINDS))

    @property
    def label(self) -> str:
        return self.name or say("내 관심사", "My interests")

    def research_text(self) -> str:
        """AI 평가 기준과 유사도 계산에 쓰는 글: 연구 요약 + 주제 + 주장."""
        parts = []
        if self.summary:
            parts.append(say("[연구 요약]\n", "[Research summary]\n") + self.summary)
        if self.topics:
            parts.append(say("[연구 주제]\n", "[Research topics]\n") + "\n".join(f"- {t}" for t in self.topics))
        if self.claims:
            parts.append(say("[연구 주장·가설]\n", "[Research claims / hypotheses]\n") + "\n".join(f"- {c}" for c in self.claims))
        return "\n\n".join(parts)


@dataclass
class Interests:
    profiles: list[Profile]
    themed: bool = False                               # '# 테마:' 로 나눴는지
    warnings: list[str] = field(default_factory=list)

    def get(self, name: str) -> Profile | None:
        return next((p for p in self.profiles if p.name == name), None)


# --------------------------------------------------------------------------- 읽기

_THEME = re.compile(r"^#\s*(?:테마|theme)\s*[:：]\s*(?P<name>.+?)\s*#*$", re.IGNORECASE)
_SECTION = re.compile(r"^##(?!#)\s*(?P<name>.+?)\s*#*$")
_ITEM = re.compile(r"^(?:[-*+•·]|\d{1,3}[.)])\s+")
_BLANK_ITEM = re.compile(r"(?:[-*+•·]|\d{1,3}[.)])")      # 글머리표만 있는 빈칸 줄
_COND = re.compile(r"[(（]\s*(?P<kind>함께|with|예외|except|unless)\s*[:：]\s*(?P<words>[^()（）]*)[)）]\s*$",
                   re.IGNORECASE)
_OLD_COND = re.compile(r"\s/\s*(?P<kind>함께|with)\s*[:：]\s*(?P<words>.+)$", re.IGNORECASE)
_NAMED = re.compile(r"^(?P<name>[^:：]+?)\s*[:：]\s*(?P<terms>.+)$")

_SECTIONS = {
    "summary": ("연구요약", "요약", "연구소개", "소개", "내연구", "researchsummary", "summary", "myresearch"),
    "topics": ("연구주제", "주제", "관심주제", "researchtopics", "topics"),
    "claims": ("연구주장", "주장", "가설", "주장가설", "연구가설", "researchclaims", "claims", "hypotheses", "claimshypotheses"),
    "keywords": ("키워드", "검색어", "keywords", "keyword"),
    "groups": ("주제어묶음", "묶음", "keywordgroups"),
    "authors": ("주목저자", "저자", "관심저자", "authorstofollow", "authors", "notedauthors"),
    "exclude": ("제외어", "제외", "제외키워드", "exclude", "wordstoexclude", "excludedwords"),
    "mails": ("받을메일", "메일", "mails", "mailstoget"),
    "queries": ("pubmed검색식", "검색식", "queries"),
}
_MAIL_WORDS = {
    "매일": {"daily"}, "일간": {"daily"}, "daily": {"daily"}, "새논문": {"daily"}, "일일": {"daily"}, "일일새논문": {"daily"},
    "주간": {"weekly"}, "매주": {"weekly"}, "weekly": {"weekly"}, "주간주목논문": {"weekly"},
    "월간": {"monthly"}, "매달": {"monthly"}, "매월": {"monthly"}, "monthly": {"monthly"}, "월간주목논문": {"monthly"},
    "분기": {"quarterly"}, "quarterly": {"quarterly"}, "분기주목논문": {"quarterly"},
    "반기": {"halfyearly"}, "반년": {"halfyearly"}, "6개월": {"halfyearly"}, "halfyearly": {"halfyearly"}, "반기주목논문": {"halfyearly"},
    "연간": {"yearly"}, "매년": {"yearly"}, "1년": {"yearly"}, "yearly": {"yearly"}, "연간주목논문": {"yearly"},
    "전부": set(MAIL_KINDS), "모두": set(MAIL_KINDS), "all": set(MAIL_KINDS),
    "없음": set(), "none": set(),
}
# '일일 새 논문, 주간 주목 논문' 처럼 메일 이름으로 적어도 됨
_MAIL_FILLER = {"새", "논문", "주목", "메일", "주목논문", "new", "top", "papers", "mail", "mails", "and"}


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).casefold()
    return re.sub(r"[\s·・/()\[\]{}:：'\"`.,-]+", "", s)


def _section_of(title: str) -> str | None:
    n = _norm(title)
    return next((k for k, names in _SECTIONS.items() if n in names), None)


def split_list(s: str) -> list[str]:
    out = []
    for x in re.split(r"[,，;；]", s):
        x = x.strip().strip("`'\"“”‘’").strip()
        if x:
            out.append(x)
    return out


def _cond(s: str) -> tuple[str, str | None, list[str]]:
    """끝의 (함께: …)/(예외: …) 를 뗀다. → (나머지, 'with'|'unless'|None, 낱말들)."""
    m = _COND.search(s) or _OLD_COND.search(s)
    if not m:
        return s.strip(), None, []
    kind = "with" if m.group("kind").casefold() in ("함께", "with") else "unless"
    return s[:m.start()].strip(), kind, split_list(m.group("words"))


@dataclass
class _Block:
    name: str | None
    line: int
    summary: list[str] = field(default_factory=list)
    topics: list[str] = field(default_factory=list)
    claims: list[str] = field(default_factory=list)
    keywords: list[TermLine] = field(default_factory=list)
    authors: list[AuthorLine] = field(default_factory=list)
    exclude: list[ExcludeLine] = field(default_factory=list)
    mails: set[str] | None = None


def _where(source: str, n: int) -> str:
    return say(f"{source} {n}번째 줄", f"{source} line {n}")


def parse(text: str, source: str = "") -> Interests:
    source = source or interests_file()
    problems: list[str] = []
    warnings: list[str] = []
    common = _Block(name=None, line=0)
    blocks: list[_Block] = []
    cur = common
    section: str | None = None
    in_comment = False
    warned_queries = False

    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        # <!-- … --> 설명 (여러 줄일 수 있음)
        if in_comment:
            if "-->" in line:
                in_comment = False
                line = line.split("-->", 1)[1].strip()
            else:
                continue
        while "<!--" in line:
            before, after = line.split("<!--", 1)
            if "-->" in after:
                line = (before + after.split("-->", 1)[1]).strip()
            else:
                line, in_comment = before.strip(), True
        if not line:
            if section == "summary" and cur.summary and cur.summary[-1] != "":
                cur.summary.append("")
            continue
        if line.startswith(">") or re.fullmatch(r"[-*_]{3,}", line) or _BLANK_ITEM.fullmatch(line):
            continue

        m = _THEME.match(line)
        if m:
            cur = _Block(name=m.group("name").strip().strip("`'\""), line=n)
            blocks.append(cur)
            section = None
            continue
        if re.match(r"^#(?!#)", line):          # '# 내 관심사' 같은 제목
            section = None
            continue
        m = _SECTION.match(line)
        if m:
            section = _section_of(m.group("name"))
            if section is None:
                warnings.append(say(f"{_where(source, n)}: '## {m.group('name')}' 은(는) 모르는 제목이라 건너뜁니다. "
                                    "쓸 수 있는 제목: 연구 요약, 연구 주제, 연구 주장, 키워드, 주목 저자, 제외어, 받을 메일",
                                    f"{_where(source, n)}: unknown heading '## {m.group('name')}', skipped. Headings you can "
                                    "use: Research summary, Research topics, Research claims, Keywords, Authors to follow, "
                                    "Exclude, Mails"))
                section = "unknown"
            continue
        if section is None or section == "unknown":
            continue
        if line.startswith("###"):
            line = line.lstrip("#").strip()

        is_item = bool(_ITEM.match(line))
        item = _ITEM.sub("", line, count=1).strip()
        if not item:
            continue

        if section == "summary":
            cur.summary.append(f"- {item}" if is_item else item)
        elif section == "topics":
            cur.topics.append(item)
        elif section == "claims":
            cur.claims.append(item)
        elif section in ("keywords", "groups"):
            t = _term_line(item, n, source, problems, warnings)
            if t:
                cur.keywords.append(t)
        elif section == "authors":
            rest, kind, words = _cond(item)
            if kind == "unless":
                problems.append(say(f"{_where(source, n)}: 저자 줄에는 (예외: …) 대신 (함께: …) 를 씁니다.",
                                    f"{_where(source, n)}: in an author line use (with: …), not (unless: …)."))
                continue
            name = rest.strip("`'\" ")
            if not re.search(r"[A-Za-zÀ-ÿ]", name):
                problems.append(say(f"{_where(source, n)}: 저자 이름을 영문으로 적어 주세요 (예: Craig C. Mello 또는 Mello CC).",
                                    f"{_where(source, n)}: please write the author's name in Latin letters (for example "
                                    "Craig C. Mello or Mello CC)."))
                continue
            cur.authors.append(AuthorLine(name=name, context=words, line=n))
        elif section == "exclude":
            rest, kind, words = _cond(item)
            if kind == "with":
                problems.append(say(f"{_where(source, n)}: 제외어 줄에는 (함께: …) 대신 (예외: …) 를 씁니다. "
                                    "예: - cancer, tumor (예외: elegans, germline)",
                                    f"{_where(source, n)}: in an exclude line use (unless: …), not (with: …). Example: - "
                                    "cancer, tumor (unless: elegans, germline)"))
                continue
            terms = split_list(rest)
            if terms:
                cur.exclude.append(ExcludeLine(terms=terms, unless=words, line=n))
        elif section == "mails":
            words = [_norm(w) for w in re.split(r"[\s,，/]+", item) if w.strip()]
            kinds: set[str] = set() if cur.mails is None else set(cur.mails)
            for w in words:
                if w in _MAIL_WORDS:
                    kinds |= _MAIL_WORDS[w]
                elif w and w not in _MAIL_FILLER:
                    warnings.append(say(f"{_where(source, n)}: '{w}' 은(는) 모르는 메일 종류입니다 (매일·주간·월간·분기·반기·연간·전부).",
                                        f"{_where(source, n)}: unknown kind of mail '{w}' (use daily, weekly, monthly, "
                                        "quarterly, half-yearly, yearly or all)."))
            cur.mails = kinds
        elif section == "queries" and not warned_queries:
            warnings.append(say(f"{_where(source, n)}: 'PubMed 검색식'은 이제 쓰지 않습니다. 같은 뜻을 키워드나 주목 저자 줄의 "
                                "(함께: …) 로 적어 주세요.",
                                f"{_where(source, n)}: 'PubMed queries' are no longer used. Write the same idea as a keyword "
                                "or author line with (with: …)."))
            warned_queries = True

    profiles: list[Profile] = []
    if blocks:
        seen: dict[str, int] = {}
        for b in blocks:
            key = _norm(b.name or "")
            if not b.name:
                problems.append(say(f"{_where(source, b.line)}: 테마 이름이 비어 있습니다 (예: # 테마: piRNA 경로).",
                                    f"{_where(source, b.line)}: the theme has no name (example: # Theme: piRNA pathway)."))
                continue
            if key in seen:
                problems.append(say(f"{_where(source, b.line)}: 테마 이름 '{b.name}' 이(가) {seen[key]}번째 줄과 겹칩니다.",
                                    f"{_where(source, b.line)}: the theme name '{b.name}' is already used on line "
                                    f"{seen[key]}."))
                continue
            seen[key] = b.line
            profiles.append(_merge(common, b))
    else:
        profiles.append(_merge(None, common))

    for p in profiles:
        if not p.keywords and not p.authors:
            where = say(f"테마 '{p.name}'", f"Theme '{p.name}'") if p.name else source
            problems.append(say(f"{where}: 키워드나 주목 저자를 하나 이상 적어 주세요. 이것으로 논문을 찾습니다. "
                                "빈칸은 AI 에게 채워 달라고 할 수 있습니다 (README.md 3단계).",
                                f"{where}: please write at least one keyword or author to follow. Papers are found with "
                                "these. You can ask an AI to fill in the blanks (step 3 of README.md)."))
    if problems:
        raise InterestsError(problems)
    return Interests(profiles=profiles, themed=bool(blocks), warnings=warnings)


def _term_line(item: str, n: int, source: str, problems: list[str], warnings: list[str]) -> TermLine | None:
    rest, kind, words = _cond(item)
    if kind == "unless":
        problems.append(say(f"{_where(source, n)}: 키워드 줄에는 (예외: …) 대신 (함께: …) 를 씁니다. "
                            "빼고 싶은 말은 '## 제외어' 에 적으세요.",
                            f"{_where(source, n)}: in a keyword line use (with: …), not (unless: …). Words you want to leave "
                            "out go under '## Exclude'."))
        return None
    name = ""
    m = _NAMED.match(rest)
    if m:
        name, rest = m.group("name").strip(), m.group("terms")
    terms = split_list(rest)
    if not terms:
        problems.append(say(f"{_where(source, n)}: 키워드가 비어 있습니다.", f"{_where(source, n)}: the keyword is empty."))
        return None
    for t in terms:
        if "*" in t and (" " in t.strip("*") or not t.endswith("*")):
            warnings.append(say(f"{_where(source, n)}: '{t}' — '*' 는 한 낱말 끝에만 쓸 수 있습니다 (예: granul*).",
                                f"{_where(source, n)}: '{t}': '*' only works at the end of a single word (example: granul*)."))
        if "(" in t or ")" in t:
            warnings.append(say(f"{_where(source, n)}: '{t}' — 괄호 속 설명은 '이름: 용어, 용어' 형식으로 쓰면 "
                                "메일에 이름으로 보입니다.",
                                f"{_where(source, n)}: '{t}': instead of a note in brackets, write 'name: term, term' and "
                                "the mail shows that name."))
    return TermLine(label=name or terms[0], terms=terms, context=words, line=n)


def _key(x) -> str:
    if isinstance(x, str):
        return _norm(x)
    if isinstance(x, TermLine):
        return _norm(x.label) + "|" + "|".join(_norm(t) for t in x.terms)
    if isinstance(x, AuthorLine):
        return _norm(x.name)
    return "|".join(_norm(t) for t in x.terms)


def _dedup(items: list) -> list:
    out, seen = [], set()
    for x in items:
        k = _key(x)
        if k not in seen:
            seen.add(k)
            out.append(x)
    return out


def _summary(lines: list[str]) -> str:
    return "\n".join(lines).strip()


def _merge(common: _Block | None, b: _Block) -> Profile:
    c = common or _Block(name=None, line=0)
    summary = "\n\n".join(s for s in (_summary(c.summary) if common else "", _summary(b.summary)) if s)
    if b.mails is not None:
        mails = b.mails
    elif common is not None and c.mails is not None:
        mails = c.mails
    else:
        mails = set(MAIL_KINDS)
    pick = (lambda attr: getattr(c, attr) + getattr(b, attr)) if common else (lambda attr: getattr(b, attr))
    return Profile(
        name=b.name or "",
        summary=summary,
        topics=_dedup(pick("topics")),
        claims=_dedup(pick("claims")),
        keywords=_dedup(pick("keywords")),
        authors=_dedup(pick("authors")),
        exclude=_dedup(pick("exclude")),
        mails=set(mails),
    )


def load(path: Path) -> Interests:
    if not path.exists():
        raise InterestsError([say(f"{path.name} 파일이 없습니다. 저장소 맨 위에 관심사.md 가 있어야 합니다.",
                                  f"There is no {path.name}. It must be in the top folder of the repository.")])
    return parse(path.read_text(encoding="utf-8"), source=path.name)
