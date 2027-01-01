"""영어로 하루·한 주를 흉내 낸다 (config.toml 의 language = "en"): 메일·답장·로그·기록·AI 부탁 글에 한국어가 섞이지 않는지."""

import datetime as dt
import io
import json
import logging
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from paperdigest import __main__ as cli
from paperdigest import ask, config, europepmc, impact, inbox, interests, lang, review, run
from paperdigest.edit import InterestsDoc
from paperdigest.store import Store, open_data
from paperdigest.version import CONTACT, VERSION

from helpers import (ENGLISH_INTERESTS, FIXTURES, HANGUL, INTERESTS, FakeFinder, FakeSearcher, TempRepo, make_mail, sample_interests,
                     sample_papers, sample_records)
from test_run import SECRETS, RunBase, at, paper_like, summary


GITHUB = {"GITHUB_REPOSITORY": "OWNER/PaperDigest", "GITHUB_SERVER_URL": "https://github.com"}


class English(unittest.TestCase):
    """시험 하나가 끝나면 한국어로 되돌린다."""

    def setUp(self):
        lang.use("en")
        self.addCleanup(lang.use, "ko")
        super().setUp()

    def assertEnglish(self, *texts: str):
        for text in texts:
            text = text.replace(ask.shared_rules(), "")        # 평가 기준은 저장소의 절차(SKILL.md)를 그대로 옮긴 것이라 그 저장소의 말
            found = [line for line in text.splitlines() if HANGUL.search(line)]
            self.assertEqual(found, [], "\n".join(found[:5]))
            self.assertNotRegex(text, r"\b1 (?:papers|results|terms|keywords|authors|queries|summaries|days|matches)\b")


class MessageOnly(logging.Formatter):
    """오류를 따라간 자리(traceback)에는 두 말이 나란한 코드 줄이 그대로 찍히므로, 우리가 쓴 글만 본다."""

    def formatException(self, exc_info):
        return ""


class EnglishRun(English, RunBase):
    def setUp(self):
        super().setUp()
        self.logs = io.StringIO()                               # 실행 기록(로그)에 나온 글
        handler = logging.StreamHandler(self.logs)
        handler.setFormatter(MessageOnly())
        logger = logging.getLogger("paperdigest")
        level, propagate = logger.level, logger.propagate
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
        self.addCleanup(lambda: (logger.removeHandler(handler), logger.setLevel(level), setattr(logger, "propagate", propagate)))

    def tearDown(self):
        """어떤 일을 흉내 냈든, 밖으로 나간 글은 모두 영어여야 한다."""
        try:
            for m in self.sender.sent:
                self.assertEnglish(m.subject, m.html, m.text, *(x for name, data, _ in m.attachments for x in (name, data.decode())))
            self.assertEnglish(self.logs.getvalue())
            for branch in self.t.remote_branches():
                log = subprocess.run(["git", "log", "--format=%an %s %b", branch], cwd=self.t.origin, capture_output=True, text=True)
                self.assertEnglish(log.stdout)
                self.assertEnglish(*(self.t.remote_text(branch, f) for f in self.t.remote_files(branch) if f != ".gitignore"))
        finally:
            super().tearDown()

    def run_at(self, *args, **kw):
        ctx = super().run_at(*args, **kw)
        self.assertEnglish(*ctx.report, *ctx.warnings, *ctx.errors)
        return ctx

    def answer(self, period: str, **extra) -> dict:
        papers = [{"id": "MED:41500001", "score": 9, "reason": "Right on claim 1", **summary()},
                  {"id": "PPR:PPR1100001", "score": 2, "reason": "Antiviral only"}]
        return {"by": "ChatGPT", "period": period, "papers": papers, **extra}


