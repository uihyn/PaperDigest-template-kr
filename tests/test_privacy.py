"""'제작자도 볼 수 없다'고 적은 말이 정말인지 (사용자 요청, 2026-12-31).

메일 맨 아래, 설치 페이지, 사용법의 '개인정보와 열쇠'는 이렇게 말한다: 프로그램이 연결하는 곳은 표에 적은 것이 전부이고, 검색 사이트로 가는
것은 찾을 말과 번호뿐이며, 메일은 내가 적은 주소로만 나간다. 프로그램이 바뀌어 맞지 않는 말이 되면 여기서 알려 준다.
이 시험에 걸리면 시험보다 그 말과 그림, 표부터 고친다.
"""

import ast
import datetime as dt
import os
import re
import smtplib
import unittest
import urllib.error
import urllib.parse
import urllib.request
from contextlib import suppress
from types import SimpleNamespace
from unittest import mock

from helpers import ROOT, sample_config, sample_interests, sample_papers

from paperdigest import config, details, europepmc, impact, lang, mailcmd, mailer, periods, privacy, render
from paperdigest.inbox import Outcome
from paperdigest.interests import parse
from paperdigest.match import Matcher

from test_docs import EDITIONS, PAGE, WORKFLOW, anchors

PROGRAM = {p.name: p.read_text(encoding="utf-8") for p in sorted((ROOT / "paperdigest").glob("*.py"))}
SETUP = {p.name: p.read_text(encoding="utf-8") for p in sorted((ROOT / "docs/setup").glob("*.js"))}
LINKS = {"doi.org", "europepmc.org", "pubmed.ncbi.nlm.nih.gov", "uihyn.github.io"}      # 메일에 링크로만 나오는 곳. 누른 사람의 브라우저가 연다
GITHUB = {"GITHUB_SERVER_URL": "https://github.com", "GITHUB_REPOSITORY": "someone/PaperDigest"}
MINE = {"SMTP_USER": "paper.bot@gmail.com", "SMTP_PASSWORD": "abcdabcdabcdabcd", "DIGEST_TO": "me@example.org"}


def places() -> dict[str, set[str]]:
    """프로그램이 연결하는 곳 → 연결하는 파일."""
    usual = config.Config()
    found = {"github.com": {"store.py", "privacy.py"}, "api.github.com": {"wake.py"}, usual.smtp_host: {"mailer.py"}, usual.imap_host: {"inbox.py"}}
    for name, text in PROGRAM.items():
        for host in re.findall(r'(?m)^[A-Z_]*API = "https://([^/"]+)', text):
            found.setdefault(host, set()).add(name)
    return found


def table(e) -> list[tuple[set[str], set[str], bool]]:
    """사용법의 표 '프로그램이 연결하는 곳'의 줄마다 (연결하는 곳, 프로그램 파일, 설치 페이지도 연결하는지)."""
    text = e.read(e.manual)
    part = text[text.index(("### 프로그램이 연결하는 곳", "### Where the program connects to")[e.side]):]
    rows = [line.strip("|").split("|") for line in part[:part.index("\n- ")].splitlines() if line.startswith("| ")][1:]
    return [(set(re.findall(r"`([\w.-]+)`", where)), set(re.findall(r"\(\.\./paperdigest/(\w+\.py)\)", files)), "(setup/lib.js)" in files) for where, _, _, files in rows]


