"""메일의 받는 날과 다루는 기간. 이름(id)은 '종류-받는 날' 이고, AI 요약 파일 이름으로도 쓴다.

  일일 daily-2026-12-16      2026-12-16 발송, 그날 새벽에 모은 논문
  주간 weekly-2026-12-21     2026-12-21(월) 발송, 12-14 ~ 12-20 에 모은 논문
  월간 monthly-2027-01-01    2027-01-01 발송, 2026년 12월에 모은 논문
  분기 quarterly-2027-01-01  2027-01-01 발송, 2026년 10~12월에 모은 논문

'모은 날'은 논문이 매일 메일에 실린 날(Paper.day)이다.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass

from .config import Config
from .lang import say

KINDS = ("daily", "weekly", "monthly", "quarterly")
KIND_NAMES = {"daily": ("일일", "Daily"), "weekly": ("주간", "Weekly"), "monthly": ("월간", "Monthly"),
              "quarterly": ("분기", "Quarterly")}
TITLES = {"daily": ("오늘", "Today's"), "weekly": ("지난주", "Last week's"), "monthly": ("지난달", "Last month's"),
          "quarterly": ("지난 분기", "Last quarter's")}


def daily_mail() -> str:
    """매일 메일의 이름 (제목 맨 앞). 정기 메일은 Period.mail_name."""
    return say("일일 새 논문", "Daily new papers")


def weekday_name(day: int) -> str:
    """0(월요일)~6 → '월', 'Mon'."""
    return say("월화수목금토일"[day], ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")[day])


def show_date(d: dt.date, weekday: bool = True) -> str:
    """'12월 21일 (월)', 'Mon, Dec 21'. weekday=False 면 요일 없이."""
    short = say(f"{d.month}월 {d.day}일", f"{d:%b} {d.day}")
    return say(f"{short} ({weekday_name(d.weekday())})", f"{weekday_name(d.weekday())}, {short}") if weekday else short


@dataclass(frozen=True)
class Period:
    kind: str
    send_date: dt.date
    start: dt.date
    end: dt.date

    @property
    def id(self) -> str:
        return f"{self.kind}-{self.send_date.isoformat()}"

    @property
    def name(self) -> str:
        return say(*KIND_NAMES[self.kind])

    @property
    def mail_name(self) -> str:
        """메일 이름 (제목 맨 앞): '주간 주목 논문'."""
        return daily_mail() if self.kind == "daily" else say(f"{self.name} 주목 논문", f"{self.name} top papers")

    @property
    def title(self) -> str:
        return say(*TITLES[self.kind])

    @property
    def short_label(self) -> str:
        """메일 제목에 쓰는 짧은 기간: '12월 14~20일', '2026년 12월', '2026년 4분기'."""
        a, b = self.start, self.end
        if self.kind == "daily":
            return show_date(a, False)
        if self.kind == "weekly":
            if a.month == b.month:
                return say(f"{a.month}월 {a.day}~{b.day}일", f"{a:%b} {a.day}–{b.day}")
            return say(f"{show_date(a, False)}~{show_date(b, False)}", f"{show_date(a, False)} – {show_date(b, False)}")
        if self.kind == "monthly":
            return say(f"{a.year}년 {a.month}월", f"{a:%B} {a.year}")
        return say(f"{a.year}년 {self.quarter}분기", f"Q{self.quarter} {a.year}")

    @property
    def quarter(self) -> int:
        return (self.start.month - 1) // 3 + 1

    @property
    def range_label(self) -> str:
        """메일 안에 쓰는 기간: '12월 14일 ~ 20일', '2026년 4분기 (10~12월)'."""
        a, b = self.start, self.end
        if self.kind == "daily":
            return show_date(a)
        if self.kind == "weekly" and a.month == b.month:
            return say(f"{a.month}월 {a.day}일 ~ {b.day}일", self.short_label)
        if self.kind == "weekly":
            return say(f"{show_date(a, False)} ~ {show_date(b, False)}", self.short_label)
        if self.kind == "monthly":
            return self.short_label
        return say(f"{self.short_label} ({a.month}~{b.month}월)", f"{self.short_label} ({a:%b}–{b:%b})")

    def contains(self, day: str) -> bool:
        return self.start.isoformat() <= day <= self.end.isoformat()


def daily(send_date: dt.date) -> Period:
    return Period("daily", send_date, send_date, send_date)


def weekly(send_date: dt.date) -> Period:
    return Period("weekly", send_date, send_date - dt.timedelta(days=7), send_date - dt.timedelta(days=1))


def monthly(send_date: dt.date) -> Period:
    first = send_date.replace(day=1)
    end = first - dt.timedelta(days=1)
    return Period("monthly", send_date, end.replace(day=1), end)


def quarterly(send_date: dt.date) -> Period:
    q_first = dt.date(send_date.year, 3 * ((send_date.month - 1) // 3) + 1, 1)
    end = q_first - dt.timedelta(days=1)
    start = dt.date(end.year, 3 * ((end.month - 1) // 3) + 1, 1)
    return Period("quarterly", send_date, start, end)


def due_on(d: dt.date, cfg: Config) -> list[Period]:
    """d 가 받는 날인 정기 메일 (설정에서 켠 것만)."""
    out = []
    if cfg.weekly.enabled and d.weekday() == cfg.weekly_day:
        out.append(weekly(d))
    if cfg.monthly.enabled and d.day == 1:
        out.append(monthly(d))
    if cfg.quarterly.enabled and d.day == 1 and d.month in (1, 4, 7, 10):
        out.append(quarterly(d))
    return out


def recent(today: dt.date, cfg: Config, back: int = 6, ahead: int = 0) -> list[Period]:
    """받는 날이 [today-back, today+ahead] 인 정기 메일, 받는 날 순."""
    out = []
    for i in range(-back, ahead + 1):
        out.extend(due_on(today + dt.timedelta(days=i), cfg))
    return out


def parse_id(pid: str) -> Period:
    m = re.fullmatch(r"(daily|weekly|monthly|quarterly)-(\d{4}-\d{2}-\d{2})", pid.strip())
    if not m:
        raise ValueError(say(f"'{pid}' 은(는) 메일 이름이 아닙니다 (예: daily-2026-12-16, weekly-2026-12-21).",
                             f"'{pid}' is not a mail name (for example: daily-2026-12-16, weekly-2026-12-21)."))
    d = dt.date.fromisoformat(m.group(2))
    return {"daily": daily, "weekly": weekly, "monthly": monthly, "quarterly": quarterly}[m.group(1)](d)