class WeekTest(EnglishRun):
    def test_week_with_summaries(self):
        """ChatGPT 가 일일 요약을 저장하고, Claude 가 주간 요약을 작업 갈래에 올린다."""
        self.run_at(at(14, 4, 23))
        request = self.t.remote_text("data", "ai/request.md")
        self.assertTrue(request.startswith("# Rate and summarize papers · 2026-12-14\n"), request[:200])
        for part in ("## What to do", "## Answer format", "## My research", "## Mail daily-2026-12-14 (", "Papers to pick: ", "Author to follow: ",
                     "relevance to my research"):
            self.assertIn(part, request)

        self.t.push_review("main", "2026-12-14", self.answer("daily-2026-12-14"))
        ctx = self.run_at(at(14, 5, 40))
        self.assertIn("Summaries arrived from ChatGPT: daily-2026-12-14", ctx.report)
        self.run_at(at(14, 6, 43))
        mail = self.sender.sent[0]
        self.assertEqual(mail.subject, "Daily new papers: 2 · Dec 14")
        for part in ("ChatGPT 9/10", "Must-read papers", "Main results", "Relevance to your research", "<b>Assessment</b> · Right on claim 1",
                     "full text (summary by ChatGPT)", "Author you follow · Craig C. Mello", 'lang="en"', "interests.md"):
            self.assertIn(part, mail.html)

        self.finder.batches = []
        period = self.write_review(at(20, 21, 37), {"MED:41500001": 9, "PPR:PPR1100001": 6})
        self.assertEqual(period.id, "weekly-2026-12-21")
        ctx = self.run_at(at(21, 6, 43))
        self.assertIn("Summaries arrived from Claude: weekly-2026-12-21", ctx.report)
        weekly = self.sender.sent[-1]
        self.assertEqual(weekly.subject, "Weekly top papers: 2 · Dec 14–20")
        for part in ("2 must-read papers", "Key topics", "targeting", "Claude 9/10"):
            self.assertIn(part, weekly.html)

    def test_most_papers_in_a_mail(self):
        """최대 논문 수를 정한 사람의 메일: 빠진 편수와 설정을 바꾸는 곳."""
        self.cfg.daily_max_papers = self.cfg.weekly.max_papers = 1
        with mock.patch.dict(os.environ, GITHUB):
            self.run_at(at(14, 6, 55))
            self.finder.batches = []
            self.run_at(at(21, 6, 55))
        daily, weekly = self.sender.sent
        self.assertEqual((daily.subject, weekly.subject),
                         ("Daily new papers: 1 · Dec 14", "Weekly top papers (candidates): 1 · Dec 14–20"))
        self.assertIn(">1 of 2 new papers</b> matching your interests", daily.html)
        left = "One mail holds at most 1 paper, so 1 paper with a lower score was left out (including 1 by authors you follow)."
        for mail in (daily, weekly):
            self.assertIn(left, mail.html)
            self.assertIn(left, mail.text)
            self.assertIn("<b>Number of papers</b> · highest score first, at most 1<", mail.html)
            self.assertIn(">Change settings</a>", mail.html)
            self.assertIn("https://uihyn.github.io/PaperDigest-template-en/#settings/OWNER/PaperDigest\nPaperDigest sent this mail automatically", mail.text)
            self.assertTrue(mail.text.endswith("See why: https://uihyn.github.io/PaperDigest-template-en/#privacy\n"
                                           f"PaperDigest · Version {VERSION} · Contact: {CONTACT}"), mail.text[-200:])
        self.assertIn("Papers to pick: up to 1 paper with 7 points or more", weekly.attachments[0][1].decode())

    def test_week_without_ai(self):
        """AI 를 쓰지 않는 사람: 초록에서 뽑은 메일, 아침의 후보 메일, 나중에 붙여 넣은 답."""
        with mock.patch.dict(os.environ, GITHUB):
            self.run_at(at(14, 6, 55))
            daily = self.sender.sent[0]
            (name, data, _), = daily.attachments
            self.assertEqual((name, data.decode().splitlines()[0]),
                             ("papers-for-ai-daily-2026-12-14.txt", "# Rate and summarize papers · Daily new papers · Mon, Dec 14"))
            for part in ("Get AI summaries", "Do what the attached file says", "Give it to me for the mail", "Matches your interests",
                         "Interest score 17/20", "sentences from the abstract"):
                self.assertIn(part, daily.html)
            for part in ("Relevance to your research", "'Give it to me for the mail'"):
                self.assertIn(part, data.decode())
            self.t.push_review("main", "daily-2026-12-14", self.answer("daily-2026-12-14"))
            self.run_at(at(14, 9, 2))
            self.assertEqual(self.sender.sent[1].subject, "Daily new papers with summaries: 2 · Dec 14")

            self.finder.batches = [[paper_like(r, f"4160000{i}", f"Another PRG-1 story in C. elegans, part {i}")
                                    for i, r in enumerate([sample_records()[0]] * 2)]]
            self.run_at(at(15, 6, 55))
            self.finder.batches = []
            self.run_at(at(21, 18, 47))
        self.assertIn("Weekly top papers", self.sender.sent[-1].subject)

    def test_candidates(self):
        self.run_at(at(14, 6, 55))
        self.finder.batches = []
        self.run_at(at(21, 6, 55))
        self.assertEqual(self.sender.sent[-1].subject, "Weekly top papers (candidates): 2 · Dec 14–20")
        self.assertIn("These candidates were picked by interest score", self.sender.sent[-1].html)
        topic = {"name": "piRNA targeting", "summary": "One sentence.", "papers": ["41500001"]}
        self.t.push_review("main", "weekly-2026-12-21", self.answer("weekly-2026-12-21", topics=[topic]))
        self.run_at(at(21, 20, 0))
        self.assertEqual(self.sender.sent[-1].subject, "Weekly top papers: 1 · Dec 14–20")

    def test_month_and_quarter(self):
        """1월 1일: 월간·분기 메일의 이름과 기간. 반기와 연간은 분기와 논문이 똑같아 보내지 않는다."""
        for month, recs in ((11, sample_records()[:1]), (12, [paper_like(sample_records()[0], "41600012", "Another PRG-1 story")])):
            self.finder.batches = [recs]
            self.run_at(at(28, 6, 55, month=month))
        self.finder.batches = []
        ctx = self.run_at(dt.datetime(2027, 1, 1, 6, 55, tzinfo=at(1, 0, 0).tzinfo))
        self.assertEqual(self.subjects()[2:], ["Monthly top papers (candidates): 1 · December 2026", "Quarterly top papers (candidates): 2 · Q4 2026"])
        self.assertIn("Yearly mail yearly-2027-01-01: the same papers as in the quarterly mail, so nothing was sent", ctx.report)

    def test_long_mails_with_summaries(self):
        """반기·연간 메일: 꼭 볼 논문만 싣는다는 말과 AI 에게 주는 규칙."""
        for month in (2, 9):
            self.finder.batches = [[paper_like(sample_records()[0], f"4160000{month}", f"PRG-1 story of month {month}")]]
            self.run_at(at(2, 6, 55, month=month))
        self.finder.batches = []
        self.run_at(at(31, 4, 23))
        request = self.t.remote_text("data", "ai/request.md")
        for part in ("Papers to pick: only papers with 7 points or more, in order of score (up to 10).", "In `halfyearly-2027-01-01`, `yearly-2027-01-01`, put only papers"):
            self.assertIn(part, request)
        self.assertEqual(self.pending(31), ["halfyearly-2027-01-01", "yearly-2027-01-01"])
        for _ in range(2):
            self.write_review(at(31, 5, 17), {"MED:41600002": 9, "MED:41600009": 5})
        self.sender.sent.clear()
        self.run_at(dt.datetime(2027, 1, 1, 6, 55, tzinfo=at(1, 0, 0).tzinfo))
        self.assertEqual(self.subjects(), ["Half-yearly top papers: none · H2 2026", "Yearly top papers: 1 · 2026"])
        half, year = (m.html for m in self.sender.sent)
        self.assertIn("No paper reached 7/10 this time, so there is nothing to list.", half)
        self.assertIn("Of the 2 papers from 2026 that match your interests, only those Claude rated 7/10 or higher are here.", year)

    def test_empty_day(self):
        self.finder.batches = [[]]
        self.cfg.daily_send_when_empty = True
        self.run_at(at(14, 6, 55))
        self.assertEqual(self.subjects(), ["Daily new papers: none · Dec 14"])


