"""config.toml 읽기: 말(한국어·영어), 메일 시각, 정기 메일 편수 같은 설정. 빠진 값은 기본값을 쓴다."""

from __future__ import annotations

import datetime as dt
import re
import tomllib
from dataclasses import dataclass, field, replace
from pathlib import Path

from . import lang
from .lang import say

WORKFLOW = "paper-digest.yml"       # .github/workflows/ 의 자동 실행 파일
WEEKDAYS = {
    "월": 0, "월요일": 0, "mon": 0, "monday": 0,
    "화": 1, "화요일": 1, "tue": 1, "tuesday": 1,
    "수": 2, "수요일": 2, "wed": 2, "wednesday": 2,
    "목": 3, "목요일": 3, "thu": 3, "thursday": 3,
    "금": 4, "금요일": 4, "fri": 4, "friday": 4,
    "토": 5, "토요일": 5, "sat": 5, "saturday": 5,
    "일": 6, "일요일": 6, "sun": 6, "sunday": 6,
}
PERIODIC = ("weekly", "monthly", "quarterly", "halfyearly", "yearly")      # 정기 메일: config.toml 의 표 이름이자 Config 의 칸 이름
# 한 통의 최대 논문 수(max_papers)를 정하려는 사람에게 권하는 수. 처음에는 제한이 없다 (설치 페이지의 lib.js 도 같은 수)
SUGGESTED = {"daily": 15, "weekly": 5, "monthly": 10, "quarterly": 10, "halfyearly": 15, "yearly": 20}


class ConfigError(ValueError):
    pass


@dataclass
class PeriodConfig:
    enabled: bool = True
    min_picks: int = 2                     # AI 가 요약할 꼭 볼 논문의 수. config.toml 의 papers = "2-5"
    max_picks: int = 5
    max_papers: int = 0                    # 한 통에 실을 최대 논문 수 (제목만 보이는 논문까지). 0 이면 제한 없음
    only_must_read: bool = False           # 꼭 볼 논문(must_read_score 이상)만 싣는 메일인지. 아니면 다른 논문도 제목으로 싣고, 모자라면 min_picks 까지 채운다

    @property
    def count_label(self) -> str:
        """요약할 논문 수: '2~5편'. 영어로는 수만 ('2–5'), 세는 말은 문장에 맞게 붙인다."""
        if not self.min_picks:
            return say(f"최대 {self.max_picks}편", f"up to {self.max_picks}")
        if self.min_picks == self.max_picks:
            return say(f"{self.max_picks}편", f"{self.max_picks}")
        return say(f"{self.min_picks}~{self.max_picks}편", f"{self.min_picks}–{self.max_picks}")

    @property
    def papers_label(self) -> str:
        """'2~5편', 영어로는 세는 말까지 ('2–5 papers', '1 paper')."""
        return say(self.count_label, f"{self.count_label} paper{'' if self.max_picks == 1 else 's'}")


@dataclass
class Config:
    timezone: str = "Asia/Seoul"
    send_time: dt.time = dt.time(7, 0)
    daily_enabled: bool = True
    daily_max_papers: int = 0              # 매일 메일 한 통에 실을 최대 논문 수. 0 이면 제한 없음 (정기 메일은 PeriodConfig.max_papers)
    daily_max_cards: int = 15              # 카드로 보일 최대 편수. 넘는 논문은 제목만
    daily_min_card_score: float = 3.0
    daily_send_when_empty: bool = False
    daily_summaries: int = 10              # 매일 메일에서 AI 가 요약할 최대 편수 (0 이면 요약 없이 초록 발췌만)
    weekly_day: int = 0
    weekly: PeriodConfig = field(default_factory=lambda: PeriodConfig(True, 2, 5))
    # 월간부터는 그 기간의 꼭 볼 논문만 (사용자 요청, 2027-01-01). 요약 카드는 10편까지: 더 많으면 Gmail 이 긴 메일의 뒤를 자른다 (약 102KB)
    monthly: PeriodConfig = field(default_factory=lambda: PeriodConfig(True, 10, 10, only_must_read=True))
    quarterly: PeriodConfig = field(default_factory=lambda: PeriodConfig(True, 10, 10, only_must_read=True))
    halfyearly: PeriodConfig = field(default_factory=lambda: PeriodConfig(True, 10, 10, only_must_read=True))
    yearly: PeriodConfig = field(default_factory=lambda: PeriodConfig(True, 10, 10, only_must_read=True))
    must_read_score: int = 7
    wait_until: dt.time = dt.time(18, 0)
    review_candidates: int = 40
    review_full_text: int = 10
    first_run_days: int = 7
    include_preprints: bool = True
    sender_name: str = field(default_factory=lambda: say("논문 알리미", "PaperDigest"))
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 465
    inbox_enabled: bool = True             # 메일 창구: 보내는 계정 받은편지함의 요청 메일 읽기
    inbox_max_per_run: int = 10
    imap_host: str = "imap.gmail.com"

    @property
    def tz(self) -> dt.tzinfo:
        try:
            from zoneinfo import ZoneInfo
            return ZoneInfo(self.timezone)
        except Exception:
            if self.timezone == "Asia/Seoul":
                return dt.timezone(dt.timedelta(hours=9), "KST")
            raise ConfigError(say(f"timezone '{self.timezone}' 을(를) 알 수 없습니다 (예: Asia/Seoul).",
                                  f"Unknown timezone '{self.timezone}' (use a name such as America/New_York).")) from None

    def period(self, kind: str) -> PeriodConfig:
        """이 메일의 규칙. 최대 논문 수를 정했으면 요약할 논문도 그 안에서 (싣지 않을 논문은 요약하지 않는다)."""
        if kind == "daily":     # 최소 편수 없음: 요약할 만한 논문이 없으면 요약도 없다
            rule = PeriodConfig(self.daily_reviewed, 0, self.daily_summaries, self.daily_max_papers)
        else:
            rule = getattr(self, kind)
        most = rule.max_papers or rule.max_picks
        return replace(rule, min_picks=0 if rule.only_must_read else min(rule.min_picks, most), max_picks=min(rule.max_picks, most))

    @property
    def daily_reviewed(self) -> bool:
        """매일 메일도 AI 가 평가·요약하는지."""
        return self.daily_enabled and self.daily_summaries > 0

    def enabled(self, kind: str) -> bool:
        return self.daily_enabled if kind == "daily" else self.period(kind).enabled


