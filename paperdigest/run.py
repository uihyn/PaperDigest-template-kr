"""자동 실행. 실행할 때마다 '그때까지 안 한 일'만 한다. 같은 일을 두 번 하지 않는다.

  1. AI 가 올린 요약(작업 갈래나 main 의 review/)을 data 갈래로 옮긴다
     (그 앞에, 관심사의 주제 이름이 바뀌었으면 지난 논문과 점수를 새 이름으로 잇는다. themes.py)
  2. 오늘 아직 안 모았으면 (보내는 시각 10시간 전부터) 새 논문을 모은다 (Europe PMC 가 잠시 안 되면 다음 실행에서 다시)
     모은 논문에 빠진 저자 소속과 학술지 IF 도 찾아 둔다 (details.py)
  3. AI 가 요약할 때 읽을 전문을 받아 둔다: 오늘 매일 메일의 논문, 받는 날이 다가온 정기 메일의 후보
     (모은 뒤에 PMC 에 올라온 전문도 찾도록 PMC 번호를 하루 한 번 다시 확인한다). 명령을 못 돌리는 AI 에게 줄 부탁 글도 새로 쓴다 (ask.py)
  4. 보내는 시각(기본 07:00)이 되면 매일 메일을 보낸다 (35분 안이면 기다렸다가). 그때까지 온 AI 요약이 있으면 싣고,
     없으면 초록에서 고른 문장으로 보낸다 (요약을 기다리느라 늦추지 않음). 채팅 답이 그 뒤에 오면 요약본을 한 번 더 보낸다
  5. 정기 메일: AI 요약이 있으면 요약 메일. 요약이 제때 오던 사람에게는 저녁(review.wait_until)까지 기다렸다가, 아니면 바로 후보 메일
  그 앞에 메일 창구: 받은편지함의 요청('키워드: …', '찾기: …')을 처리하고 답장한다 (inbox.py)
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import ask, details, europepmc, impact, inbox, mailer, periods, render, review, themes
from .config import Config
from .interests import Interests, Profile
from .lang import many, say
from .mailer import MailError, Secrets
from .match import Matcher
from .models import Paper
from .periods import show_date
from .store import REQUEST_FILE, Store, normalize_title, open_data

log = logging.getLogger("paperdigest")

# 보내는 시각 10시간 전부터 모은다 (10:00 까지는 0시부터). GitHub 예약 실행은 몇 시간씩 늦어, 저녁에 예약한 실행이 밤중에 오는 날이 많다.
# 그때 모아 두면 Actions 를 깨우지 못하는 AI(ChatGPT 예약 작업 등)도 아침 메일 전에 요약할 수 있다. 그 뒤에 색인된 논문은 다음 날 모은다
COLLECT_LEAD = dt.timedelta(hours=10)
MAX_WAIT = dt.timedelta(minutes=35)        # 보내는 시각까지 이만큼 안이면 기다렸다 보낸다 (30분 전에 시작한 ChatGPT 예약 작업이 답을 저장하면 도는 실행까지)
DAILY_CATCHUP_DAYS = 7                     # 매일 메일을 며칠 놓쳤으면 그 논문까지 모아 보낸다
DAILY_HELPER_DAYS = 14                     # 이 안에 일일 요약이 제때 온 적이 있으면, 오늘 빠진 까닭을 메일에 한 줄 적는다
DOWN_ALARM = dt.timedelta(hours=24)        # Europe PMC 가 이만큼 계속 안 되면 실패(빨간 X)로 알린다 (하루 한 번). 그보다 짧으면 ⚠ 만
LATE_NOTE = dt.timedelta(minutes=30)       # 매일 메일이 보내는 시각보다 이만큼 늦고 그 까닭이 검색 서버면 메일에 적는다
FULLTEXT_TRIES = 4                         # 서버가 바빠 못 받은 전문을 하루에 다시 묻는 횟수. 공개된 전문이 없으면 다음 날 다시
FULLTEXT_BUDGET = 8 * 60                   # 한 번 실행에서 전문 받기에 쓸 최대 초 (나머지는 다음 실행에서)
FULLTEXT_MARGIN = 3 * 60                   # 보내는 시각 앞에서는 이만큼 남기고 멈춘다 (매일 메일이 늦지 않게)
DETAILS_BUDGET = 3 * 60                    # 한 번 실행에서 저자 소속·학술지 IF 찾기에 쓸 최대 초
DETAILS_BUDGET_LATE = 60                   # 메일 보낼 시각이 코앞이거나 지났으면 이만큼만
PMCID_DAYS = 100                           # 모은 지 이만큼 안 된 논문은 PMC 번호가 생겼는지 날마다 다시 본다 (분기 메일까지. 더 긴 메일은 받기 전날과 받는 날에)


def collect_from(send_at: dt.datetime) -> dt.datetime:
    """오늘 논문을 모으기 시작하는 시각."""
    return max(send_at - COLLECT_LEAD, send_at.replace(hour=0, minute=0))


def now_local(cfg: Config) -> dt.datetime:
    fixed = os.environ.get("PAPERDIGEST_NOW", "").strip()   # 시험용: 2026-12-21T07:00
    if fixed:
        t = dt.datetime.fromisoformat(fixed)
        return t if t.tzinfo else t.replace(tzinfo=cfg.tz)
    return dt.datetime.now(cfg.tz)


@dataclass
class Context:
    repo: Path
    cfg: Config
    interests: Interests
    store: Store
    secrets: Secrets
    now: dt.datetime
    finder: Callable = europepmc.find
    pmcids: Callable[[list[str]], dict[str, str]] = europepmc.find_pmcids
    fulltext: Callable[[Paper], str] = field(default_factory=europepmc.FullText)
    affiliations: Callable = details.fill_affiliations
    approximate: Callable[[list[str]], float | None] = impact.approximate
    sender: Callable = mailer.send
    login: Callable = mailer.check_login
    sleep: Callable[[float], None] = time.sleep
    timer: Callable[[], float] = time.monotonic
    mailbox: Callable | None = None        # 메일 창구 받은편지함 (시험용으로 바꿔 끼움)
    searcher: Callable = europepmc.quick_search  # 메일 창구 '찾기'
    push: bool = True
    report: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)   # 실패는 아니지만 알릴 것 (다음 실행에서 알아서 다시 함)
    errors: list[str] = field(default_factory=list)
    mail_off: bool = False                 # 메일 비밀값이 없으면 보내지 않고 모으기만 한다
    sent: int = 0                          # 이번 실행에서 보낸 메일 수
    problems: list[str] = field(default_factory=list)   # 메일이 못 나간 까닭의 이름: login, mail, search, secrets

    def __post_init__(self) -> None:
        self._t0 = self.timer()
        self.journals = impact.Journals(self.repo, self.store.journals, self.today)

    @property
    def today(self) -> dt.date:
        return self.now.date()

    def clock(self) -> dt.datetime:
        """지금 시각 (now 는 실행을 시작한 때라, 모으기 등에 걸린 시간을 더한다)."""
        return self.now + dt.timedelta(seconds=self.timer() - self._t0)

    def wait_until(self, t: dt.datetime) -> None:
        left = (t - self.clock()).total_seconds()
        if left > 0:
            self.sleep(left)
        self.now, self._t0 = max(t, self.clock()), self.timer()

    def at(self, t: dt.time, day: dt.date | None = None) -> dt.datetime:
        return dt.datetime.combine(day or self.today, t, tzinfo=self.cfg.tz)

    def note(self, line: str) -> None:
        log.info(line)
        self.report.append(line)

    def commit(self, message: str) -> None:
        self.store.commit(message, push=self.push)


# --------------------------------------------------------------------------- 모으기


def matchers(interests: Interests) -> list[tuple[str, Matcher]]:
    return [(p.name, Matcher(p)) for p in interests.profiles]


def collect(ctx: Context) -> list[Paper]:
    st = ctx.store.state
    end = ctx.now.astimezone(dt.timezone.utc).date()
    if st.get("collected_through"):
        start = min(dt.date.fromisoformat(st["collected_through"]), end)
        start = max(start, end - dt.timedelta(days=30))
    else:
        start = end - dt.timedelta(days=ctx.cfg.first_run_days)
    found, hits = ctx.finder(ctx.interests.profiles, start, end, ctx.cfg.include_preprints,
                             min_year=ctx.today.year - 1)
    recent = ctx.store.recent(120)
    known = {p.key for p in recent}
    known_titles = {normalize_title(p.title) for p in recent}
    preprint_titles = {normalize_title(p.title): p.key for p in recent if p.preprint}
    kept: list[Paper] = []
    ms = matchers(ctx.interests)
    for p in europepmc.unique_by_title(found):
        if p.key in known:
            continue
        if p.preprint and normalize_title(p.title) in known_titles:
            continue   # 이미 소개한 논문의 다른 판·다른 서버 프리프린트
        themes = {}
        for name, m in ms:
            tm = m.evaluate(p)
            if tm:
                themes[name] = tm
        if not themes:
            continue
        p.themes = themes
        p.day = ctx.today.isoformat()
        if not p.preprint:
            p.published_from = preprint_titles.get(normalize_title(p.title), "")
        kept.append(p)
    ctx.store.add_papers(kept)
    batch = {"at": ctx.now.isoformat(timespec="minutes"), "from": start.isoformat(), "to": end.isoformat(),
             "hits": hits, "kept": len(kept)}
    down = st.pop("collect_down", None)    # 검색 서버가 안 되던 동안 (매일 메일에 늦은 까닭을 적을 때 씀)
    if down:
        batch["down_since"] = down.get("since", "")
    st["batches"][ctx.today.isoformat()] = batch
    st["collected_through"] = end.isoformat()
    ctx.note(say(f"모으기: Europe PMC {start} ~ {end} 에 들어온 논문 중 검색식에 맞는 {hits}편 → 새 관심 논문 {len(kept)}편",
                 f"Collecting: Europe PMC added {many(hits, 'paper')} matching the queries from {start} to {end} → "
                 f"{many(len(kept), 'new match', 'new matches')}"))
    ctx.commit(say(f"모음 {ctx.today}: 새 관심 논문 {len(kept)}편",
                   f"Collected {ctx.today}: {many(len(kept), 'new match', 'new matches')}"))
    return kept


# --------------------------------------------------------------------------- 매일 메일


def next_periodic_label(ctx: Context) -> str:
    for i in range(1, 8):
        d = ctx.today + dt.timedelta(days=i)
        for period in periods.due_on(d, ctx.cfg):
            if period.kind == "weekly":
                return say(f"{show_date(d)} {period.mail_name}", f"{period.mail_name} mail on {show_date(d)}")
    return ""


def send_mail(ctx: Context, mail: render.Mail) -> bool:
    if ctx.mail_off:
        ctx.note(say(f"보내지 못함 (메일 비밀값 없음): {mail.subject}", f"Not sent (mail secrets missing): {mail.subject}"))
        return False
    try:
        ctx.sender(mail, ctx.secrets, ctx.cfg)
    except MailError as e:
        ctx.errors.append(f"{mail.subject}: {e}")
        ctx.problems.append(e.code)
        log.error("✘ %s", e)
        return False
    ctx.sent += 1
    ctx.note(say(f"보냄: {mail.subject}", f"Sent: {mail.subject}"))
    return True


def late_note(ctx: Context) -> str:
    """검색 서버(Europe PMC)가 안 돼 매일 메일이 늦었으면 그 까닭 한 줄 (아니면 "")."""
    send_at = ctx.at(ctx.cfg.send_time)
    since = (ctx.store.batch(ctx.today.isoformat()) or {}).get("down_since")
    if not since or ctx.now < send_at + LATE_NOTE:
        return ""
    try:
        t = dt.datetime.fromisoformat(since)
    except (TypeError, ValueError):
        return ""
    t = t.replace(tzinfo=ctx.cfg.tz) if t.tzinfo is None else t.astimezone(ctx.cfg.tz)
    when = t.strftime("%H:%M") if t.date() == ctx.today else f"{show_date(t.date())} {t:%H:%M}"
    return say(f"논문 검색 서버(Europe PMC)가 {when}부터 한동안 응답하지 않아 평소({send_at:%H:%M})보다 늦게 보냅니다. "
               "그사이 들어온 논문도 모두 담았습니다.",
               f"The paper search server (Europe PMC) did not answer for a while from {when}, so this mail is later than "
               f"usual ({send_at:%H:%M}). Papers that came in meanwhile are all included.")


def ask_file(ctx: Context, profile: Profile, mails: list[periods.Period]) -> ask.Ask | None:
    """요약 없이 나가는 메일에 붙일 부탁 (채팅에 올리면 요약을 받는 파일). 덧붙이는 것이라 만들다 실패해도 메일은 보낸다."""
    try:
        found = [(m, [review.build_section(ctx.store, ctx.cfg, profile, m)]) for m in mails]
        return ask.attachment(ctx.store, ctx.cfg, [(m, secs) for m, secs in found if secs[0].candidates])
    except Exception as e:
        log.exception(say("AI 채팅용 첨부 파일 오류", "Error while making the file for AI chats"))
        ctx.warnings.append(say(f"AI 채팅용 첨부 파일을 만들지 못해 빼고 보냅니다: {e}",
                                f"Could not make the file for AI chats, so the mail goes without it: {e}"))
        return None


def send_daily(ctx: Context, day: dt.date | None = None) -> None:
    """매일 메일. day 는 어느 날의 메일인지 (없으면 오늘)."""
    if not ctx.cfg.daily_enabled:
        return
    day = day or ctx.today
    late = late_note(ctx) if day == ctx.today else ""
    for profile in ctx.interests.profiles:
        if "daily" not in profile.mails:
            continue
        theme = f" · {profile.name}" if profile.name else ""
        last = ctx.store.state["daily"].get(profile.name, "")
        if last >= day.isoformat():
            continue
        start = day - dt.timedelta(days=DAILY_CATCHUP_DAYS)
        if last:
            start = max(start, dt.date.fromisoformat(last) + dt.timedelta(days=1))
        papers = [p for p in ctx.store.papers(start, day) if profile.name in p.themes]
        reviews = review.daily_results(ctx.store, ctx.cfg, profile, papers)
        if papers or ctx.cfg.daily_send_when_empty:
            plain = bool(papers) and not reviews and ctx.cfg.daily_reviewed      # 받을 수 있는 요약 없이 나가는 메일
            missing = review.helper(ctx.store, ctx.today, DAILY_HELPER_DAYS, ("daily",)) if plain else ""
            days = [periods.daily(dt.date.fromisoformat(d)) for d in sorted({p.day for p in papers})]
            ctx.journals.label(papers)
            mail = render.daily(papers, profile, ctx.cfg, day, next_periodic_label(ctx), late=late, reviews=reviews,
                                missing=missing, ask=ask_file(ctx, profile, days) if plain else None)
            if not send_mail(ctx, mail):
                continue
        else:
            ctx.note(say(f"매일 메일{theme}: 새 관심 논문이 없어 보내지 않음", f"Daily mail{theme}: no new matches, so nothing was sent"))
        ctx.store.state["daily"][profile.name] = day.isoformat()
        ctx.commit(say(f"매일 메일 {day}{theme}: {len(papers)}편", f"Daily mail {day}{theme}: {many(len(papers), 'paper')}")
                   + (say(f" (AI 평가 {len(reviews)}편)", f" ({len(reviews)} rated by an AI)") if reviews else ""))


def send_daily_again(ctx: Context) -> None:
    """매일 메일이 요약 없이 나간 뒤에 채팅 답이 왔으면(review.import_reviews 가 daily_again 에 적어 둠) 요약본을 한 번 더 보낸다."""
    queue = ctx.store.state["daily_again"]
    for profile in ctx.interests.profiles:
        mine = sorted(pid for pid, themes in queue.items() if profile.name in themes)
        if not mine:
            continue
        days = [periods.parse_id(pid).send_date for pid in mine]
        papers = [p for d in days for p in ctx.store.papers(d, d) if profile.name in p.themes]
        reviews = review.daily_results(ctx.store, ctx.cfg, profile, papers)
        if reviews:
            ctx.journals.label(papers)
            mail = render.daily(papers, profile, ctx.cfg, days[-1], next_periodic_label(ctx), reviews=reviews, again=True)
            if not send_mail(ctx, mail):
                continue        # 다음 실행에서 다시
        for pid in mine:
            queue[pid].remove(profile.name)
            if not queue[pid]:
                del queue[pid]
        theme = f" · {profile.name}" if profile.name else ""
        ctx.commit(say(f"매일 메일 요약본 {', '.join(mine)}{theme}: AI 평가 {len(reviews)}편",
                       f"Daily mail again with summaries {', '.join(mine)}{theme}: {len(reviews)} rated by an AI"))


# --------------------------------------------------------------------------- 전문 받아 두기


def _tries(ctx: Context) -> dict[str, int]:
    """오늘 전문(논문 key)과 PMC 번호("PMC")를 물어본 횟수. 날이 바뀌면 처음부터 다시 센다."""
    today = ctx.today.isoformat()
    if ctx.store.state.get("fulltext", {}).get("day") != today:
        ctx.store.state["fulltext"] = {"day": today, "tries": {}}
    return ctx.store.state["fulltext"]["tries"]


def refresh_pmcids(ctx: Context) -> None:
    """모은 뒤에 PMC 번호가 생긴 논문을 찾아 기록에 더한다 (하루 한 번). 학술지 논문은 모은 날에는 번호가 없다가 며칠 안에
    공개 전문이 올라오는 일이 많다. 번호가 있으면 전문을 받을 수 있고 메일에 '전문 (PMC)' 링크도 붙는다."""
    tries = _tries(ctx)
    due = periods.recent(ctx.today, ctx.cfg, back=0, ahead=1)
    days = max([PMCID_DAYS, *((ctx.today - period.start).days for period in due)])
    papers = [p for p in ctx.store.recent(days) if p.pmid and not p.pmcid]
    if not papers or tries.get("PMC", 0) >= FULLTEXT_TRIES:
        return
    try:
        found = ctx.pmcids([p.pmid for p in papers])
    except europepmc.SourceError as e:
        log.info(say("PMC 번호를 확인하지 못했습니다 (다음 실행에서 다시): %s", "Could not check PMC numbers (will retry in the next run): %s"), e)
        tries["PMC"] = tries.get("PMC", 0) + 1
        return
    tries["PMC"] = FULLTEXT_TRIES
    n = ctx.store.update_papers({p.key: {"pmcid": found[p.pmid]} for p in papers if p.pmid in found})
    if n:
        ctx.note(say(f"PMC 번호 확인: 모은 뒤에 공개 전문이 올라온 논문 {n}편",
                     f"PMC numbers checked: {many(n, 'paper')} became free to read after collection"))


def _fulltext_wanted(ctx: Context):
    """전문을 받아 둘 논문, 먼저 읽을 것부터: 아직 안 보낸 오늘 매일 메일의 논문, 그다음 받는 날이 오늘·내일인 정기 메일의 후보."""
    due = periods.recent(ctx.today, ctx.cfg, back=0, ahead=1)
    unsent = any("daily" in p.mails and ctx.store.state["daily"].get(p.name, "") < ctx.today.isoformat()
                 for p in ctx.interests.profiles)
    if ctx.cfg.daily_reviewed and unsent:
        due.insert(0, periods.daily(ctx.today))
    tries = _tries(ctx)
    seen: set[str] = set()
    for period in due:
        if ctx.store.review(period.id) is not None:
            continue
        for sec in review.build_sections(ctx.store, ctx.cfg, ctx.interests, period):
            for p in review.reading_list(sec, ctx.cfg.review_full_text):
                if p.key in seen or ctx.store.has_fulltext(p.key) or tries.get(p.key, 0) >= FULLTEXT_TRIES:
                    continue
                seen.add(p.key)
                yield p


def prepare_fulltext(ctx: Context, budget: float = FULLTEXT_BUDGET) -> None:
    """AI 가 요약할 때 읽을 전문을 받아 두고 부탁 글을 새로 쓴다. 끝나면 오늘 기록에 prepared 를 적는다 (예약 작업이 이것을 보고 시작함)."""
    if ctx.cfg.review_full_text > 0:
        deadline = ctx.timer() + budget
        refresh_pmcids(ctx)
        tries = _tries(ctx)
        got = 0
        for p in _fulltext_wanted(ctx):
            if ctx.timer() > deadline:     # 서버가 느릴 때 실행이 너무 길어지지 않게
                ctx.note(say("전문 받기: 오래 걸려 나머지는 다음 실행에서 받습니다", "Full texts: taking long, so the rest is left for the next run"))
                break
            try:
                text = ctx.fulltext(p)
            except europepmc.SourceError:  # 서버가 바쁨: 다음 실행에서 다시
                tries[p.key] = tries.get(p.key, 0) + 1
                continue
            tries[p.key] = FULLTEXT_TRIES  # 받았거나 공개된 전문이 없음: 오늘은 더 묻지 않는다
            if text:
                ctx.store.save_fulltext(p.key, text)
                got += 1
        if got:
            ctx.note(say(f"전문 받기: {got}편", f"Full texts: {got} saved"))
    batch = ctx.store.batch(ctx.today.isoformat())
    if batch is not None:
        batch["prepared"] = True
    write_request(ctx)
    ctx.commit(say("전문 받아 둠", "Full texts saved"))


def write_request(ctx: Context) -> None:
    """명령을 못 돌리는 AI(ChatGPT 예약 작업 등)가 GitHub 에서 읽을 부탁 글을 지금 기다리는 메일로 새로 쓴다."""
    try:
        mails = review.waiting(ctx.store, ctx.cfg, ctx.interests, ctx.today, sent_too=True)
        ctx.store.save_request(ask.request(ctx.store, ctx.cfg, mails, ctx.today))
    except Exception as e:
        log.exception(say("AI 에게 줄 부탁 글 오류", "Error while writing the request for AIs"))
        ctx.warnings.append(say(f"AI 예약 작업이 읽을 {REQUEST_FILE} 을 새로 쓰지 못했습니다: {e}",
                                f"Could not rewrite {REQUEST_FILE}, which scheduled AI tasks read: {e}"))


# --------------------------------------------------------------------------- 정기 메일


def send_periodic(ctx: Context, force: bool) -> None:
    send_at = ctx.at(ctx.cfg.send_time)
    helper = review.helper(ctx.store, ctx.today)     # 요약이 제때 오던 사람에게만 저녁까지 기다렸다가 후보 메일
    wait_until = ctx.at(ctx.cfg.wait_until) if helper else send_at
    for period in periods.recent(ctx.today, ctx.cfg, back=6):
        status = ctx.store.state["periodic"].setdefault(period.id, {})
        data = ctx.store.review(period.id)
        for profile in ctx.interests.profiles:
            if period.kind not in profile.mails:
                continue
            mode = status.get(profile.name, {}).get("mode")
            if mode in ("review", "empty"):
                continue
            sec = review.build_section(ctx.store, ctx.cfg, profile, period, data)
            label = say(f"{period.name} 메일", f"{period.name} mail") + f" {period.id}" + (f" · {profile.name}" if profile.name else "")
            if not sec.candidates:
                status[profile.name] = {"mode": "empty", "at": ctx.now.isoformat(timespec="minutes")}
                if sec.same_as:
                    shorter = sec.same_as.name
                    ctx.note(say(f"{label}: {shorter} 메일과 논문이 똑같아 보내지 않음", f"{label}: the same papers as in the {shorter.lower()} mail, so nothing was sent"))
                    ctx.commit(say(f"{period.id}: {shorter} 메일과 같음", f"{period.id}: same as the {shorter.lower()} mail"))
                else:
                    ctx.note(say(f"{label}: 이 기간에 관심 논문이 없어 보내지 않음", f"{label}: no matches in this period, so nothing was sent"))
                    ctx.commit(say(f"{period.id}: 관심 논문 없음", f"{period.id}: no matches"))
                continue
            ctx.journals.label(sec.candidates)
            rsec = review.section_data(data, profile.name)
            due = force or period.send_date < ctx.today or ctx.now >= send_at
            if rsec is not None:
                if not due:
                    continue
                rsec = review.with_earlier(sec, rsec)
                picks = review.picks_of(sec, rsec, ctx.cfg)
                mail = render.periodic(period, profile, ctx.cfg, sec.candidates, rsec, picks, late=(mode == "fallback"),
                                       by=review.written_by(data, profile.name), total=sec.total)
                if send_mail(ctx, mail):
                    status[profile.name] = {"mode": "review", "at": ctx.now.isoformat(timespec="minutes"),
                                            "papers": len(picks)}
                    ctx.commit(say(f"{period.id}: AI 요약 메일 ({len(picks)}편)",
                                   f"{period.id}: mail with AI summaries ({many(len(picks), 'paper')})"))
            elif mode == "fallback":
                continue   # 후보 메일은 보냈고 요약을 기다리는 중
            elif force or period.send_date < ctx.today or ctx.now >= wait_until:
                mail = render.periodic(period, profile, ctx.cfg, sec.candidates, None, [], by=helper,
                                       ask=ask_file(ctx, profile, [period]), total=sec.total)
                if send_mail(ctx, mail):
                    status[profile.name] = {"mode": "fallback", "at": ctx.now.isoformat(timespec="minutes")}
                    ctx.commit(say(f"{period.id}: 후보 메일 (요약 전)", f"{period.id}: candidate mail (no summaries yet)"))
            elif helper:
                ctx.note(say(f"{label}: {helper} 요약을 기다리는 중 (없으면 {ctx.cfg.wait_until.strftime('%H:%M')} 뒤 후보 메일)",
                             f"{label}: waiting for the {helper} summaries (without them, the candidate mail goes out after "
                             f"{ctx.cfg.wait_until.strftime('%H:%M')})"))


# --------------------------------------------------------------------------- 한 번 실행


def collect_failed(ctx: Context, e: europepmc.SourceError, force: bool) -> None:
    """모으기 실패. 일시 오류면 다음 자동 실행이 다시 모은다 (collected_through 가 그대로라 그사이 논문도 빠지지 않음).

    검색 서버 장애는 보통 몇 시간 안에 풀리고 따로 할 일도 없으므로 ⚠ 경고만 남긴다 (실행은 초록 체크).
    하루(DOWN_ALARM) 넘게 계속 안 될 때만 하루 한 번 실패(빨간 X)로 알린다."""
    st = ctx.store.state
    ctx.problems.append("search")
    if not e.transient:
        ctx.errors.append(say(f"모으기 실패: {e}", f"Collecting failed: {e}"))
        return
    down = st.get("collect_down") or {}
    try:
        since = dt.datetime.fromisoformat(down["since"])
        if since.tzinfo is None:
            since = since.replace(tzinfo=ctx.cfg.tz)
    except (KeyError, TypeError, ValueError):
        since = ctx.now
    st["collect_down"] = {"since": since.isoformat(timespec="minutes"), "tries": int(down.get("tries", 0) or 0) + 1}
    if force:
        ctx.errors.append(say(f"모으기: Europe PMC(논문 검색 서버)가 잠시 응답하지 않아 이번에는 논문을 모으지 못했습니다 ({e}). "
                              "몇 분 뒤 다시 실행해 보세요.",
                              "Collecting: Europe PMC (the paper search server) did not answer, so no papers were collected "
                              f"this time ({e}). Please run it again in a few minutes."))
        return
    if ctx.now - since >= DOWN_ALARM and st.get("collect_alarm") != ctx.today.isoformat():
        st["collect_alarm"] = ctx.today.isoformat()
        t = since.astimezone(ctx.cfg.tz)
        ctx.errors.append(say(f"모으기: Europe PMC(논문 검색 서버)가 {show_date(t.date())} {t:%H:%M}부터 하루 넘게 응답하지 않아 "
                              f"매일 메일을 보내지 못하고 있습니다 ({e}). 자동 실행마다 계속 다시 모으고, 서버가 돌아오면 그사이 "
                              "논문까지 빠짐없이 보냅니다. 며칠째 이어지면 europepmc.org 에 접속되는지, 공지가 있는지 확인해 주세요.",
                              "Collecting: Europe PMC (the paper search server) has not answered for more than a day, since "
                              f"{show_date(t.date())} {t:%H:%M}, so the daily mail cannot be sent ({e}). Every automatic run "
                              "keeps trying, and once the server is back you get everything that came in meanwhile. If this "
                              "goes on for days, check whether europepmc.org opens and whether it shows a notice."))
        return
    ctx.warnings.append(say(f"모으기: Europe PMC(논문 검색 서버)가 잠시 응답하지 않아 다음 자동 실행에서 다시 모읍니다 ({e}). "
                            "그사이 나온 논문도 그때 함께 모읍니다.",
                            "Collecting: Europe PMC (the paper search server) did not answer, so the next automatic run "
                            f"tries again ({e}). Papers that come in meanwhile are collected then."))


def schedule_note(cron: str, now: dt.datetime, zone: dt.tzinfo = dt.timezone.utc) -> str:
    """GitHub 예약 실행이면 원래 시각과 얼마나 늦게 시작했는지 한 줄 (실행 기록의 진단용). cron 은 'M H * * *' 나 'M H,H,… * * *'.
    zone 은 cron 을 적은 시간대: 세계 표준시, 또는 실행 파일의 timezone 줄."""
    m = re.fullmatch(r"(\d{1,2}) (\d{1,2}(?:,\d{1,2})*) \* \* \*", " ".join(cron.split()))
    if not m:
        return ""
    there = now.astimezone(zone)
    try:
        today = [there.replace(hour=int(h), minute=int(m.group(1)), second=0, microsecond=0) for h in m.group(2).split(",")]
    except ValueError:
        return ""
    planned = max(t if t <= there else t - dt.timedelta(days=1) for t in today)       # 지난 예정 시각 가운데 가장 가까운 것
    late = int((there - planned).total_seconds() // 60)
    when = planned.astimezone(now.tzinfo).strftime("%H:%M")
    if late < 10:
        return say(f"예약 실행: {when} 예정", f"Scheduled run: planned for {when}")
    gap = say(f"{late // 60}시간 {late % 60}분", f"{late // 60} h {late % 60} min") if late >= 60 else say(f"{late}분", f"{late} min")
    return say(f"예약 실행: {when} 예정이던 실행을 GitHub 가 {gap} 늦게 시작했습니다",
               f"Scheduled run: planned for {when}, but GitHub started it {gap} late")


def take_reviews(ctx: Context) -> None:
    got = review.import_reviews(ctx.repo, ctx.store, ctx.cfg, ctx.interests, ctx.now)
    ctx.errors += got.broken
    ctx.warnings += [w for w in got.flawed if w not in ctx.warnings]      # 한 번 실행에서 두 번 볼 때도 알림은 한 번
    if got.taken:
        ctx.note(say(f"{' · '.join(sorted(set(got.taken.values())))} 요약 도착: ",
                     f"Summaries arrived from {', '.join(sorted(set(got.taken.values())))}: ") + ", ".join(sorted(got.taken)))
    if got.taken or got.broken:
        ctx.commit(say("AI 요약 옮김: ", "AI summaries taken in: ")
                   + (", ".join(sorted(got.taken)) or say("없음 (읽지 못한 답)", "none (an answer could not be read)")))
    if ctx.push:
        review.clean_up(ctx.repo, got)


def tick(ctx: Context, force: bool = False) -> None:
    send_at = ctx.at(ctx.cfg.send_time)
    if ctx.store.batch(ctx.today.isoformat()) is None:
        if force or ctx.now >= collect_from(send_at):
            try:
                collect(ctx)
            except europepmc.SourceError as e:   # 검색 서버가 잠시 안 돼도 정기 메일 등 나머지 일은 한다
                log.warning(say("모으기 실패: %s", "Collecting failed: %s"), e)
                collect_failed(ctx, e, force)
        else:
            ctx.note(say(f"모으기: 아직 이릅니다 ({collect_from(send_at).strftime('%H:%M')}부터)",
                         f"Collecting: too early (starts at {collect_from(send_at).strftime('%H:%M')})"))
            eve = ctx.today - dt.timedelta(days=1)
            if ctx.store.batch(eve.isoformat()) is not None:      # 저녁에 받는 사람: 예약 실행이 늦어 자정을 넘겼으면 어제 메일을 이제라도 보낸다
                send_daily(ctx, eve)
    has_batch = ctx.store.batch(ctx.today.isoformat()) is not None
    if has_batch:
        early = send_at - ctx.clock() > dt.timedelta(seconds=DETAILS_BUDGET + FULLTEXT_MARGIN)
        try:
            details.prepare(ctx, DETAILS_BUDGET if early else DETAILS_BUDGET_LATE)
        except Exception as e:   # 덧붙이는 정보 때문에 메일이 막히지 않게
            log.exception(say("저자 소속·학술지 IF 오류", "Error while looking up affiliations and journal IF"))
            ctx.warnings.append(say(f"저자 소속·학술지 IF 를 찾다 문제가 생겨 빠진 채로 보냅니다: {e}",
                                    "Something went wrong while looking up affiliations and journal IF, so the mail goes "
                                    f"without some of them: {e}"))
    prepared = False
    if has_batch and not force and ctx.now < send_at:
        left = (send_at - ctx.clock()).total_seconds()
        if left > FULLTEXT_MARGIN:      # 보내는 시각이 코앞이면 메일부터 보내고 받는다
            prepare_fulltext(ctx, min(FULLTEXT_BUDGET, left - FULLTEXT_MARGIN))
            prepared = True
        wait = send_at - ctx.clock()
        if wait <= MAX_WAIT:
            ctx.note(say(f"보내는 시각 {send_at.strftime('%H:%M')} 까지 {max(0, int(wait.total_seconds() // 60))}분 기다립니다",
                         f"Waiting {max(0, int(wait.total_seconds() // 60))} min until {send_at.strftime('%H:%M')}, the time "
                         "to send"))
            ctx.wait_until(send_at)
            take_reviews(ctx)           # 기다리는 동안 올라온 일일 요약까지 싣는다
    if has_batch and (force or ctx.now >= send_at):
        send_daily(ctx)
    send_daily_again(ctx)
    if force:
        leave_result(ctx)
    if has_batch and not prepared:
        prepare_fulltext(ctx)
    send_periodic(ctx, force)


def leave_result(ctx: Context) -> None:
    """'지금 보내기'가 어떻게 되었는지 곧바로 기록에 올린다. 설치 페이지(docs/setup)가 이것을 읽고 다음에 할 일을 알려 준다.
    못 보낸 까닭은 이름만 적는다 (오류 글에는 메일 주소가 들어 있을 수 있음)."""
    batch = ctx.store.batch(ctx.today.isoformat()) or {}
    ctx.store.state["last"] = {"run": os.environ.get("GITHUB_RUN_ID", ""), "sent": ctx.sent, "found": batch.get("kept", 0),
                               "problems": sorted(set(ctx.problems))}
    ctx.commit(say("지금 보내기 결과", "Result of Send now"))


def run_once(repo: Path, cfg: Config, interests: Interests, secrets: Secrets, now: dt.datetime,
             force: bool = False, **overrides) -> Context:
    """Actions 한 번 실행: data 갈래 열기 → AI 요약 옮기기 → tick → 기록 올리기. force 는 '지금 보내기'."""
    store = Store(open_data(repo, create=True), now.date())
    ctx = Context(repo=repo, cfg=cfg, interests=interests, store=store, secrets=secrets, now=now, **overrides)
    if followed := themes.follow(store, interests, now):      # 관심사를 주제로 나누거나 이름을 바꿨으면 지난 기록부터 잇는다
        ctx.note(followed)
        ctx.commit(followed)
    take_reviews(ctx)
    if not secrets.ready:
        ctx.mail_off = True
        ctx.problems.append("secrets")
        ctx.errors.append(say("메일 비밀값이 없어 메일을 보내지 못했습니다: ",
                              "No mail was sent, because mail secrets are missing: ") + ", ".join(secrets.missing())
                          + say(" (저장소 Settings → Secrets and variables → Actions 에 넣으세요. 논문 모으기는 계속합니다)",
                                " (add them in the repository: Settings → Secrets and variables → Actions. Collecting papers "
                                "goes on)"))
    elif force:                 # 기다리는 사람이 있으니, 앱 비밀번호가 틀렸으면 몇 분 모으기 전에 바로 알린다
        try:
            ctx.login(secrets, cfg)
        except MailError as e:
            ctx.errors.append(str(e))
            ctx.problems.append(e.code)
            leave_result(ctx)
            return ctx
    try:
        inbox.check(ctx, mailbox=ctx.mailbox, searcher=ctx.searcher)
    except Exception as e:   # 메일 창구에 문제가 있어도 매일·정기 메일은 보낸다
        log.exception(say("메일 창구 오류", "Mail request error"))
        ctx.errors.append(say(f"메일 창구 오류: {e}", f"Mail request error: {e}"))
    tick(ctx, force)
    ctx.commit(say(f"기록 {ctx.now.strftime('%Y-%m-%d %H:%M')}", f"Records {ctx.now.strftime('%Y-%m-%d %H:%M')}"))
    return ctx


def test_mail(repo: Path, cfg: Config, interests: Interests, secrets: Secrets, now: dt.datetime,
              finder: Callable = europepmc.find, sender: Callable = mailer.send,
              affiliations: Callable = details.fill_affiliations, approximate: Callable = impact.approximate) -> list[str]:
    """시험 메일: 지난 며칠의 실제 논문으로 [시험] 매일 메일을 보낸다. 기록은 바꾸지 않는다."""
    end = now.astimezone(dt.timezone.utc).date()
    start = end - dt.timedelta(days=cfg.first_run_days)
    found, hits = finder(interests.profiles, start, end, cfg.include_preprints, min_year=now.year - 1)
    journals = impact.Journals(repo, {}, now.date())
    sent = []
    for profile in interests.profiles:
        m = Matcher(profile)
        papers = []
        for p in found:
            tm = m.evaluate(p)
            if tm:
                p.themes[profile.name] = tm
                papers.append(p)
        papers.sort(key=lambda p: -p.match(profile.name).score)
        details.complete(papers, journals, DETAILS_BUDGET, cfg.daily_max_cards, affiliations, approximate)
        mail = render.daily(papers, profile, cfg, now.date(), test=True)
        sender(mail, secrets, cfg)
        sent.append(say(f"{mail.subject} (검색식에 맞는 {hits}편 중 관심 논문 {len(papers)}편)",
                        f"{mail.subject} ({many(len(papers), 'match', 'matches')} among {many(hits, 'paper')} found by the "
                        "queries)"))
    return sent


def dump(papers: list[Paper], limit: int = 40) -> str:
    return "\n".join(json.dumps(p.to_dict(), ensure_ascii=False) for p in papers[:limit])