class TroubleTest(EnglishRun):
    def test_search_server_down(self):
        self.finder = mock.Mock(side_effect=europepmc.SourceError("www.ebi.ac.uk returned HTTP 503", transient=True))
        ctx = self.run_at(at(14, 6, 43))
        self.assertIn("did not answer, so the next automatic run tries again", " ".join(ctx.warnings))
        self.finder = FakeFinder([sample_records()])
        self.run_at(at(14, 10, 47))
        self.assertEqual(self.subjects(), ["Daily new papers: 2 · Dec 14"])
        self.assertIn("late", self.sender.sent[0].html)              # 늦은 까닭 한 줄

    def test_unreadable_answers(self):
        self.run_at(at(14, 4, 23))
        self.t.push_review("main", "2026-12-14", "Sorry, I cannot create files.")
        ctx = self.run_at(at(14, 6, 55))
        self.assertIn("Could not turn the answer in review/2026-12-14.json into a mail", ctx.errors[0])
        self.assertIn("'Give it to me for the mail again'", ctx.errors[0])
        self.t.push_review("main", "2026-12-14", {"by": "ChatGPT", "period": "daily-2026-12-14", "papers": [{"id": "MED:49999999", "score": 8}]})
        self.assertEqual(len(self.run_at(at(14, 9, 0)).errors), 1)
        self.t.push_review("claude/x", "daily-2026-12-14", {"period": "daily-2026-12-14", "sections": []})
        self.run_at(at(14, 9, 30))

    def test_no_secrets(self):
        ctx = self.run_at(at(14, 6, 55), secrets=run.Secrets("", "", []))
        self.assertIn("No mail was sent, because mail secrets are missing", ctx.errors[0])