def _time(value, name: str) -> dt.time:
    m = re.fullmatch(r"\s*(\d{1,2})[:시]\s*(\d{2})\s*분?\s*", str(value))
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        raise ConfigError(say(f"{name} 은(는) \"07:00\" 처럼 24시간 형식으로 적어 주세요 (지금: {value!r}).",
                              f"{name} must be a 24-hour time like \"07:00\" (now: {value!r})."))
    return dt.time(int(m.group(1)), int(m.group(2)))


def _papers(value, name: str) -> tuple[int, int]:
    s = str(value).strip()
    m = re.fullmatch(r"(\d{1,2})\s*(?:[-~]\s*(\d{1,2}))?\s*편?", s)
    if not m:
        raise ConfigError(say(f"{name}.papers 는 \"2-5\" 또는 10 처럼 적어 주세요 (지금: {value!r}).",
                              f"{name}.papers must look like \"2-5\" or 10 (now: {value!r})."))
    lo = int(m.group(1))
    hi = int(m.group(2) or lo)
    if not 1 <= lo <= hi <= 30:
        raise ConfigError(say(f"{name}.papers 는 1~30 사이, 작은 수-큰 수 순서로 적어 주세요 (지금: {value!r}).",
                              f"{name}.papers must be between 1 and 30, smaller number first (now: {value!r})."))
    return lo, hi


def _bool(value, name: str) -> bool:
    if isinstance(value, bool):
        return value
    raise ConfigError(say(f"{name} 은(는) true 또는 false 로 적어 주세요 (따옴표 없이, 지금: {value!r}).",
                          f"{name} must be true or false, without quotes (now: {value!r})."))


def _int(value, name: str, lo: int, hi: int) -> int:
    if isinstance(value, str) and (m := re.fullmatch(r"\s*(\d{1,5})\s*편?\s*", value)):      # 따옴표로 감싸 적어도 되게
        value = int(m.group(1))
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not lo <= value <= hi:
        raise ConfigError(say(f"{name} 은(는) {lo}~{hi} 사이의 수로 적어 주세요 (지금: {value!r}).",
                              f"{name} must be a number from {lo} to {hi} (now: {value!r})."))
    return int(value)


def _use_language(text: str) -> str:
    """language 만 먼저 찾아 읽어 내보낼 글의 말을 정한다 (다른 줄이 잘못 적혀 있어도 그 오류를 알맞은 말로 알리게).
    → 적힌 말 (없으면 한국어)."""
    m = re.search(r"""(?m)^\s*language\s*=\s*["']?([^"'#\s]+)""", text)
    named = m.group(1).lower() if m else "ko"
    lang.use(named if named in lang.LANGUAGES else "ko")
    return named


def set_language(path: Path) -> None:
    """설정을 다 읽기 전에 내보낼 글의 말부터 정한다. 잘못 적은 것은 나중에 load 가 알린다."""
    _use_language(path.read_text(encoding="utf-8") if path.exists() else "")


def workflow_timezone(workflow: Path | None) -> str:
    """자동 실행 파일의 'timezone: …' 줄 (없으면 ""). 시간대를 그곳 한 군데에만 적어도 되게 (영어판의 기본)."""
    if workflow is None or not workflow.exists():
        return ""
    m = re.search(r"""(?m)^\s*timezone:\s*["']?([\w/+-]+)""", workflow.read_text(encoding="utf-8"))
    return m.group(1) if m else ""


