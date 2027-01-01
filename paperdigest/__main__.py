"""명령줄.

  python3 -m paperdigest workflow [자동|점검|시험 메일|지금 보내기]   GitHub Actions 가 부르는 명령
  python3 -m paperdigest review pending                            AI 예약 작업: 요약을 기다리는 일일·정기 메일
  python3 -m paperdigest review collect                            (새벽) 오늘 논문 모으기가 끝나기를 기다림, 아직이면 Actions 를 깨움
  python3 -m paperdigest review start <이름>                        후보 보기 + review/<이름>.json 틀 만들기
  python3 -m paperdigest review check <이름>                        검사 (요약할 논문 정하고 요약 칸 더하기)
  python3 -m paperdigest interests                                 관심사.md·config.toml 이 읽히는지 확인

내보내는 글의 말(한국어·영어)은 config.toml 의 language 가 정한다 (lang.py).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import os
import statistics
import sys
from pathlib import Path

from . import config as config_mod
from . import (affiliation, details, europepmc, impact, inbox, interests as interests_mod, mailer, periods, privacy,
               review, run, wake)
from .config import Config, ConfigError
from .interests import MAIL_NAMES, Interests, InterestsError, interests_file
from .lang import many, say
from .match import Matcher, score_text
from .models import Paper
from .periods import show_date, weekday_name
from .store import MAIN_BRANCH, Store, StoreError, git, open_data

log = logging.getLogger("paperdigest")
ACTIONS = {name.lower().replace(" ", ""): action for action, names in wake.ACTIONS.items() for name in (action, *names)}


def setup_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)


def in_actions() -> bool:
    return os.environ.get("GITHUB_ACTIONS") == "true"


def summary(lines: list[str]) -> None:
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path and lines:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")


def error(msg: str) -> None:
    if in_actions():
        print("::error::" + msg.replace("\n", "%0A"))
    log.error("✘ %s", msg)


def warning(msg: str) -> None:
    if in_actions():
        print("::warning::" + msg.replace("\n", "%0A"))
    log.warning("⚠ %s", msg)


def load_settings(repo: Path) -> tuple[Config, Interests]:
    cfg = config_mod.load(repo / "config.toml")
    ints = interests_mod.load(repo / interests_file())
    for w in ints.warnings:
        if in_actions():
            print("::warning::" + w)
        log.warning("! %s", w)
    return cfg, ints


# --------------------------------------------------------------------------- 점검


def describe_settings(cfg: Config, ints: Interests) -> list[str]:
    if not cfg.enabled("daily"):
        daily = say("끔", "off")
    elif cfg.daily_reviewed:
        ai = cfg.period("daily").max_picks
        daily = say(f"켬 (AI 요약 최대 {ai}편)", f"on (up to {many(ai, 'AI summary', 'AI summaries')})")
    else:
        daily = say("켬 (AI 요약 끔)", "on (AI summaries off)")
    parts = [say("메일 시각", "mail at") + f" {cfg.send_time.strftime('%H:%M')} ({cfg.timezone})",
             say("매일 메일", "daily mail") + f" {daily}"]
    if cfg.enabled("weekly"):
        day = weekday_name(cfg.weekly_day)
        parts.append(say(f"주간 {day}요일 {cfg.period('weekly').papers_label}", f"weekly on {day}, {cfg.period('weekly').papers_label}"))
    for kind in periods.MONTHS:
        if cfg.enabled(kind):
            names = {"monthly": ("월간 1일", "monthly on the 1st")}.get(kind) or periods.KIND_NAMES[kind]
            count = cfg.period(kind).papers_label
            parts.append(say(f"{names[0]} {count}", f"{names[1].lower()}, {count}"))
    only = [say(*periods.KIND_NAMES[kind]) for kind in periods.KINDS if cfg.enabled(kind) and cfg.period(kind).only_must_read]
    if only:
        parts.append(say(f"꼭 볼 논문만 싣는 메일 {'·'.join(only)}", f"must-read papers only: {', '.join(only).lower()}"))
    limits = ", ".join(say(f"{korean} {most}편", f"{english.lower()} {most}") for kind, (korean, english) in periods.KIND_NAMES.items()
                       if cfg.enabled(kind) and (most := cfg.period(kind).max_papers))
    parts.append(say(f"한 통의 최대 논문 수 {limits or '제한 없음'}", f"most papers in one mail: {limits or 'no limit'}"))
    lines = [say("✔ 설정 파일(config.toml): ", "✔ Settings (config.toml): ") + " · ".join(parts)]
    for p in ints.profiles:
        head = say(f"테마 '{p.name}'", f"Theme '{p.name}'") if p.name else interests_file()
        mails = say("·", ", ").join(say(*MAIL_NAMES[k]) for k in periods.KINDS if k in p.mails)
        lines.append(say(f"✔ {head}: 키워드 줄 {len(p.keywords)} · 주목 저자 {len(p.authors)} · 제외어 {len(p.exclude)} · "
                         f"연구 주제 {len(p.topics)} · 주장 {len(p.claims)} · 연구 요약 {len(p.summary)}자 · 받을 메일 {mails or '없음'}",
                         f"✔ {head}: {many(len(p.keywords), 'keyword line')} · {many(len(p.authors), 'author')} to follow · "
                         f"{many(len(p.exclude), 'exclusion')} · {many(len(p.topics), 'research topic')} · "
                         f"{many(len(p.claims), 'claim')} · research summary {len(p.summary)} characters · mails: "
                         f"{mails or 'none'}"))
    lines.append(describe_search(ints))
    return lines


CHECK_SHOW = 15     # '점검'에서 보여 줄 논문 수
MANY_SEARCHES = 8   # 한 번 모을 때 Europe PMC 에 나눠 묻는 수가 이보다 많으면 알림 (모으기가 느려지고 서버 오류에 약해짐)


def describe_search(ints: Interests) -> str:
    """키워드·주목 저자로 만든 검색식이 Europe PMC 에 몇 번 나눠 묻게 되는지 (관심사를 늘릴 때 보는 눈금)."""
    clauses = europepmc.interest_clauses(ints.profiles)
    n = len(europepmc.chunk_groups(clauses))
    head = say(f"검색식: 키워드 줄·주목 저자 {len(clauses)}개 → 한 번 모을 때 Europe PMC 에 {n}번 나눠 찾음",
               f"Search: {many(len(clauses), 'keyword line or author', 'keyword lines and authors')} → asked of Europe PMC "
               f"in {many(n, 'query', 'queries')} each time papers are collected")
    if n > MANY_SEARCHES:
        return say(f"⚠ {head}. 많으면 모으기가 느려지고 검색 서버 오류에 약해집니다 ({MANY_SEARCHES}번 이하 권장). "
                   "같은 뜻의 줄을 합치거나 덜 중요한 키워드·저자를 빼 보세요.",
                   f"⚠ {head}. Too many make collecting slow and prone to errors of the search server ({MANY_SEARCHES} or "
                   "fewer recommended). Merge lines that mean the same, or drop less important keywords and authors.")
    return f"✔ {head}"


def paper_note(p: Paper) -> str:
    """점검에 보일 논문 정보: '(Genes Dev · IF 7.4 · 2026-12-18 · University of Toronto, Canada)'. 소속은 마지막 저자의 것."""
    last = len(p.authors) - 1
    places = affiliation.numbered(p, [last])[0] if p.authors else []
    return f"({' · '.join(filter(None, [p.journal, p.impact.label if p.impact else '', p.pub_date, *places[:1]]))})"


def describe_details(papers: list[Paper], journals: impact.Journals, today: dt.date) -> list[str]:
    """저자 소속과 학술지 IF 를 얼마나 찾았는지."""
    articles = [p for p in papers if not p.preprint]
    official = sum(1 for p in articles if p.impact and p.impact.year)
    estimated = sum(1 for p in articles if p.impact and not p.impact.year)
    unknown, placed = len(articles) - official - estimated, sum(1 for p in papers if p.affiliations)
    table, n = impact.table_file(), len(journals.official)
    filled = (say(f"{table} 에 {journals.year}년 값 {n}종", f"{table} has {n} values for {journals.year}") if journals.year
              else say(f"{table} 비어 있음", f"{table} is empty"))
    lines = [say(f"✔ 저자 소속·학술지 IF: {len(papers)}편 중 소속 {placed}편 · 학술지 논문 {len(articles)}편의 IF 는 공식 {official} · "
                 f"추정 {estimated} · 못 찾음 {unknown} ({filled})",
                 f"✔ Affiliations and journal IF: affiliations for {placed} of {many(len(papers), 'paper')} · IF of "
                 f"{many(len(articles), 'journal article')}: {official} official, {estimated} estimated, {unknown} not found "
                 f"({filled})")]
    if impact.outdated(journals.year, today):
        lines.append(say(f"· 새 학술지 IF 가 나왔습니다. AI 에게 '{table} 를 올해 IF 로 고쳐 줘' 라고 해 보세요",
                         f"· New impact factors are out. Try asking your AI to 'update {table} with this year's impact factors'"))
    return lines


def cmd_check(repo: Path) -> int:
    out: list[str] = [say("## 점검 결과", "## Check results"), ""]
    try:
        cfg, ints = load_settings(repo)
    except (ConfigError, InterestsError) as e:
        error(say(f"설정 오류: {e}", f"Problem in the settings: {e}"))
        summary(out + [say(f"- ✘ 설정 오류: {e}", f"- ✘ Problem in the settings: {e}")])
        return 1
    lines = describe_settings(cfg, ints)
    sec = mailer.secrets_from_env()
    probs = mailer.problems(sec)
    there = [f"{n} " + (say("없음", "missing") if n in sec.missing() else say("있음", "found"))
             for n in ("SMTP_USER", "SMTP_PASSWORD", "DIGEST_TO")]
    lines.append(say("✔ 메일 비밀값: ", "✔ Mail secrets: ") + " · ".join(there)
                 + (say(f" (받는 사람 {len(sec.to)}명)", f" ({many(len(sec.to), 'recipient')})") if sec.to else ""))
    for p in probs:
        lines.append(f"✘ {p}")
    if in_actions() and (open_to_all := privacy.look()) is not None:
        lines.append(say(f"⚠ 저장소: {privacy.warning()}", f"⚠ Repository: {privacy.warning()}") if open_to_all else
                     say("✔ 저장소: 비공개 (로그인하지 않은 사람에게는 열리지 않음)",
                         "✔ Repository: private (it does not open for anyone who is not signed in)"))
    now = run.now_local(cfg)
    reads_inbox = cfg.inbox_enabled and bool(inbox.allowed_senders(sec, os.environ.get("INBOX_ALLOW", "")))
    if sec.ready and not probs and not reads_inbox:      # 받은편지함을 열지 않으면 앱 비밀번호가 맞는지 여기서 본다
        try:
            mailer.check_login(sec, cfg)
            lines.append(say("✔ 메일 로그인: 됨", "✔ Mail login: works"))
        except mailer.MailError as e:
            lines.append(f"✘ {e}")
    if not cfg.inbox_enabled:
        lines.append(say("· 메일 창구: 꺼 둠 (config.toml 의 [inbox] enabled)",
                         "· Mail requests: turned off ([inbox] enabled in config.toml)"))
    elif not sec.ready or probs:
        lines.append(say("· 메일 창구: 메일 비밀값을 넣은 뒤 확인합니다", "· Mail requests: checked once the mail secrets are in"))
    elif not reads_inbox:
        lines.append(say("· 메일 창구: 보내는 주소와 받는 주소가 같아 쓰지 않음 (받은편지함을 열지 않음)",
                         "· Mail requests: not used, because the sending and receiving addresses are the same (the inbox is "
                         "not opened)"))
    else:
        try:
            lines.append(say("✔ 메일 창구: ", "✔ Mail requests: ") + inbox.probe(cfg, sec, now.date()))
        except inbox.InboxError as e:
            lines.append(say(f"✘ 메일 창구: {e}", f"✘ Mail requests: {e}"))
    end = now.astimezone(dt.timezone.utc).date()
    start = end - dt.timedelta(days=cfg.first_run_days)
    found: list = []
    searched = False
    try:
        found, hits = europepmc.find(ints.profiles, start, end, cfg.include_preprints, min_year=now.year - 1)
        found = europepmc.unique_by_title(found)      # 매일 메일처럼 같은 제목의 다른 서버 프리프린트는 한 번만
        searched = True
        lines.append(say(f"✔ 시험 검색 (Europe PMC, {start} ~ {end} 에 들어온 논문): 검색식에 맞는 {hits}편",
                         f"✔ Trial search (Europe PMC, papers added {start} to {end}): {many(hits, 'paper')} matching the "
                         "queries"))
    except europepmc.SourceError as e:
        if e.transient:   # 서버 사정: 설정 문제가 아니므로 점검은 실패로 치지 않는다
            lines.append(say(f"⚠ 시험 검색: Europe PMC(논문 검색 서버)가 잠시 응답하지 않습니다 ({e}). 설정 문제는 아닙니다. "
                             "몇 분 뒤 점검을 다시 실행해 보세요. 자동 실행은 다음 실행에서 알아서 다시 찾습니다.",
                             f"⚠ Trial search: Europe PMC (the paper search server) does not answer right now ({e}). Your "
                             "settings are not the problem. Please run Check again in a few minutes. Automatic runs try "
                             "again by themselves."))
        else:
            lines.append(say(f"✘ 시험 검색 실패: {e}", f"✘ Trial search failed: {e}"))
    kept_all = []
    shown: dict[str, Paper] = {}
    journals = impact.Journals(repo, {}, now.date())
    for profile in ints.profiles if searched else []:
        m = Matcher(profile)
        kept, excluded = [], []
        for p in found:
            tm = m.evaluate(p)
            if tm:
                p.themes[profile.name] = tm
                kept.append(p)
            elif m.excluded_by(p):
                excluded.append((p, m.excluded_by(p)))
        kept.sort(key=lambda p: -p.match(profile.name).score)
        kept_all.extend(kept)
        head = say(f"테마 '{profile.name}'", f"Theme '{profile.name}'") if profile.name else say("관심 논문", "Matches")
        dropped = say(f" (제외어로 뺀 논문 {len(excluded)}편)", f" ({len(excluded)} left out by your exclusions)")
        lines.append(f"  {head}: " + say(f"{len(kept)}편", many(len(kept), "paper")) + (dropped if excluded else ""))
        details.complete(kept[:CHECK_SHOW], journals, 60)
        shown.update((p.key, p) for p in kept[:CHECK_SHOW])
        for i, p in enumerate(kept[:CHECK_SHOW], 1):
            t = p.match(profile.name)
            lines.append(f"   {i:>2}. [{score_text(t.score)}] {p.title[:110]} {paper_note(p)} — "
                         f"{', '.join(t.labels[:4])} · {say('유사도', 'similarity')} {t.similarity}")
        if len(kept) > CHECK_SHOW:
            lines.append(say(f"   … 외 {len(kept) - CHECK_SHOW}편", f"   … and {len(kept) - CHECK_SHOW} more"))
        sims = [p.match(profile.name).similarity for p in kept]
        if sims:
            lines.append(say(f"   유사도 분포: 최소 {min(sims)} · 중간 {statistics.median(sims):.3f} · 최대 {max(sims)}",
                             f"   Similarity: lowest {min(sims)} · median {statistics.median(sims):.3f} · highest {max(sims)}"))
        for p, term in excluded[:5]:
            lines.append(say(f"   (뺌: '{term}') {p.title[:100]}", f"   (left out: '{term}') {p.title[:100]}"))
    if shown:
        lines += describe_details(list(shown.values()), journals, now.date())
    try:
        store = Store(open_data(repo, create=False), now.date())
        st, helped = store.state, review.last_label(store, now.date())
        sent = ", ".join(f"{k or say('기본', 'main')} {v}" for k, v in st["daily"].items()) or say("아직", "not yet")
        lines.append(say(f"✔ 실행 기록(data 갈래): 시작 {st.get('started')} · 마지막 모으기 {max(st['batches'], default='없음')} "
                         f"· 매일 메일 {sent}",
                         f"✔ Records (data branch): started {st.get('started')} · last collected "
                         f"{max(st['batches'], default='never')} · daily mail {sent}"))
        lines.append(say(f"✔ AI 요약: {helped}", f"✔ AI summaries: {helped}") if helped else
                     say("· AI 요약: 아직 받은 것이 없습니다 (선택, README.md 8단계)",
                         "· AI summaries: none received yet (optional, step 8 of README.md)"))
    except StoreError as e:
        lines.append(say(f"· 실행 기록: {e}", f"· Records: {e}"))
    nxt = [p for p in periods.recent(now.date(), cfg, back=0, ahead=35)]
    if nxt:
        lines.append(say("· 다음 정기 메일: ", "· Next periodic mails: ")
                     + ", ".join(say(f"{show_date(p.send_date)} {p.name}", f"{p.name} on {show_date(p.send_date)}") for p in nxt[:4]))
    for line in lines:
        log.info(line)
        if line.startswith("⚠") and in_actions():
            print("::warning::" + line[1:].strip())
    if in_actions() and kept_all:
        print(say("::group::개발용 자료 (찾은 논문 JSON)", "::group::For developers (matching papers as JSON)"))
        print(run.dump(kept_all))
        print("::endgroup::")
    summary(out + [f"- {x.strip()}" for x in lines])
    return 1 if any(x.startswith("✘") for x in lines) else 0


# --------------------------------------------------------------------------- 워크플로


def cmd_workflow(repo: Path, action_name: str) -> int:
    action = ACTIONS.get(action_name.lower().replace(" ", ""), "")
    if not action:
        error(say(f"모르는 할 일: {action_name!r} (자동, 점검, 시험 메일, 지금 보내기)",
                  f"Unknown action: {action_name!r} (Automatic, Check, Test mail, Send now)"))
        return 2
    if action == "check":
        return cmd_check(repo)
    sec = mailer.secrets_from_env()
    if action == "auto" and not (sec.user or sec.password or sec.to):   # 설정하는 중: 관심사.md 가 아직 비어 있어도 실패로 알리지 않는다
        msg = say("메일 비밀값(SMTP_USER, SMTP_PASSWORD, DIGEST_TO)을 아직 넣지 않아 쉽니다. "
                  "저장소 Settings → Secrets and variables → Actions 에 넣으면 다음 자동 실행부터 시작합니다.",
                  "Resting, because the mail secrets (SMTP_USER, SMTP_PASSWORD, DIGEST_TO) are not there yet. Add them in the "
                  "repository under Settings → Secrets and variables → Actions, and work starts with the next automatic run.")
        if in_actions():
            print("::notice::" + msg)
        log.info(msg)
        summary([say("## 쉬는 중", "## Resting"), "", f"- {msg}"])
        return 0
    try:
        cfg, ints = load_settings(repo)
    except (ConfigError, InterestsError) as e:
        error(say(f"설정 오류: {e}\n'점검'을 돌리면 자세히 볼 수 있습니다.",
                  f"Problem in the settings: {e}\nRun 'Check' to see the details."))
        summary([say("## 실행 실패", "## Run failed"), "", say(f"- ✘ 설정 오류: {e}", f"- ✘ Problem in the settings: {e}")])
        return 1
    if in_actions() and privacy.look():                  # 공개된 저장소면 메일 맨 아래에 적는 말도 바뀐다
        warning(privacy.warning())
    now = run.now_local(cfg)
    sched = run.schedule_note(os.environ.get("SCHEDULE", ""), now, config_mod.cron_zone(repo))   # GitHub 예약 실행이 늦게 시작했는지 기록에 남김
    if sched:
        log.info(sched)
    if action == "test":
        probs = mailer.problems(sec)
        if probs:
            for p in probs:
                error(p)
            return 1
        try:
            sent = run.test_mail(repo, cfg, ints, sec, now)
        except europepmc.SourceError as e:
            msg = (say(f"Europe PMC(논문 검색 서버)가 잠시 응답하지 않아 시험 메일을 만들지 못했습니다 ({e}). 몇 분 뒤 다시 실행해 보세요.",
                       "Europe PMC (the paper search server) does not answer right now, so the test mail could not be made "
                       f"({e}). Please run it again in a few minutes.") if e.transient
                   else say(f"시험 메일 실패: {e}", f"Test mail failed: {e}"))
            error(msg)
            summary([say("## 시험 메일", "## Test mail"), "", f"- ✘ {msg}"])
            return 1
        except mailer.MailError as e:
            error(str(e))
            summary([say("## 시험 메일", "## Test mail"), "", f"- ✘ {e}"])
            return 1
        for s in sent:
            log.info(say("✔ 보냄: %s", "✔ Sent: %s"), s)
        summary([say("## 시험 메일", "## Test mail"), ""] + [f"- ✔ {s}" for s in sent])
        return 0

    try:
        ctx = run.run_once(repo, cfg, ints, sec, now, force=(action == "now"))
    except (StoreError, europepmc.SourceError) as e:
        error(str(e))
        summary([say("## 실행 실패", "## Run failed"), "", f"- ✘ {e}"])
        return 1
    report = ctx.report or [say("할 일이 없었습니다.", "There was nothing to do.")]
    summary([say("## 이번 실행", "## This run"), ""] + [f"- {x}" for x in report] + [f"- ⚠ {x}" for x in ctx.warnings]
            + [f"- ✘ {x}" for x in ctx.errors])
    for w in ctx.warnings:
        warning(w)
    for e in ctx.errors:
        error(e)
    return 1 if ctx.errors else 0


# --------------------------------------------------------------------------- review (저장소에서 일하는 AI 의 예약 작업)


def _review_setup(repo: Path) -> tuple[Config, Interests, Store, dt.datetime]:
    cfg, ints = load_settings(repo)
    now = run.now_local(cfg)
    store = Store(open_data(repo, create=False), now.date())
    return cfg, ints, store, now


def _where(repo: Path) -> str:
    """요약을 올릴 곳: 지금 갈래, main 이면 새 갈래."""
    branch = git("branch", "--show-current", cwd=repo, check=False).stdout.strip()
    if branch in (MAIN_BRANCH, ""):
        return say("새 갈래(`git switch -c ai/<이름>`)에", "to a new branch (`git switch -c ai/<name>`)")
    return say(f"지금 작업 갈래({branch})에", f"to your current working branch ({branch})")


def cmd_review(repo: Path, sub: str, period_id: str | None) -> int:
    try:
        cfg, ints, store, now = _review_setup(repo)
    except (ConfigError, InterestsError, StoreError) as e:
        print(f"✘ {e}")
        return 1
    if sub == "collect":
        if not cfg.daily_reviewed:
            print(say("매일 메일의 AI 요약을 꺼 두어 기다리지 않습니다. 이제 `python3 -m paperdigest review pending` 을 실행하세요.",
                      "AI summaries for the daily mail are turned off, so there is nothing to wait for. Now run `python3 -m "
                      "paperdigest review pending`."))
            return 0
        try:
            print(wake.collect(repo, cfg, now))
        except StoreError as e:
            print(f"✘ {e}")
            return 1
        return 0
    if sub == "pending":
        waiting = cfg.daily_reviewed and wake.collecting(store, cfg, now)
        if waiting:
            print(say("오늘 논문을 아직 다 모으지 않았습니다. 먼저 `python3 -m paperdigest review collect` 를 실행하세요 "
                      "(GitHub Actions 가 모을 때까지 기다립니다. 이미 해 봤는데 그만 기다린다고 나왔으면 건너뛰세요).",
                      "Today's papers have not all been collected yet. First run `python3 -m paperdigest review collect` (it "
                      "waits until GitHub Actions has collected them; skip it if you already tried and it said to stop "
                      "waiting)."))
        items = review.pending(repo, store, cfg, ints, now.date(), collecting=waiting)
        if not items:
            if not waiting:
                print(say("기다리는 메일이 없습니다. 할 일이 없습니다.", "No mail is waiting. There is nothing to do."))
            return 0
        print(say("요약을 기다리는 메일 (위에서부터 하나씩, 하나를 끝낼 때마다 올리세요):",
                  "Mails waiting for summaries (work from the top, one at a time, and push each one as soon as it is done):"))
        for period, sections in items:
            n = sum(len(s.candidates) for s in sections)
            ft = sum(1 for s in sections for p in s.candidates if store.fulltext(p.key))
            themes = ", ".join(s.theme for s in sections if s.theme)
            due = show_date(period.send_date)
            print(say(f"- {period.id}  ({period.name} · {period.range_label} · 받는 날 {due} · 후보 {n}편 · 전문 {ft}편"
                      f"{' · 테마 ' + themes if themes else ''})",
                      f"- {period.id}  ({period.name} · {period.range_label} · due {due} · {many(n, 'candidate')} · "
                      f"{many(ft, 'full text')}{' · theme ' + themes if themes else ''})")
                  + (say(f"  ← 오늘 {cfg.send_time:%H:%M} 메일. 그 전에 올려야 실립니다",
                         f"  ← for today's {cfg.send_time:%H:%M} mail. Push it before then to have it in the mail")
                     if period.kind == "daily" else ""))
        print(say("\n각각 `python3 -m paperdigest review start <이름>` 으로 시작하세요.",
                  "\nStart each one with `python3 -m paperdigest review start <name>`."))
        return 0
    if not period_id:
        print(say("메일 이름을 함께 적어 주세요 (예: daily-2026-12-16, weekly-2026-12-21).",
                  "Please add the name of the mail (for example: daily-2026-12-16, weekly-2026-12-21)."))
        return 2
    try:
        period = periods.parse_id(period_id)
    except ValueError as e:
        print(f"✘ {e}")
        return 2
    sections = review.build_sections(store, cfg, ints, period, fresh=review.drafts(repo))
    if not sections:
        print(say(f"{period.id}: 이 기간에 모은 관심 논문이 없거나 더 짧은 기간의 메일과 똑같아 요약할 것이 없습니다.",
                  f"{period.id}: no matches were collected in this period, or they are the same as in a shorter mail, so there is "
                  "nothing to summarize."))
        return 0
    path = review.review_file(repo, period.id)
    if sub == "start":
        existing = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
        data = review.skeleton(period, sections, existing)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(say(f"# {period.name} 메일 {period.id} · {period.range_label} · 받는 날 {show_date(period.send_date)}",
                  f"# {period.name} mail {period.id} · {period.range_label} · due {show_date(period.send_date)}"))
        print(say(f"틀을 만들었습니다: {path.relative_to(repo)}", f"Made the template: {path.relative_to(repo)}"))
        print(say("1) 모든 후보의 scores 에 score(0~10 정수)와 reason(한국어 한 줄)을 채우세요. 한 편을 읽을 때마다 저장하세요.",
                  "1) Fill in score (a whole number from 0 to 10) and reason (one line in English) for every candidate in "
                  "scores. Save after each paper.")
              + ("" if data["by"] else say(" by 에는 요약하는 AI 의 이름(Gemini, ChatGPT, Claude)을 적으세요.",
                                           " In by, put the name of the AI that writes them (Gemini, ChatGPT, Claude).")))
        topics = period.kind != "daily"
        print(say(f"2) python3 -m paperdigest review check {period.id} 로 요약할 논문을 정하고, 더해진 요약 칸"
                  f"{'과 topics 를' if topics else '을'} 채우세요.",
                  f"2) Run python3 -m paperdigest review check {period.id} to settle which papers get a summary, then fill in the "
                  f"summaries it adds{' and topics' if topics else ''}."))
        print(say(f"3) check 가 '통과'할 때까지 고친 뒤 그 파일만 커밋해 {_where(repo)} push 하세요.\n",
                  "3) Fix what check reports until it says 'Passed', then commit only that file and push it "
                  f"{_where(repo)}.\n"))
        for s in sections:
            print(review.describe(s, store, cfg))
            print()
        return 0
    if sub == "check":
        if not path.exists():
            print(say(f"✘ {path.relative_to(repo)} 이(가) 없습니다. 먼저 review start {period.id} 를 하세요.",
                      f"✘ {path.relative_to(repo)} is not there. Run review start {period.id} first."))
            return 1
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            print(say(f"✘ JSON 형식 오류: {e}", f"✘ Not valid JSON: {e}"))
            return 1
        problems, notes = review.validate(data, sections, cfg, fill=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        for n in notes:
            print(f"· {n}")
        picks = {s.get("theme", ""): s.get("picks") for s in data.get("sections", []) if isinstance(s, dict)}
        what = say("요약할 논문", "Papers to summarize") if period.kind == "daily" else say("꼭 볼 논문", "Must-read papers")
        for theme, keys in picks.items():
            if keys is not None:
                print(what + (say(f" (테마 {theme})", f" (theme {theme})") if theme else "")
                      + f": {', '.join(keys) or say('없음', 'none')}")
        if problems:
            print(say(f"\n고칠 점 {len(problems)}개:", f"\n{many(len(problems), 'problem')} to fix:"))
            for p in problems:
                print(f"- {p}")
            return 1
        print(say(f"\n✔ 통과. 이제 {path.relative_to(repo)} 만 커밋해 {_where(repo)} push 하세요.",
                  f"\n✔ Passed. Now commit only {path.relative_to(repo)} and push it {_where(repo)}."))
        return 0
    print(say(f"모르는 명령: review {sub}", f"Unknown command: review {sub}"))
    return 2


def cmd_interests(repo: Path) -> int:
    """관심사.md·config.toml 이 읽히는지만 본다 (검색은 안 함)."""
    try:
        cfg, ints = load_settings(repo)
    except (ConfigError, InterestsError) as e:
        print(say(f"✘ 설정 오류: {e}", f"✘ Problem in the settings: {e}"))
        return 1
    for line in describe_settings(cfg, ints):
        print(line)
    return 0


def main(argv: list[str] | None = None) -> int:
    setup_logging()
    repo = Path.cwd()
    config_mod.set_language(repo / "config.toml")
    ap = argparse.ArgumentParser(prog="python3 -m paperdigest", description=say("관심 논문 메일", "New papers in your field, by mail"))
    sp = ap.add_subparsers(dest="cmd", required=True)
    w = sp.add_parser("workflow", help=say("GitHub Actions 실행 (자동/점검/시험 메일/지금 보내기)",
                                           "What GitHub Actions runs (Automatic, Check, Test mail, Send now)"))
    w.add_argument("action", nargs="?", default="auto")
    r = sp.add_parser("review", help=say("일일·정기 메일 요약 (저장소에서 일하는 AI 의 예약 작업용)",
                                         "Summaries for the daily and periodic mails (for scheduled tasks of an AI that "
                                         "works in the repository)"))
    r.add_argument("sub", choices=["pending", "collect", "start", "check"])
    r.add_argument("period", nargs="?")
    sp.add_parser("interests", help=say("관심사.md·config.toml 이 읽히는지 확인 (검색 안 함)",
                                        "Check that interests.md and config.toml can be read (no search)"))
    args = ap.parse_args(argv)
    if args.cmd == "workflow":
        return cmd_workflow(repo, args.action)
    if args.cmd == "interests":
        return cmd_interests(repo)
    return cmd_review(repo, args.sub, args.period)


if __name__ == "__main__":
    sys.exit(main())