class MailRequestTest(EnglishRun):
    def ask(self, subject: str, body: str, searcher=None):
        self.mailbox.add(make_mail(subject=subject, body=body, message_id=f"<{len(self.mailbox.mails)}@x>"))
        now = at(14, 8, len(self.mailbox.mails))
        with mock.patch.dict(os.environ, {"INBOX_ALLOW": "", **GITHUB}):
            ctx = run.run_once(self.t.repo, self.cfg, self.ints, SECRETS, now, finder=FakeFinder([[]]), sender=self.sender,
                               sleep=lambda s: None, mailbox=self.mailbox, searcher=searcher or FakeSearcher(), **self.details.fakes)
        self.assertEnglish(*ctx.report, *ctx.warnings, *ctx.errors)
        return self.sender.sent[-1]

    def test_requests(self):
        mail = self.ask("Please add these", "keyword: CSR-2, PRG-1\nauthor: Alla Grishok\nexclude: plant (unless: germline)\n")
        self.assertEqual(mail.subject, "Re: Please add these")
        for part in ("Your interests are updated", "CSR-2", "Already there, left as is", "Open interests.md"):
            self.assertIn(part, mail.html)
        text = self.t.remote_text("main", "interests.md")
        self.assertIn("- CSR-2\n", text)
        self.assertIn("- plant (unless: germline)\n", text)
        log = subprocess.run(["git", "log", "-1", "--format=%an|%s", "main"], cwd=self.t.origin, capture_output=True, text=True).stdout
        self.assertEqual(log, "PaperDigest|Mail request: interests changed (Keywords +1 · Authors to follow +1 · Exclude +1)\n")

        self.assertIn("CSR-2", self.ask("Undo", "remove: CSR-2\n").html)
        self.assertNotIn("CSR-2", self.t.remote_text("main", "interests.md"))
        self.assertIn("Your interests now", self.ask("", "interests").html)
        self.assertIn("How to write a mail request", self.ask("Hello", "The mails arrive well").html)
        found = self.ask("Search", "find: PRG-1\nperiod: 2 weeks")
        self.assertIn("PRG-1</span> tolerates seed mismatches", found.html)
        self.assertIn("last 14 days", found.html)
        self.ask("Search", "find: piRNAs survey germline transcripts", FakeSearcher(records=[]))
        down = mock.Mock(side_effect=europepmc.SourceError("www.ebi.ac.uk returned HTTP 503", transient=True))
        self.assertIn("The Europe PMC search failed", self.ask("Search", "find: PRG-1", down).html)
        self.ask("Nothing there", "remove: no-such-word\ntheme: no-such-theme\nkeyword: x")