def parse(text: str, workflow: Path | None = None) -> Config:
    """설정 글 → Config. 이때부터 프로그램이 내보내는 글의 말도 정해진다 (lang.use)."""
    named = _use_language(text)
    if named not in lang.LANGUAGES:
        raise ConfigError(f'language 는 "ko" 또는 "en" 으로 적어 주세요. Write language = "ko" or "en" (now: {named!r}).')
    try:
        raw = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(say(f"config.toml 형식 오류: {e}. 따옴표·= 기호를 확인하세요.",
                              f"config.toml is not valid: {e}. Check the quotes and = signs.")) from None
    cfg = Config()
    if zone := str(raw.get("timezone") or "") or workflow_timezone(workflow):
        cfg.timezone = zone
        _ = cfg.tz  # 알 수 없는 시간대면 여기서 ConfigError
    if "send_time" in raw:
        cfg.send_time = _time(raw["send_time"], "send_time")

    daily = raw.get("daily", {})
    if "enabled" in daily:
        cfg.daily_enabled = _bool(daily["enabled"], "daily.enabled")
    if "max_papers" in daily:
        cfg.daily_max_papers = _int(daily["max_papers"], "daily.max_papers", 0, 100)
    if "max_cards" in daily:
        cfg.daily_max_cards = _int(daily["max_cards"], "daily.max_cards", 1, 100)
    if "min_card_score" in daily:
        cfg.daily_min_card_score = float(_int(daily["min_card_score"], "daily.min_card_score", 0, 20))
    if "send_when_empty" in daily:
        cfg.daily_send_when_empty = _bool(daily["send_when_empty"], "daily.send_when_empty")
    if "summaries" in daily:
        cfg.daily_summaries = _int(daily["summaries"], "daily.summaries", 0, 30)

    for kind in PERIODIC:
        sec = raw.get(kind, {})
        pc = getattr(cfg, kind)
        if "enabled" in sec:
            pc.enabled = _bool(sec["enabled"], f"{kind}.enabled")
        if "only_must_read" in sec:
            pc.only_must_read = _bool(sec["only_must_read"], f"{kind}.only_must_read")
        if "max_papers" in sec:
            pc.max_papers = _int(sec["max_papers"], f"{kind}.max_papers", 0, 100)
        if "papers" in sec:
            pc.min_picks, pc.max_picks = _papers(sec["papers"], kind)
        if kind == "weekly" and "weekday" in sec:
            w = str(sec["weekday"]).strip().lower()
            if w not in WEEKDAYS:
                raise ConfigError(say(f"weekly.weekday 는 \"월\" ~ \"일\" 가운데 하나로 적어 주세요 (지금: {sec['weekday']!r}).",
                                      f"weekly.weekday must be one of \"Mon\" to \"Sun\" (now: {sec['weekday']!r})."))
            cfg.weekly_day = WEEKDAYS[w]

    review = raw.get("review", {})
    if "must_read_score" in review:
        cfg.must_read_score = _int(review["must_read_score"], "review.must_read_score", 0, 10)
    if "wait_until" in review:
        cfg.wait_until = _time(review["wait_until"], "review.wait_until")
    if "candidates" in review:
        cfg.review_candidates = _int(review["candidates"], "review.candidates", 5, 100)
    if "full_text" in review:
        cfg.review_full_text = _int(review["full_text"], "review.full_text", 0, 30)

    search = raw.get("search", {})
    if "first_run_days" in search:
        cfg.first_run_days = _int(search["first_run_days"], "search.first_run_days", 1, 60)
    if "preprints" in search:
        cfg.include_preprints = _bool(search["preprints"], "search.preprints")

    mail = raw.get("mail", {})
    if "sender_name" in mail:
        cfg.sender_name = str(mail["sender_name"])
    if "smtp_host" in mail:
        cfg.smtp_host = str(mail["smtp_host"])
    if "smtp_port" in mail:
        cfg.smtp_port = _int(mail["smtp_port"], "mail.smtp_port", 1, 65535)

    inbox = raw.get("inbox", {})
    if "enabled" in inbox:
        cfg.inbox_enabled = _bool(inbox["enabled"], "inbox.enabled")
    if "max_per_run" in inbox:
        cfg.inbox_max_per_run = _int(inbox["max_per_run"], "inbox.max_per_run", 1, 50)
    if "imap_host" in inbox:
        cfg.imap_host = str(inbox["imap_host"])

    if cfg.wait_until <= cfg.send_time:      # 저녁에 받는 사람: send_time 만 고쳐도 되게, 받는 시각 네 시간 뒤까지 기다린다
        until = cfg.send_time.hour + 4
        cfg.wait_until = cfg.send_time.replace(hour=until) if until < 24 else dt.time(23, 59)
    return cfg


def workflow_file(repo: Path) -> Path:
    return repo / ".github/workflows" / WORKFLOW


def cron_zone(repo: Path) -> dt.tzinfo:
    """자동 실행 파일의 cron 을 적은 시간대: 그 파일의 timezone 줄, 없으면 세계 표준시."""
    named = workflow_timezone(workflow_file(repo))
    return Config(timezone=named).tz if named else dt.timezone.utc


def load(path: Path) -> Config:
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    return parse(text, workflow_file(path.parent))