class PlacesTest(unittest.TestCase):
    def test_guide_lists_every_place(self):
        """표에 없는 곳에 연결하거나, 연결하지 않는 곳이 표에 남아 있지 않은지. 어느 파일이 연결하는지도 맞는지."""
        found = places()
        written = {host for text in PROGRAM.values() for host in re.findall(r"https?://([\w-]+(?:\.[\w-]+)+)", text)}
        self.assertEqual(written - set(found), LINKS)
        page = {url.removeprefix("https://") for url in re.search(r"connect-src ([^;]+);", EDITIONS[0].read(PAGE))[1].split()}
        for e in EDITIONS:
            rows = table(e)
            self.assertEqual(sorted(host for hosts, _, _ in rows for host in hosts), sorted(found))
            for hosts, files, from_page in rows:
                with self.subTest(edition=e.manual, row=hosts):
                    self.assertEqual(files, set().union(*(found[host] for host in hosts)))
                    self.assertEqual(from_page, bool(hosts & page))

    def test_no_other_way_out(self):
        """네트워크를 여는 곳은 이 네 파일뿐이고, 부르는 바깥 명령은 내 저장소를 다루는 git 과 gh 뿐이다."""
        opening = {"urlopen": {"europepmc.py", "privacy.py"}, "SMTP": {"mailer.py"}, "SMTP_SSL": {"mailer.py"},
                   "IMAP4": {"inbox.py"}, "IMAP4_SSL": {"inbox.py"}}
        others = {"urlretrieve", "build_opener", "HTTPConnection", "HTTPSConnection", "LMTP", "create_connection", "Popen", "check_output", "check_call",
                  "system", "popen", "execv"}
        strange = {"socket", "asyncio", "ftplib", "poplib", "xmlrpc", "webbrowser", "telnetlib", "socketserver", "ctypes"}
        found, commands, modules = {}, set(), set()
        for name, text in PROGRAM.items():
            for node in ast.walk(ast.parse(text)):
                word = getattr(node, "attr", None) or getattr(node, "id", None)
                if word in opening or word in others:
                    found.setdefault(word, set()).add(name)
                if isinstance(node, ast.Import):
                    modules |= {alias.name.split(".")[0] for alias in node.names}
                elif isinstance(node, ast.ImportFrom) and not node.level:
                    modules.add(node.module.split(".")[0])
                elif isinstance(node, ast.Call) and ast.unparse(node.func) == "subprocess.run":
                    commands.add(node.args[0].elts[0].value)
        self.assertEqual((found, commands, modules & strange), (opening, {"git", "gh"}, set()))

    def test_page_reaches_only_two_places(self):
        """설치 페이지에는 다녀간 사람을 세는 것도, 다른 곳에 보내는 것도 없다 (막는 것은 CSP: test_setup_page.py)."""
        code = "".join(SETUP.values())
        self.assertEqual(set(re.findall(r"fetcher\(([^,()]+)", code)), {"`https://api.github.com${path}`", "`https://api.github.com/repos/${full}`", "PD.recentUrl"})
        self.assertRegex(code, r"PD\.recentUrl = [^;]*;[^;]*;\s*return `https://www\.ebi\.ac\.uk/")
        self.assertNotRegex(code, r"sendBeacon|XMLHttpRequest|WebSocket|EventSource|new Image|importScripts")

    def test_runs_use_only_github_itself(self):
        """자동 실행은 GitHub 이 만든 것만 불러 쓴다. 남이 만든 것은 비밀값을 볼 수 있다."""
        for e in EDITIONS:
            text = e.read(WORKFLOW)
            self.assertEqual({used.partition("/")[0] for used in re.findall(r"uses: (\S+)", text)}, {"actions"})
            self.assertNotRegex(text, r"curl|wget|pip install")