class SameContentTest(English):
    """영어판 시험용 관심사는 한국어판과 같은 내용이고, 두 파일 모두 어느 말 설정에서도 똑같이 읽힌다."""

    def test_same_interests(self):
        def terms(path):
            p = interests.load(path).profiles[0]
            return ([(k.terms, k.context) for k in p.keywords], [(a.name, a.context) for a in p.authors],
                    [(x.terms, x.unless) for x in p.exclude], len(p.topics), len(p.claims))
        self.assertEqual(terms(ENGLISH_INTERESTS), terms(INTERESTS))
        lang.use("ko")
        self.assertEqual(terms(ENGLISH_INTERESTS), terms(INTERESTS))

    def test_new_section_gets_an_english_heading(self):
        doc = InterestsDoc("## Keywords\n- piRNA\n")
        doc.add("authors", ["Craig C. Mello"], None)
        self.assertIn("## Authors to follow\n- Craig C. Mello", doc.text)


class BlankFormTest(English):
    """영어 공유용 저장소의 빈 양식: 한국어 양식처럼, 아는 것만 적어도 읽히고 남은 빈칸과 보기는 읽지 않는다."""

    def test_interests(self):
        text = (FIXTURES / "interests-blank.md").read_text(encoding="utf-8")
        self.assertEnglish(text)
        self.assertEqual([line[3:] for line in text.splitlines() if line.startswith("## ")],
                         ["Research summary", "Research topics", "Research claims", "Keywords", "Authors to follow", "Exclude"])
        with self.assertRaises(interests.InterestsError) as cm:
            interests.parse(text)
        self.assertEqual(len(cm.exception.problems), 1)
        self.assertIn("at least one keyword or author to follow", cm.exception.problems[0])
        for title, item in (("Keywords", "mitophagy, mitochondrial autophagy"), ("Authors to follow", "Richard J. Youle")):
            head, _, rest = text.partition(f"## {title}\n")
            text = f"{head}## {title}\n{rest.replace('- ' + chr(10), f'- {item}' + chr(10), 1)}"
        ints = interests.parse(text)
        p = ints.profiles[0]
        self.assertEqual(ints.warnings, [])
        self.assertEqual([k.terms for k in p.keywords], [["mitophagy", "mitochondrial autophagy"]])
        self.assertEqual([a.name for a in p.authors], ["Richard J. Youle"])
        self.assertEqual((p.summary, p.topics, p.claims, p.exclude), ("", [], [], []))

    def test_impact_table(self):
        text = (FIXTURES / "journal-IF-blank.md").read_text(encoding="utf-8")
        self.assertEnglish(text)
        self.assertEqual(impact.read_table(text), {})
        self.assertEqual(impact.read_table(text + "- Genes Dev: 7.4\n- eLife: none\n")["elife"].label, "no IF")


