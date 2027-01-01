"""명령줄: 점검·자동 실행의 성공·실패 판정 (Europe PMC 가 잠시 안 될 때)."""

import datetime as dt
import io
import json
import os
import smtplib
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from paperdigest import __main__ as cli
from paperdigest import config, details, europepmc, impact, inbox, privacy, review, run, wake
from paperdigest.mailer import Secrets
from paperdigest.match import Matcher
from paperdigest.store import Store, open_data

from helpers import FakeDetails, FakeFinder, FakeMailbox, TempRepo, sample_interests, sample_papers

ENV = {"SMTP_USER": "sender@example.com", "SMTP_PASSWORD": "x", "DIGEST_TO": "me@example.com",
       "INBOX_ALLOW": "", "GITHUB_ACTIONS": "", "PAPERDIGEST_NOW": "", "CLAUDECODE": ""}


class CliTest(unittest.TestCase):
    def setUp(self):
        self.t = TempRepo()
        self.addCleanup(self.t.cleanup)
        self.summary = Path(tempfile.mkdtemp(prefix="pd-summary-")) / "summary.md"
        env = mock.patch.dict(os.environ, dict(ENV, GITHUB_STEP_SUMMARY=str(self.summary)))
        env.start()
        self.addCleanup(env.stop)
        probe = mock.patch.object(inbox, "probe", return_value="받은편지함 열림 (시험)")
        probe.start()
        self.addCleanup(probe.stop)

    def check_with(self, err):
        with mock.patch.object(europepmc, "find", side_effect=err), \
             self.assertLogs("paperdigest", level="INFO") as logs:
            code = cli.cmd_check(self.t.repo)
        return code, "\n".join(logs.output)

    def test_check_server_busy_is_not_failure(self):
        code, text = self.check_with(europepmc.SourceError("www.ebi.ac.uk 응답 오류 HTTP 503 (4번 시도)",
                                                           transient=True))
        self.assertEqual(code, 0)
        self.assertIn("⚠ 시험 검색: Europe PMC(논문 검색 서버)가 잠시 응답하지 않습니다", text)
        self.assertNotIn("✘", text)
        self.assertNotIn("관심 논문: 0편", text)              # 찾지 못한 것을 0편으로 보이지 않게
        self.assertIn("✔ 메일 창구: 받은편지함 열림", text)

    def test_check_rejected_query_fails(self):
        code, text = self.check_with(europepmc.SourceError("www.ebi.ac.uk 응답 오류 HTTP 400"))
        self.assertEqual(code, 1)
        self.assertIn("✘ 시험 검색 실패: www.ebi.ac.uk 응답 오류 HTTP 400", text)

    def test_check_with_one_account(self):
        """평소 쓰는 Gmail 하나로 보내고 받는 사람에게는 메일 창구를 쓰지 않는다고 알린다."""
        busy = europepmc.SourceError("HTTP 503", transient=True)
        with mock.patch.dict(os.environ, {"DIGEST_TO": ENV["SMTP_USER"]}), mock.patch.object(smtplib, "SMTP_SSL") as smtp:
            code, text = self.check_with(busy)
            server = smtp.return_value.__enter__.return_value
            self.assertEqual((code, server.login.call_count, server.send_message.called), (0, 1, False))
            self.assertIn("✔ 메일 로그인: 됨", text)              # 받은편지함을 열지 않으니 비밀번호는 여기서 확인
            self.assertIn("· 메일 창구: 보내는 주소와 받는 주소가 같아 쓰지 않음", text)
            self.assertNotIn("받은편지함 열림", text)
            server.login.side_effect = smtplib.SMTPAuthenticationError(535, b"no")
            smtp.return_value.__exit__.return_value = False
            code, text = self.check_with(busy)
        self.assertEqual(code, 1)
        self.assertIn("✘ 메일 로그인 실패: SMTP_PASSWORD", text)

    def test_check_shows_affiliation_and_impact(self):
        """점검은 저자 소속·학술지 IF 도 실제로 찾아본다 (Crossref·OpenAlex 가 되는지 여기서 드러남)."""
        def http(url, data=None, timeout=0, tries=0):
            if url.startswith(impact.OPENALEX_API):
                return b'{"summary_stats": {"2yr_mean_citedness": 23.7}, "counts_by_year": []}'
            if url.startswith(europepmc.API):
                self.assertIn('ISSN:"0305-1048"', data["query"])
                return b'{"hitCount": 2390}'
            self.assertTrue(url.startswith(details.CROSSREF_API), url)
            return json.dumps({"message": {"author": [
                {"family": "Castiglioni", "affiliation": []},
                {"family": "Claycomb", "affiliation": [{"name": "University of Toronto, Toronto, Canada"}]}]}}).encode()
        with mock.patch.object(europepmc, "find", return_value=(sample_papers(), 3)), \
             mock.patch.object(europepmc, "http", http), mock.patch.object(europepmc, "sleep"), \
             self.assertLogs("paperdigest", level="INFO") as logs:
            self.assertEqual(cli.cmd_check(self.t.repo), 0)
        text = "\n".join(logs.output)
        self.assertRegex(text, r"\(Nucleic Acids Res · 추정 IF 18\.2 · 2026-12-12 · University of Massachusetts Chan Medical School, USA\)")
        self.assertRegex(text, r"\(bioRxiv · 2026-[\d-]+ · University of Toronto, Canada\)")
        self.assertIn("✔ 저자 소속·학술지 IF: 2편 중 소속 2편 · 학술지 논문 1편의 IF 는 공식 0 · 추정 1 · 못 찾음 0 "
                      "(학술지-IF.md 비어 있음)", text)

    def test_interests_shows_search_count(self):
        (self.t.repo / "관심사.md").write_text("## 키워드\n- piRNA, PIWI\n- PRG-1 (함께: elegans)\n"
                                              "## 주목 저자\n- Craig C. Mello\n", encoding="utf-8")
        out = io.StringIO()
        with mock.patch.object(Path, "cwd", return_value=self.t.repo), redirect_stdout(out):
            self.assertEqual(cli.main(["interests"]), 0)
        self.assertIn("✔ 검색식: 키워드 줄·주목 저자 3개 → 한 번 모을 때 Europe PMC 에 1번 나눠 찾음", out.getvalue())

    def cli(self, *args) -> tuple[int, str]:
        out = io.StringIO()
        with mock.patch.object(Path, "cwd", return_value=self.t.repo), redirect_stdout(out):
            code = cli.main(list(args))
        return code, out.getvalue()

    def test_daily_review_commands(self):
        """예약 작업이 새벽에 하는 순서: pending → collect → pending → start → check → check."""
        store = Store(open_data(self.t.repo, create=True), dt.date(2026, 12, 15))
        store.commit("첫 기록")
        with mock.patch.dict(os.environ, {"PAPERDIGEST_NOW": "2026-12-16T05:17"}):
            code, out = self.cli("review", "pending")
            self.assertEqual(code, 0)
            self.assertIn("먼저 `python3 -m paperdigest review collect` 를 실행하세요", out)
            self.assertNotIn("할 일이 없습니다", out)

            def collect(repo, cfg, now):                  # Actions 가 모은 것처럼
                run.run_once(repo, cfg, sample_interests(), Secrets("", "", []), now, finder=FakeFinder(),
                             pmcids=lambda ids: {}, fulltext=lambda p: "", mailbox=FakeMailbox(), **FakeDetails().fakes)
                return "✔ 오늘 논문을 모아 두었습니다"
            with mock.patch.object(wake, "collect", collect):
                self.assertIn("✔ 오늘 논문을 모아 두었습니다", self.cli("review", "collect")[1])
            code, out = self.cli("review", "pending")
            self.assertIn("- daily-2026-12-16  (일일 · 12월 16일 (수) · 받는 날 12월 16일 (수) · 후보 2편 · 전문 0편)"
                          "  ← 오늘 07:00 메일. 그 전에 올려야 실립니다", out)

            code, out = self.cli("review", "start", "daily-2026-12-16")
            self.assertEqual(code, 0)
            self.assertIn("[요약할 논문 규칙] 4점 이상과 주목 저자의 논문을 점수 높은 순으로 최대 10편 요약합니다", out)
            self.assertIn("더해진 요약 칸을 채우세요", out)
            self.assertIn("by 에는 요약하는 AI 의 이름(Gemini, ChatGPT, Claude)을 적으세요", out)
            self.assertIn("새 갈래(`git switch -c ai/<이름>`)에 push 하세요", out)          # main 에서 시작했으면
            path = self.t.repo / "review" / "daily-2026-12-16.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["by"], "")
            self.assertIn("by 에 이 요약을 쓰는 AI 이름을 적으세요", self.cli("review", "check", "daily-2026-12-16")[1])
            data["by"] = "Gemini"
            for i, v in enumerate(data["sections"][0]["scores"].values()):
                v.update(score=8 - 3 * i, reason="이유")
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            code, out = self.cli("review", "check", "daily-2026-12-16")
            self.assertEqual(code, 1)
            self.assertIn("요약할 논문: MED:41500001, PPR:PPR1100001\n", out)
            data = json.loads(path.read_text(encoding="utf-8"))
            for s in data["sections"][0]["summaries"].values():
                s.update(basis="abstract", conclusions=["결론."], results=list("12345"), relevance=["관련성."])
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            code, out = self.cli("review", "check", "daily-2026-12-16")
            self.assertEqual(code, 0, out)
            self.assertIn("✔ 통과", out)

    def test_claude_code_is_not_asked_its_name(self):
        """Claude 예약 작업 안에서는 by 를 채워 둔다 (전부터 쓰던 작업 요청문이 그대로 되게)."""
        store = Store(open_data(self.t.repo, create=True), dt.date(2026, 12, 16))
        papers = sample_papers()
        for p in papers:
            p.day, p.themes = "2026-12-16", {"": Matcher(sample_interests().profiles[0]).evaluate(p)}
        store.add_papers([p for p in papers if p.themes[""]])
        store.commit("기록")
        self.t.git("switch", "-q", "-c", "claude/review")
        with mock.patch.dict(os.environ, {"PAPERDIGEST_NOW": "2026-12-16T05:17", "CLAUDECODE": "1"}):
            out = self.cli("review", "start", "daily-2026-12-16")[1]
        self.assertNotIn("by 에는", out)
        self.assertIn("지금 작업 갈래(claude/review)에 push 하세요", out)
        data = json.loads((self.t.repo / "review" / "daily-2026-12-16.json").read_text(encoding="utf-8"))
        self.assertEqual(review.ai_name(data["by"]), "Claude")

    def test_check_shows_ai(self):
        """점검은 어느 AI 의 요약이 마지막으로 언제 왔는지 보여 준다 (예약 작업이 잘 도는지 보는 곳)."""
        busy = europepmc.SourceError("HTTP 503", transient=True)
        store = Store(open_data(self.t.repo, create=True), dt.date(2026, 12, 16))
        store.commit("첫 기록")
        with mock.patch.dict(os.environ, {"PAPERDIGEST_NOW": "2026-12-16T09:00"}):
            code, text = self.check_with(busy)
            self.assertEqual(code, 0)
            self.assertIn("· AI 요약: 아직 받은 것이 없습니다 (선택, README.md 8단계)", text)
            store.save_review("daily-2026-12-15", {"by": "Claude 예약 작업", "sections": []})
            store.save_review("daily-2026-12-16", {"by": "ChatGPT", "sections": []})
            store.state["reviews"]["daily-2026-12-16"] = {"at": "2026-12-16T08:40", "late": True}
            store.commit("요약")
            self.assertIn("✔ AI 요약: ChatGPT · 마지막 일일 요약 12월 16일 (수) (메일이 나간 뒤에 옴)", self.check_with(busy)[1])

    def test_nothing_pending(self):
        Store(open_data(self.t.repo, create=True), dt.date(2026, 12, 15)).commit("첫 기록")
        with mock.patch.dict(os.environ, {"PAPERDIGEST_NOW": "2026-12-16T21:37"}):
            self.assertIn("기다리는 메일이 없습니다", self.cli("review", "pending")[1])

    def test_settings_show_most_papers(self):
        """점검과 interests 의 첫 줄에서 메일마다 최대 몇 편인지 볼 수 있다."""
        ints = cli.load_settings(self.t.repo)[1]
        longer = "월간 1일 최대 10편 · 분기 최대 10편 · 반기 최대 10편 · 연간 최대 10편 · 꼭 볼 논문만 싣는 메일 월간·분기·반기·연간"
        for text, want in (("", f"매일 메일 켬 (AI 요약 최대 10편) · 주간 월요일 2~5편 · {longer} · 한 통의 최대 논문 수 제한 없음"),
                           ("[daily]\nmax_papers = 6\nsummaries = 0\n[weekly]\nmax_papers = 4\n",
                            f"매일 메일 켬 (AI 요약 끔) · 주간 월요일 2~4편 · {longer} · 한 통의 최대 논문 수 일일 6편, 주간 4편"),
                           ("[daily]\nenabled = false\nmax_papers = 6\n" + "".join(f"[{k}]\nenabled = false\n" for k in ("monthly", "quarterly", "halfyearly", "yearly")),
                            "매일 메일 끔 · 주간 월요일 2~5편 · 한 통의 최대 논문 수 제한 없음")):
            line = cli.describe_settings(config.parse(text), ints)[0]
            self.assertTrue(line.endswith(want), line)

    def test_too_many_searches_warns(self):
        path = self.t.repo / "관심사.md"
        many = "".join(f"- Person{i} Q. Researcher{i} (함께: piRNA, germline, small RNA)\n" for i in range(200))
        path.write_text(path.read_text(encoding="utf-8").replace("## 주목 저자\n", "## 주목 저자\n" + many, 1),
                        encoding="utf-8")
        line = cli.describe_search(cli.load_settings(self.t.repo)[1])
        self.assertTrue(line.startswith("⚠ 검색식: 키워드 줄·주목 저자 215개"), line)
        self.assertIn("8번 이하 권장", line)

    def test_workflow_warning_only_is_success(self):
        ctx = SimpleNamespace(report=["메일 창구: 새 요청 없음"], errors=[],
                              warnings=["모으기: Europe PMC(논문 검색 서버)가 잠시 응답하지 않아 다음 자동 실행에서 다시 모읍니다"])
        with mock.patch.object(run, "run_once", return_value=ctx), self.assertLogs("paperdigest", level="INFO"):
            self.assertEqual(cli.cmd_workflow(self.t.repo, "자동"), 0)
        self.assertIn("- ⚠ 모으기: Europe PMC", self.summary.read_text(encoding="utf-8"))

    def test_warns_when_everybody_can_see_the_repository(self):
        """'다른 사람은 볼 수 없다'고 메일에 적으므로, 실행할 때마다 저장소가 비공개인지 남처럼 열어 본다."""
        done = SimpleNamespace(report=["새 논문 없음"], errors=[], warnings=[])
        busy = europepmc.SourceError("HTTP 503", transient=True)
        with mock.patch.dict(os.environ, GITHUB_ACTIONS="true"), mock.patch.object(run, "run_once", return_value=done):
            for seen, in_run, in_check in ((True, "공개되어 있어", "⚠ 저장소: 이 저장소는 공개되어 있어"), (False, "", "✔ 저장소: 비공개"), (None, "", "")):
                with self.subTest(seen=seen), mock.patch.object(privacy, "look", return_value=seen), redirect_stdout(io.StringIO()) as shown:
                    with mock.patch.object(cli, "log"):
                        self.assertEqual(cli.cmd_workflow(self.t.repo, "자동"), 0)
                    self.assertEqual("::warning::이 저장소는 공개되어 있어" in shown.getvalue(), bool(in_run))
                    code, text = self.check_with(busy)
                    self.assertEqual((code, in_check in text, "저장소: " in text), (0, True, bool(in_check)))

    def test_rests_until_secrets_are_set(self):
        """새로 만든 저장소: 비밀값이 없으면 관심사.md 가 빈칸 그대로여도 실패하지 않고 쉰다. 넣은 뒤에는 무엇이 틀렸는지 알린다."""
        (self.t.repo / "관심사.md").write_text("# 내 관심사\n\n## 연구 요약\n\n## 키워드\n\n- \n", encoding="utf-8")
        nothing = {"SMTP_USER": "", "SMTP_PASSWORD": "", "DIGEST_TO": ""}
        with mock.patch.dict(os.environ, nothing), self.assertLogs("paperdigest", level="INFO"):
            self.assertEqual(cli.cmd_workflow(self.t.repo, "자동"), 0)
        self.assertIn("## 쉬는 중", self.summary.read_text(encoding="utf-8"))
        with self.assertLogs("paperdigest", level="ERROR") as logs:
            self.assertEqual(cli.cmd_workflow(self.t.repo, "자동"), 1)
        self.assertIn("키워드나 주목 저자를 하나 이상", "\n".join(logs.output))

    def test_workflow_error_is_failure(self):
        ctx = SimpleNamespace(report=[], warnings=[], errors=["모으기 실패: www.ebi.ac.uk 응답 오류 HTTP 400"])
        with mock.patch.object(run, "run_once", return_value=ctx), self.assertLogs("paperdigest", level="INFO"):
            self.assertEqual(cli.cmd_workflow(self.t.repo, "자동"), 1)
        self.assertIn("- ✘ 모으기 실패", self.summary.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