class SentTest(unittest.TestCase):
    """밖으로 나가는 것을 붙잡아 들여다본다."""

    def test_search_sites_get_only_words_and_numbers(self):
        """연구 요약·주제·주장·제외어, 내 이름과 메일 주소, 저장소 이름은 어디에도 가지 않는다."""
        profile = parse("## 연구 요약\nSUMMARYWORD\n## 연구 주제\n- TOPICWORD\n## 연구 주장\n- CLAIMWORD\n## 키워드\n- KEYWORD (함께: TOGETHERWORD)\n"
                        "## 주목 저자\n- Jane Q. Authorname\n## 제외어\n- EXCLUDEWORD\n").profiles[0]
        article, preprint = (next(p for p in sample_papers() if p.preprint == kind) for kind in (False, True))
        article.pmcid, preprint.doi = article.pmcid or "PMC1234567", "10.1101/2026.12.01.700001"
        day, sent = dt.date(2026, 12, 16), []

        def fetch(request, timeout=0):
            sent.append(request)
            raise urllib.error.HTTPError(request.full_url, 404, "", None, None)
        with mock.patch.dict(os.environ, {**MINE, **GITHUB}), mock.patch.object(urllib.request, "urlopen", fetch), mock.patch.object(europepmc, "sleep"):
            for ask in (lambda: europepmc.search(europepmc.window_queries([profile], day, day)[0]), lambda: europepmc.find_pmcids(["41500001"]),
                        lambda: europepmc.FullText()(article), lambda: europepmc.FullText()(preprint), lambda: details._ask_crossref(preprint),
                        lambda: impact._openalex(["0890-9369"]), privacy.look):
                with suppress(europepmc.SourceError):
                    ask()
        hosts = {urllib.parse.urlsplit(r.full_url).netloc for r in sent}
        mail = {config.Config().smtp_host, config.Config().imap_host}
        self.assertEqual(hosts, set(places()) - mail - {"api.github.com"})
        text = urllib.parse.unquote_plus(" ".join(f"{r.full_url} {r.headers} {(r.data or b'').decode()}" for r in sent if "github.com" not in r.full_url))
        for word in ("KEYWORD", "TOGETHERWORD", "Authorname"):
            self.assertIn(word, text)
        for word in ("SUMMARYWORD", "TOPICWORD", "CLAIMWORD", "EXCLUDEWORD", "someone", "@", *MINE.values()):
            self.assertNotIn(word, text)
        self.assertEqual({name for r in sent for name in r.headers} - {"User-agent", "Accept", "Content-type"}, set())

    def test_mail_goes_only_to_the_addresses_i_entered(self):
        """제작자나 다른 사람에게 몰래 함께 보내지 않는다. 답장은 부탁한 사람에게만 간다."""
        sec, cfg = mailer.Secrets("paper.bot@gmail.com", "x", ["me@example.org", "lab@example.org"]), sample_config()
        for to, expected in (([], sec.to), (["me@example.org"], ["me@example.org"])):
            with mock.patch.object(smtplib, "SMTP_SSL") as smtp:
                mailer.send(render.Mail("제목", "<p>글</p>", "글", to=to), sec, cfg)
            (message,), called = smtp.return_value.__enter__.return_value.send_message.call_args
            self.assertEqual((called["from_addr"], called["to_addrs"], smtp.call_args.args[0]), (sec.user, expected, "smtp.gmail.com"))
            self.assertEqual([message[name] for name in ("Cc", "Bcc", "Reply-To", "Disposition-Notification-To")], [None] * 4)


def mails() -> list[render.Mail]:
    """종류마다 하나씩: 일일, 주간, 메일 창구의 답장."""
    cfg, profile, papers = sample_config(), sample_interests().profiles[0], []
    for p in sample_papers():
        p.themes[""], p.day = Matcher(profile).evaluate(p), "2026-12-15"
        papers += [p] if p.themes[""] else []
    now = dt.datetime(2026, 12, 16, 10, 47, tzinfo=dt.timezone(dt.timedelta(hours=9)))
    return [render.daily(papers, profile, cfg, now.date()), render.periodic(periods.parse_id("weekly-2026-12-21"), profile, cfg, papers, None, []),
            render.reply("hello", Outcome(mailcmd.parse_request("hello", "hello"), help=True), cfg, now, "https://github.com/someone/PaperDigest")]


class MailTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(lang.use, lang.current())
        self.addCleanup(setattr, privacy, "exposed", False)
        env = mock.patch.dict(os.environ, GITHUB)
        env.start()
        self.addCleanup(env.stop)

    def look(self, status: int | Exception) -> bool | None:
        def fetch(request, timeout):
            self.assertEqual((request.full_url, request.has_header("Authorization")), ("https://github.com/someone/PaperDigest.git/info/refs?service=git-upload-pack", False))
            if isinstance(status, Exception):
                raise status
            if status != 200:
                raise urllib.error.HTTPError(request.full_url, status, "", None, None)
            return mock.MagicMock()
        with mock.patch.object(urllib.request, "urlopen", fetch):
            return privacy.look()

    def test_look_like_a_stranger(self):
        """로그인하지 않은 남에게 저장소가 열리는지."""
        for status, expected in ((200, True), (401, False), (403, False), (404, False), (500, None), (urllib.error.URLError("no"), None), (TimeoutError(), None)):
            with self.subTest(status=status):
                self.assertIs(self.look(status), expected)
                self.assertIs(privacy.exposed, expected is True)
        with mock.patch.dict(os.environ, GITHUB_REPOSITORY=""):
            self.assertIsNone(privacy.look())                       # GitHub 밖에서는 보지 않는다 (시험은 네트워크를 쓰지 못한다)

    def test_bottom_of_every_mail(self):
        """까닭을 보여 주는 링크와 함께. 저장소가 공개되어 있으면 그 말 대신 비공개로 바꾸라고 적는다."""
        said = {"ko": ("제작자를 포함해 다른 사람은 내 정보와 연구 내용을 볼 수 없고", "그 AI 는 관심사와 논문을 읽습니다", "왜 그런지 보기", "PaperDigest-template-kr/#privacy",
                       "이 저장소는 공개되어 있어", "설정 열기"),
                "en": ("neither the developer nor anyone else can see your information or your research", "that AI reads your interests and the papers", "See why",
                       "PaperDigest-template-en/#privacy", "This repository is public", "Open the settings")}
        for language, (promise, but, why, page, public, settings) in said.items():
            lang.use(language)
            for status in (404, 200):
                self.look(status)
                for mail in mails():
                    with self.subTest(language=language, status=status, mail=mail.subject):
                        for text in (mail.html, mail.text):
                            self.assertEqual([part in text for part in (promise, but, page, public)], [status == 404] * 3 + [status == 200])
                        link, url = (why, f"https://uihyn.github.io/{page}") if status == 404 else (settings, "https://github.com/someone/PaperDigest/settings")
                        self.assertRegex(mail.html, rf'<a href="{re.escape(url)}"[^>]*>{link}</a>')
                        self.assertIn(f"{link}: {url}\n", mail.text)

    def test_mails_tell_nobody(self):
        """열어 봤는지 알리는 숨은 그림이나, 누른 것을 세는 링크가 없다."""
        sites = LINKS | {"github.com", "pmc.ncbi.nlm.nih.gov"}
        for language in ("ko", "en"):
            lang.use(language)
            for mail in mails():
                with self.subTest(language=language, mail=mail.subject):
                    self.assertNotRegex(mail.html, r"(?i)<(img|link|script|iframe|object|embed|video|audio|form|base)\b|\bsrc=|url\(|@import|http-equiv=\"refresh")
                    urls = [urllib.parse.urlsplit(url) for url in re.findall(r'href="([^"]+)"', mail.html)]
                    self.assertGreater(len(urls), 2)
                    self.assertLessEqual({url.netloc for url in urls if url.scheme != "mailto"}, sites)


class WordsTest(unittest.TestCase):
    def test_links_lead_to_the_reasons(self):
        """메일의 '왜 그런지 보기'는 설치 페이지의 그림을, 거기의 '모두 보기'는 사용법의 표를 연다."""
        self.assertIn('id="privacy"', SETUP["about.js"])
        self.assertIn('location.hash === "#privacy"', SETUP["app.js"])
        for e in EDITIONS:
            anchor = re.search(r'const PRIVACY = .*say\("([^"]+)", "([^"]+)"\)', SETUP["about.js"])[e.side + 1]
            name, _, title = anchor.partition("#")
            self.assertEqual(name, e.manual)
            self.assertIn(title, anchors(e.read(e.manual)))

    def test_same_picture(self):
        """사용법의 그림과 설치 페이지의 그림이 같은 것을 말하는지: 내 계정 안의 셋, 밖의 셋, 오가는 것."""
        inside = (("내 GitHub", "Your GitHub"), ("내 Gmail", "Your Gmail"), ("내 메일함", "Your inbox"))
        outside = (("논문 검색 사이트", "Paper search sites"), ("내가 고른 AI", "The AI you choose"), ("제작자", "The developer"))
        for e in EDITIONS:
            words = re.findall(r"<text [^>]*>([^<]+)</text>", e.read(f"{e.pictures}/{('정보의-흐름', 'data-flow')[e.side]}.svg"))
            for pair in inside + outside:
                self.assertIn(pair[e.side], words)
                self.assertIn(f'say("{pair[0]}", "{pair[1]}")', SETUP["about.js"])


if __name__ == "__main__":
    unittest.main()