class CommandTest(English):
    """AI 와 Actions 가 부르는 명령의 출력."""

    def setUp(self):
        super().setUp()
        self.t = TempRepo()
        self.addCleanup(self.t.cleanup)
        env = mock.patch.dict(os.environ, {"SMTP_USER": "sender@example.com", "SMTP_PASSWORD": "x", "DIGEST_TO": "me@example.com",
                                           "INBOX_ALLOW": "", "GITHUB_ACTIONS": "", "CLAUDECODE": "", "PAPERDIGEST_NOW": "2026-12-14T05:17",
                                           "GITHUB_STEP_SUMMARY": str(Path(tempfile.mkdtemp(prefix="pd-summary-")) / "summary.md")})
        env.start()
        self.addCleanup(env.stop)

    def cli(self, *args) -> tuple[int, str]:
        out = io.StringIO()
        with mock.patch.object(Path, "cwd", return_value=self.t.repo), redirect_stdout(out), self.assertLogs("paperdigest") as logs:
            logging.getLogger("paperdigest").info("start")
            code = cli.main(list(args))
        text = out.getvalue() + "\n".join(logs.output)
        self.assertEnglish(text)
        return code, text

    def test_interests_and_check(self):
        code, text = self.cli("interests")
        self.assertEqual(code, 0)
        for part in ("✔ Settings (config.toml): mail at 07:00", "daily mail on (up to 10 AI summaries)", "most papers in one mail: no limit",
                     "✔ interests.md: 11 keyword lines", "✔ Search"):
            self.assertIn(part, text)
        busy = europepmc.SourceError("api.openalex.org returned HTTP 503", transient=True)
        with mock.patch.object(europepmc, "find", return_value=(sample_papers(), 3)), \
                mock.patch.object(inbox, "probe", return_value="opened"), mock.patch.object(europepmc, "http", side_effect=busy):
            code, text = self.cli("workflow", "Check")
        self.assertEqual(code, 0, text)
        self.assertIn("✔ Trial search (Europe PMC", text)
        with mock.patch.object(europepmc, "find", side_effect=europepmc.SourceError("HTTP 503", transient=True)), \
                mock.patch.object(inbox, "probe", side_effect=inbox.InboxError("closed")):
            self.assertEqual(self.cli("workflow", "Check")[0], 1)
        with mock.patch.object(run, "test_mail", return_value=["[Test] Daily new papers: 2 · Dec 14"]):
            self.assertIn("✔ Sent: [Test] Daily new papers", self.cli("workflow", "Test mail")[1])
        self.assertNotEqual(self.cli("workflow", "Chekc")[0], 0)

    def test_review_commands(self):
        store = Store(open_data(self.t.repo, create=True), dt.date(2026, 12, 14))
        ctx = run.Context(repo=self.t.repo, cfg=config.Config(), interests=sample_interests(), store=store, secrets=SECRETS, now=at(14, 5, 0),
                          finder=FakeFinder([sample_records()]))
        run.collect(ctx)
        ctx.commit("Records")
        self.assertIn("daily-2026-12-14", self.cli("review", "pending")[1])
        code, text = self.cli("review", "start", "daily-2026-12-14")
        self.assertEqual(code, 0, text)
        path = self.t.repo / "review" / "daily-2026-12-14.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEnglish(json.dumps(data, ensure_ascii=False))
        self.assertEqual(self.cli("review", "check", "daily-2026-12-14")[0], 1)            # 아직 비어 있음
        data["by"] = "Gemini"
        for sd in data["sections"]:
            for v in sd["scores"].values():
                v.update(score=9, reason="Right on claim 1")
        path.write_text(json.dumps(data), encoding="utf-8")
        self.cli("review", "check", "daily-2026-12-14")
        data = json.loads(path.read_text(encoding="utf-8"))
        for sd in data["sections"]:
            sd["summaries"] = {k: summary() for k in sd["picks"]}
        path.write_text(json.dumps(data), encoding="utf-8")
        code, text = self.cli("review", "check", "daily-2026-12-14")
        self.assertEqual(code, 0, text)
        self.assertEqual(review.section_data(json.loads(path.read_text(encoding="utf-8")), "")["picks"], ["MED:41500001", "PPR:PPR1100001"])


if __name__ == "__main__":
    unittest.main()
