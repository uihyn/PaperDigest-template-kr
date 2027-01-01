"""클릭하며 설치하는 페이지(docs/index.html, docs/setup/): 비밀값을 제대로 잠그는지, 프로그램과 같은 이름과 규칙을 쓰는지, 두 말이 모두 있는지.

페이지의 계산(lib.js)은 node 로 돌려 파이썬과 견준다. node 가 없는 컴퓨터에서는 그 시험만 건너뛴다.
화면을 눈으로 보려면 python3 tests/preview.py 가 만드는 preview/setup.html 을 Chrome 이나 Edge 로 연다.
"""

import base64
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import tomllib
import unittest
import urllib.parse
from unittest import mock

from paperdigest import config, europepmc, interests, lang, mailer, periods, render, run, version, wake
from paperdigest.edit import COMMON_WORDS, InterestsDoc
from paperdigest.store import DATA_BRANCH

from helpers import FIXTURES, HANGUL, INTERESTS, ROOT, ENGLISH_INTERESTS
from preview import setup_page
from test_docs import AHEAD, EDITIONS, GUIDE, PAGE

SETUP = ROOT / "docs/setup"
OURS = ("lib.js", "map.js", "about.js", "scenes.js", "app.js")
NODE = shutil.which("node")

ANSWER = """확인했습니다. 아래처럼 채웠습니다.

① 채운 것: 키워드 3줄, 주목 저자 2명
② 확인할 것: 저자 이름의 철자

③ 관심사 글
```markdown
# 내 관심사

## 연구 요약
파킨슨병 모델에서 미토파지를 연구한다.

## 연구 주장
- PINK1 활성이 먼저 필요하다

## 키워드
- mitophagy, mitochondrial autophagy
- PINK1, Parkin (함께: mitochondria)
- 미토파지 수용체: OPTN, NDP52
아래는 넣을지 말지 정해 주세요.
- (함께: neuron)

## 주목 저자
- Richard J. Youle
- 김철수

## 제외어
- cancer (예외: mitophagy)
```
더 고칠 것이 있으면 알려 주세요.
"""


def code(js: str) -> tuple[str, list[list[str]]]:
    """주석을 지운 글과, 그 안의 say(…) 마다 인자들의 글. (따옴표·역따옴표·정규식 안의 괄호와 빗금은 글자로 본다)"""
    out, calls, open_calls, i = [], [], [], 0
    nested = []                                       # 역따옴표 글 안의 ${ … } 가 열린 자리의 괄호 깊이
    depth = 0

    def copy(end: int) -> None:
        nonlocal i
        out.append(js[i:end])
        for call in open_calls:
            call["args"][-1] += js[i:end]
        i = end

    def template(start: int) -> int:                  # 역따옴표 글의 다음 ${ 나 끝까지
        j = start
        while js[j] != "`" and js[j:j + 2] != "${":
            j += 2 if js[j] == "\\" else 1
        return j + 1 if js[j] == "`" else j + 2

    while i < len(js):
        c = js[i]
        if js.startswith("//", i) or js.startswith("/*", i):
            i = js.find("\n", i) if js[i + 1] == "/" else js.index("*/", i) + 2
        elif c in "\"'":
            copy(re.compile(rf"{c}(?:\\.|[^\\{c}])*{c}").match(js, i).end())
        elif c == "`" or (c == "}" and nested and nested[-1] == depth):
            if c == "}":
                nested.pop()
            end = template(i + 1)
            if js[end - 2:end] == "${":
                nested.append(depth)
            copy(end)
        elif c == "/" and "".join(out).rstrip()[-1:] in "(,=:[!&|?{;}":
            copy(re.compile(r"/(?:\\.|\[(?:\\.|[^\]\\])*\]|[^/\\\n])+/[a-z]*").match(js, i).end())
        else:
            if js.startswith("say(", i) and not re.match(r"[\w.]", js[i - 1:i] or " "):
                copy(i + 4)
                depth += 1
                open_calls.append({"depth": depth, "args": [""]})
                continue
            if c in "([{":
                depth += 1
            elif c in ")]}":
                if open_calls and open_calls[-1]["depth"] == depth:
                    calls.append(open_calls.pop()["args"])
                depth -= 1
            elif c == "," and open_calls and open_calls[-1]["depth"] == depth:
                out.append(c)
                open_calls[-1]["args"].append("")
                i += 1
                continue
            copy(i + 1)
    return "".join(out), calls


def node(script: str, data: object = None) -> object:
    """lib.js 를 읽은 node 에서 script(data) 의 결과."""
    program = (f"globalThis.nacl = require({json.dumps(str(SETUP / 'vendor/nacl-fast.min.js'))}); require({json.dumps(str(SETUP / 'lib.js'))});\n"
               "const PD = globalThis.PD, data = JSON.parse(require('fs').readFileSync(0, 'utf8'));\n"
               f"(async () => {{ {script} }})().then((x) => process.stdout.write(JSON.stringify(x)));")
    done = subprocess.run([NODE, "-e", program], input=json.dumps(data), capture_output=True, text=True, timeout=60, encoding="utf-8")
    if done.returncode:
        raise AssertionError(done.stderr)
    return json.loads(done.stdout)


class ShellTest(unittest.TestCase):
    def shells(self):
        for e in EDITIONS:
            with self.subTest(lang=e.side):
                yield e, e.read(PAGE)

    def test_files_are_there(self):
        for e, html in self.shells():
            names = re.findall(r'(?:src|href)="([^":]+)"', html)
            self.assertIn("setup/app.js", names)
            for name in names:
                there = e.path(f"docs/{name}")
                self.assertTrue((there if there.is_file() else ROOT / "docs" / name).is_file(), name)
            self.assertEqual({n for n in names if n.endswith(".js")} - {"requests.js", "setup/vendor/nacl-fast.min.js"},
                             {f"setup/{n}" for n in OURS})

    def test_page_only_talks_to_github_and_europe_pmc(self):
        """열쇠와 비밀번호를 다루는 페이지라, 남의 코드를 불러오거나 다른 곳에 연결하지 못하게 막아 둔다."""
        for e, html in self.shells():
            rules = dict(r.strip().split(" ", 1) for r in re.search(r'Content-Security-Policy" content="([^"]+)"', html)[1].split(";"))
            self.assertEqual(rules["default-src"], "'none'")
            self.assertEqual(rules["script-src"], "'self'")
            self.assertEqual(rules["connect-src"].split(), ["https://api.github.com", "https://www.ebi.ac.uk"])
            self.assertEqual(re.findall(r"<script(?![^>]*\bsrc=)|\son\w+=|<iframe", html), [])
            self.assertIn('name="referrer" content="no-referrer"', html)

    def test_no_inline_styles(self):
        """글 속의 style="…" 은 페이지를 지키는 규칙(CSP)이 막아 조용히 사라진다. 모습은 style.css 에만 적는다."""
        for name in OURS:
            self.assertNotRegex((SETUP / name).read_text(encoding="utf-8"), r"\sstyle=|setAttribute\(.style", name)

    def test_one_file(self):
        """열어 보라고 건네는 파일 하나(preview/setup.html): 빠진 조각이 없고, 안에 넣은 코드만 돌고, 연결할 수 있는 곳은 올려 둔 페이지와 같다."""
        for e, html in self.shells():
            one = setup_page(html, [e.path(PAGE).parent, ROOT / "docs"])
            rules = dict(r.strip().split(" ", 1) for r in re.search(r'Content-Security-Policy" content="([^"]+)"', one)[1].split(";"))
            for tag in ("script", "style"):
                inside = re.findall(rf"<{tag}>(.*?)</{tag}>", one, re.S)
                self.assertEqual(rules[f"{tag}-src"].split(), [f"'sha256-{base64.b64encode(hashlib.sha256(s.encode()).digest()).decode()}'" for s in inside])
            self.assertEqual((len(re.findall("<script>", one)), rules["default-src"], rules["connect-src"]), (len(OURS) + 2, "'none'", "https://api.github.com https://www.ebi.ac.uk"))
            self.assertEqual(re.findall(r'(?:src|href)=\\?"(?!data:|https:|mailto:|\$\{)[^"]+"|url\((?!["\']?data:|#|%23|\$\{)[^)]*\)', one), [])

    def test_language_and_template(self):
        for e, html in self.shells():
            self.assertIn(f'<html lang="{("ko", "en")[e.side]}" translate="no" data-template="uihyn/PaperDigest-template-{("kr", "en")[e.side]}">', html)

    def test_same_shell_in_both_languages(self):
        bones = {(tuple(re.findall(r'<(\w+)|\b(?:id|class|src|name|property)="([^"]*)"', re.sub(r"<!--.*?-->", "", html, flags=re.S))),
                  re.search(r'Content-Security-Policy".*', html)[0]) for _, html in self.shells()}
        self.assertEqual(len(bones), 1)


class TwoLanguagesTest(unittest.TestCase):
    def test_every_text_is_in_both_languages(self):
        """화면의 글은 모두 say("한국어", "English") 로 나란히. 영어로만 보이는 글은 say("", "English")."""
        reads = {"lib.js": r"const SECTIONS = \{.*?\n\};|const (HEADING|CONDITION|EVERY).*?\n|\^\(함께\|with\)\$|\[:시\]",      # 관심사와 설정을 읽는 규칙은 두 말을 모두 알아듣는다
                 "map.js": r"const PARTICLE = .*?\n"}                                                       # 줄을 바꿀 곳을 고르는 한국어 조사
        for name in OURS:
            js, calls = code((SETUP / name).read_text(encoding="utf-8"))
            js = re.sub(reads.get(name, r"$^"), "", js, flags=re.S)
            with self.subTest(file=name):
                if name != "lib.js":
                    self.assertTrue(calls)
                for args in calls:
                    self.assertEqual(len(args), 2, args)
                    self.assertIsNone(HANGUL.search(args[1]), args[1])
                    self.assertTrue(args[1].strip(), args)
                    js = js.replace(args[0], "", 1)
                left = [m for m in re.findall(r".*[ㄱ-ㅎㅏ-ㅣ가-힣].*", js) if HANGUL.search(re.sub(r"\[[ㄱ-힣-]+\]", "", m))]
                self.assertEqual(left, [], "say(…) 밖의 한국어")


class ColourTest(unittest.TestCase):
    def test_colours_of_the_drawing(self):
        """전체 구조 그림의 네 색: 서로 다르고, 그 위의 글과 그림이 또렷하다 (대비 4.5 이상). 고르는 둘은 함께 일하는 GitHub 의 색을 쓴다."""
        def light(colour):
            r, g, b = (c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in (int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)))
            return .2126 * r + .7152 * g + .0722 * b
        css = (SETUP / "style.css").read_text(encoding="utf-8")
        colours = {}
        for names, body in re.findall(r"(?m)^((?:\.at-\w+,? ?)+)\{([^}]*--on[^}]*)\}", css):
            colours |= {name: dict(re.findall(r"--(\w+): (#\w{6})", body)) for name in re.findall(r"at-(\w+)", names)}
        self.assertEqual(set(colours), {"interests", "github", "gmail", "inbox", "alarm", "ai"})
        self.assertEqual((len({c["on"] for c in colours.values()}), colours["alarm"], colours["ai"]), (4, colours["github"], colours["github"]))
        for name, c in colours.items():
            for ink, ground in (("#ffffff", c["on"]), (c["pale"], c["dim"])):
                self.assertGreaterEqual((light(ink) + .05) / (light(ground) + .05), 4.5, (name, ink, ground))
        for before, after in (("interests", "github"), ("github", "gmail"), ("gmail", "inbox")):
            self.assertEqual(colours[before]["to"], colours[after]["c"])                                       # 화살표는 다음 곳의 색으로 이어진다


class SameNamesTest(unittest.TestCase):
    """페이지가 GitHub 에 부탁하는 이름은 프로그램의 것과 같아야 한다."""

    def setUp(self):
        self.lib, self.app = ((SETUP / n).read_text(encoding="utf-8") for n in ("lib.js", "app.js"))

    def test_actions_and_files(self):
        self.assertIn(f'const WORKFLOW = "{config.WORKFLOW}", REPO = "PaperDigest", DATA = "{DATA_BRANCH}";', self.lib)
        self.assertIn(f'FLOW = "{config.WORKFLOW}"', self.app)
        for name, action in (("NOW", "now"), ("TEST", "test")):
            korean, english = wake.ACTIONS[action]
            self.assertIn(f'{name} = say("{korean}", "{english}")', self.app)
        for e in EDITIONS:
            self.assertIn(next(iter(e.forms)), self.app)                       # 관심사.md, interests.md
            self.assertIn(e.manual, self.app)

    def test_most_papers(self):
        """권하는 최대 논문 수는 프로그램과 같고, 손으로 고치는 사람에게 말하는 차례는 설정 파일의 차례와 같다."""
        numbers = ", ".join(f"{kind}: {n}" for kind, n in config.SUGGESTED.items())
        self.assertIn(f"PD.SUGGESTED = {{ {numbers} }};", self.lib)
        names = re.findall(r'\["(\w+)", say\("(\S+?)", "(\S+?)"\), say\(', self.app[self.app.index("const MAILS ="):].split("]];")[0])
        self.assertEqual(names, [(kind, *periods.KIND_NAMES[kind]) for kind in config.SUGGESTED])
        for e in EDITIONS:
            lines = re.findall(r"^(?:\[(\w+)\]|(max_papers) = \d+ +#)", e.read("config.toml"), re.M)
            self.assertEqual([lines[i - 1][0] for i, (_, name) in enumerate(lines) if name], list(config.SUGGESTED))

    def test_link_in_the_mails(self):
        """메일 맨 아래의 '설정 바꾸기' 버튼이 여는 주소를 페이지가 알아듣고, 그 페이지는 안내(README)의 버튼이 여는 곳과 같은지."""
        address = re.compile(re.search(r"= /(.*)/\.exec\(location\.hash\)", self.app)[1].replace(r"\/", "/"))
        self.addCleanup(lang.use, lang.current())
        for e in EDITIONS:
            lang.use(("ko", "en")[e.side])
            with mock.patch.dict(os.environ, GITHUB_SERVER_URL="https://github.com", GITHUB_REPOSITORY="some-one/My.papers_2"):
                page, _, rest = render.settings_url().partition("#")
            self.assertEqual(address.fullmatch(f"#{rest}").group(1, 3), ("settings", "some-one/My.papers_2"))
            self.assertTrue(f'<a href="{page}">' in e.read(GUIDE) and f"]({page}#settings)" in e.read(GUIDE), page)
            for short in ("#settings", "#alarm"):
                self.assertTrue(address.fullmatch(short))
        for wrong in ("#settings/me", "#settings/me/papers/x", "#settings/me/<b>", "#intro"):
            self.assertIsNone(address.fullmatch(wrong), wrong)

    def test_times_in_the_requests(self):
        """AI 에게 줄 글에 적힌 시각을 고른 시각으로 바꿔 주므로, 그 글에 바로 그 시각이 한 번 적혀 있어야 한다."""
        found = re.findall(r'timed\((?:TEXT\.(\w+)|say\("([^"]+)", "([^"]+)"\)), say\("([^"]+)", "([^"]+)"\), AHEAD\.(\w+)\)', self.app)
        self.assertEqual({early for *_, early in found}, {"gemini", "chatgpt"})                 # Claude 는 시각을 글이 아니라 칸에 넣는다
        for name, *said, korean, english, early in found:
            for e in EDITIONS:
                text = json.loads(e.read("docs/requests.js").split("window.PD_TEXT = ", 1)[1].rstrip().rstrip(";"))[name] if name else said[e.side]
                self.assertEqual(text.count((korean, english)[e.side]), 1, early)
            minutes = 7 * 60 - AHEAD[early]
            self.assertEqual((korean, english), (f"오전 {minutes // 60}시 {minutes % 60}분", f"{minutes // 60}:{minutes % 60:02} AM"))

    def test_secrets(self):
        names = {"SMTP_USER": 2, "SMTP_PASSWORD": 2, "DIGEST_TO": 3}                    # 자동으로 넣을 때와 직접 넣을 때, 받는 주소는 나중에 바꿀 때도
        self.assertEqual(set(mailer.Secrets("", "", []).missing()), set(names))
        for name, times in names.items():
            self.assertEqual(len(re.findall(rf"\b{name}\b", self.app)), times, name)

    def test_result_of_the_run(self):
        """'지금 보내기'가 남기는 결과(run.leave_result)의 이름을 그대로 읽고, 까닭마다 할 말이 있는지."""
        source = (ROOT / "paperdigest/run.py").read_text(encoding="utf-8")
        self.assertTrue(run.leave_result)
        for word in ("sent", "found", "problems"):
            self.assertIn(f'"{word}":', source)
            self.assertIn(f"result.{word}", self.app)
        said = set(re.findall(r"^  (\w+): \[say\(", self.app[self.app.index("const TROUBLE"):], re.M))
        self.assertLessEqual({"login", "mail", "search", "key", "scope", "busy", "offline", "slow", "run"}, said)

    def test_promises(self):
        """안심하라고 적은 말(about.js)은 정말이어야 한다: 열쇠마다 할 수 있는 일과 기한, 알람이 쓰는 Google 의 기능. 바뀌면 그 말도 고친다."""
        asked = {name: re.search(rf'name === "{name}"\) return ask\(.*?\);', self.app, re.S)[0] for name in ("key", "alarm")}
        can = {name: (set(re.findall(r'(\w+): "write"', text)), re.search(r'expires_in: "(\w+)"', text)[1]) for name, text in asked.items()}
        self.assertEqual(can, {"key": ({"contents", "secrets", "actions", "workflows"}, "1"), "alarm": ({"actions"}, "none")})
        for e in EDITIONS:
            self.assertEqual(set(re.findall(r"^(?!\s*(?://|\*|/\*)).*?\b([A-Z]\w*App)\.", e.read("tools/morning-alarm.gs"), re.M)), {"ScriptApp", "UrlFetchApp"})        # Gmail, Drive 는 쓰지 않는다
        about = (SETUP / "about.js").read_text(encoding="utf-8")
        sheets = set(re.findall(r"^  (\w+): \{", about[about.index("const SHEETS"):], re.M))
        used = set(re.findall(r'\bsafe: "(\w+)"|\btrust\("(\w+)"\)|\bexplain\(say\([^)]*\), "(\w+)"\)', self.app))
        used = {name for found in used for name in found if name}
        self.assertEqual(sheets, used)

    def test_secrets_are_not_kept(self):
        """열쇠와 앱 비밀번호는 창을 닫으면 사라지는 secret 에만 있고, 이 탭에 적어 두는 답(a)에는 자리가 없다."""
        self.assertNotIn("localStorage", self.app)
        self.assertNotIn("document.cookie", self.app)
        self.assertEqual(re.findall(r"sessionStorage\.setItem\(([^;]*)\);", self.app), ['"paperdigest-setup", JSON.stringify(a)'])
        self.assertNotRegex(self.app, r"\ba\.(key|app|password)\s*=[^=]")
        self.assertEqual(set(re.findall(r"\ba\.alarm\s*=(?!=)\s*([^;,)]+)", self.app)), {'"no"', '"set"'})                # 답에는 달았는지만, 알람의 열쇠는 secret 에
        self.assertNotIn("console.", self.app + self.lib)


@unittest.skipUnless(NODE, "node 가 없음")
class NodeTest(unittest.TestCase):
    def test_blake2b(self):
        sizes = [0, 1, 63, 64, 127, 128, 129, 300]
        ours = node("return data.map((n) => PD.toBase64(PD.blake2b(new Uint8Array(n).map((_, i) => (i * 7) % 256), 24)));", sizes)
        self.assertEqual(ours, [base64.b64encode(hashlib.blake2b(bytes(i * 7 % 256 for i in range(n)), digest_size=24).digest()).decode() for n in sizes])

    def test_sealed_box(self):
        """libsodium 이 잠근 것을 같은 방법으로 열 수 있고, 페이지가 잠근 것은 받는 열쇠로만 열린다."""
        made_by_libsodium = "vglIy+U9VQB0SlmMZaXiuRWkxihyVgM9dKtDa+cFjDwXCaDjIiG5m0zEsXvP9eqbVRtItuP5rRMQTIpC5EEeZL6I1Q=="
        got = node("""const pair = nacl.box.keyPair.fromSecretKey(Uint8Array.from({ length: 32 }, (_, i) => i)), open = (sealed, who) => {
              const b = PD.fromBase64(sealed), nonce = PD.blake2b(Uint8Array.from([...b.slice(0, 32), ...who.publicKey]), 24);
              const m = nacl.box.open(b.slice(32), nonce, b.slice(0, 32), who.secretKey);
              return m && new TextDecoder().decode(m); };
            const mine = PD.seal(data.text, PD.toBase64(pair.publicKey));
            return { theirs: open(data.sealed, pair), mine: open(mine, pair), other: open(mine, nacl.box.keyPair()), again: PD.seal(data.text, PD.toBase64(pair.publicKey)) !== mine };""",
                   {"sealed": made_by_libsodium, "text": "비밀 abcd"})
        self.assertEqual(got, {"theirs": "abcd efgh ijkl mnop", "mine": "비밀 abcd", "other": None, "again": True})

    def test_form_is_filled_like_a_person_would(self):
        for form in ("관심사-빈칸.md", "interests-blank.md"):
            with self.subTest(form=form):
                blank = (FIXTURES / form).read_text(encoding="utf-8")
                got = node("""const text = PD.fillForm(data, { research: "미토파지를 본다.\\n# 둘째 줄", keywords: ["mitophagy", PD.cleanTerm(" (PINK1), ")], authors: ["Richard J. Youle"] });
                              return { text, read: PD.readInterests(text), blank: PD.readInterests(data).blank, none: PD.fillForm(data, {}) };""", blank)
                [p] = interests.parse(got["text"]).profiles
                self.assertEqual([k.terms for k in p.keywords], [["mitophagy"], ["PINK1"]])
                self.assertEqual([a.name for a in p.authors], ["Richard J. Youle"])
                self.assertEqual(p.summary, "미토파지를 본다.\n둘째 줄")
                self.assertTrue(got["read"]["ok"])
                self.assertFalse(got["read"]["blank"])
                self.assertEqual((got["blank"], got["none"]), (True, blank))

    def test_form_for_several_topics(self):
        """연구 주제가 여럿이면 주제마다 테마 하나. 첫 주제의 연구 설명이 다른 주제의 AI 평가 기준에 섞이지 않는다."""
        topics = [{"name": "미토파지", "research": "- 미토파지를 본다.", "keywords": ["mitophagy"], "authors": ["Richard J. Youle"]},
                  {"name": "Lysosome", "research": "", "keywords": ["lysosome", "TFEB"], "authors": []},
                  {"name": "노화", "research": "# 예쁜꼬마선충의\n수명", "keywords": [], "authors": ["Cynthia Kenyon"]}]
        for form in ("관심사-빈칸.md", "interests-blank.md"):
            blank = (FIXTURES / form).read_text(encoding="utf-8")
            for many in (2, 3):
                with self.subTest(form=form, many=many):
                    got = node("const text = PD.fillForm(data.form, { research: 'x', themes: data.themes }); return { text, read: PD.readInterests(text) };", {"form": blank, "themes": topics[:many]})
                    parsed = interests.parse(got["text"])
                    self.assertEqual((parsed.themed, parsed.warnings), (True, []))
                    self.assertEqual([(p.name, p.summary, p.topics, [k.terms for k in p.keywords], [a.name for a in p.authors]) for p in parsed.profiles],
                                     [("미토파지", "미토파지를 본다.", [], [["mitophagy"]], ["Richard J. Youle"]), ("Lysosome", "", ["Lysosome"], [["lysosome"], ["TFEB"]], []),
                                      ("노화", "예쁜꼬마선충의\n수명", [], [], ["Cynthia Kenyon"])][:many])
                    self.assertEqual((got["read"]["ok"], got["read"]["themes"], got["read"]["counts"]["themes"]), (True, [t["name"] for t in topics[:many]], many))
            self.assertEqual(node("return PD.fillForm(data, { keywords: ['a'], themes: [] }) === PD.fillForm(data, { keywords: ['a'], themes: [{ name: 'x' }] });", blank), True)      # 하나면 나누지 않는다

    def test_answer_of_the_ai(self):
        """설명이 앞뒤에 붙은 답에서 파일만 고르고, 프로그램이 읽지 못할 줄은 뺀다."""
        plain = ANSWER[ANSWER.index("# 내"):ANSWER.index("```\n더")]
        for answer in (ANSWER, plain, ANSWER.replace("```", "~~~~")):
            got = node("const text = PD.tidyAnswer(data); return { text, read: PD.readInterests(text) };", answer)
            [p] = interests.parse(got["text"]).profiles
            self.assertEqual([k.terms for k in p.keywords], [["mitophagy", "mitochondrial autophagy"], ["PINK1", "Parkin"], ["OPTN", "NDP52"]])
            self.assertEqual([a.name for a in p.authors], ["Richard J. Youle"])
            self.assertEqual((got["read"]["ok"], got["read"]["counts"]), (True, {"themes": 0, "keywords": 3, "authors": 1}))
            self.assertNotIn("더 고칠 것", got["text"])
        self.assertEqual(node("return PD.tidyAnswer(data);", "키워드를 더 알려 주시면 채워 드릴게요."), "")

    def test_reads_interests_like_the_program(self):
        for path in (INTERESTS, ENGLISH_INTERESTS):
            text = path.read_text(encoding="utf-8")
            read, parsed = node("return PD.readInterests(data);", text), interests.parse(text)
            self.assertEqual(read["counts"], {"themes": 0, "keywords": sum(len(p.keywords) for p in parsed.profiles), "authors": sum(len(p.authors) for p in parsed.profiles)})
            self.assertEqual((read["ok"], read["blank"]), (True, False))
        names = [(kind, n) for kind, all_names in interests._SECTIONS.items() if kind != "queries" for n in all_names]
        got = node("return data.map(([, n]) => { const r = PD.readInterests(`## ${n}\\n- Some Word`); return Object.keys(r).find((k) => k === 'summary' ? r[k] : Array.isArray(r[k]) && k !== 'themes' && r[k].length); });", names)
        self.assertEqual(got, [{"groups": "keywords"}.get(kind, kind) for kind, _ in names])

    def test_most_papers(self):
        """설정 파일에서 최대 논문 수만 바꾸고 나머지는 글자 하나 건드리지 않는다. 그 줄이 하나도 없는 예전 파일이면 손대지 않는다."""
        self.addCleanup(lang.use, lang.current())                       # 영어판 설정을 읽으면 말도 바뀐다
        for e in EDITIONS:
            most = {"daily": 7, "weekly": 0, "monthly": 100, "quarterly": 12, "halfyearly": 0, "yearly": 30}
            text = node("return PD.setMost(data.text, data.none);", {"text": e.read("config.toml"), "none": dict.fromkeys(most, 0)})
            self.assertEqual(node("return [PD.readMost(data.text), PD.readMost(PD.setMost(data.text, data.most))];", {"text": text, "most": most}), [dict.fromkeys(most, 0), most])
            got = node("const text = PD.setMost(data.text, data.most); return [text, PD.setMost(text, data.most), PD.setMost(text, data.none)];", {"text": text, "most": most, "none": dict.fromkeys(most, 0)})
            cfg = config.parse(got[0])
            self.assertEqual({kind: cfg.period(kind).max_papers for kind in most}, most)
            self.assertEqual(got[1:], [got[0], text])                                    # 다시 적어도 그대로, 0 으로 되돌리면 처음 파일
            before, after = text.splitlines(), got[0].splitlines()
            changed = [(a, b) for a, b in zip(before, after, strict=True) if a != b]
            self.assertEqual([(a.split("=")[0], a.index("#"), a[a.index("#"):]) for a, _ in changed], [(b.split("=")[0], b.index("#"), b[b.index("#"):]) for _, b in changed])       # 설명은 제자리
            self.assertEqual(len(changed), 4)
            # 반기와 연간이 생기기 전에 만든 저장소: 파일에 있는 메일만 보여 주고 바꾼다
            old = re.sub(r"(?ms)^\[halfyearly\].*?(?=^\[review\])", "", text)
            read, new = node("return [PD.readMost(data.text), PD.setMost(data.text, data.most)];", {"text": old, "most": most})
            self.assertEqual((list(read), config.parse(new).quarterly.max_papers, "yearly" in new), (["daily", "weekly", "monthly", "quarterly"], 12, False))
        odd = '[daily]\r\nmax_papers="15"\r\n[weekly]\r\n  max_papers = 5 # 다섯\r\n[review]\r\nmax_papers = 9\r\n'
        self.assertEqual(node('return PD.setMost(data, { daily: 8, weekly: 100 });', odd),
                         '[daily]\r\nmax_papers=8\r\n[weekly]\r\n  max_papers = 100 # 다섯\r\n[review]\r\nmax_papers = 9\r\n')
        self.assertEqual(node("return [PD.setMost(data, PD.SUGGESTED), PD.readMost(data)];", re.sub(r"(?m)^max_papers.*\n", "", EDITIONS[0].read("config.toml"))), [None, None])

    def test_mail_time(self):
        """받는 시각을 바꾼 설정 파일을 프로그램이 그 시각으로 읽고, 나머지는 글자 하나 바뀌지 않는다."""
        self.addCleanup(lang.use, lang.current())                       # 영어판 설정을 읽으면 말도 바뀐다
        hours = [f"{h:02}:00" for h in range(5, 22)]
        for e in EDITIONS:
            text = node("return PD.setTime(data, '07:00');", e.read("config.toml"))              # 사람마다 다른 시각에서 시작해도
            for hour, (new, read, back) in zip(hours, node("return data.hours.map((h) => { const x = PD.setTime(data.text, h); return [x, PD.readTime(x), PD.setTime(x, '07:00')]; });", {"text": text, "hours": hours}), strict=True):
                with self.subTest(lang=e.side, hour=hour):
                    self.assertEqual((read, back), (hour, text))
                    self.assertEqual(config.parse(new).send_time.strftime("%H:%M"), hour)
                    self.assertGreater(tomllib.loads(new)["review"]["wait_until"], hour)         # 예전에 본떠 간 프로그램은 이것이 아니면 멈춘다
                    changed = [(a.split("=")[0].strip(), a[a.index("#"):] == b[b.index("#"):]) for a, b in zip(text.splitlines(), new.splitlines(), strict=True) if a != b]
                    self.assertEqual(changed, [(name, True) for name in (["send_time"] if hour != "07:00" else []) + (["wait_until"] if hour >= "18" else [])])       # 설명은 그대로
        read = ['send_time = "9:30"', "send_time='21:05' # 밤", 'send_time = "6시 45분"', '# send_time = "08:00"', '[daily]\nsend_time = "08:00"', ""]
        self.assertEqual(node("return data.map(PD.readTime);", read), ["09:30", "21:05", "06:45", "07:00", "07:00", "07:00"])
        bare = node("return data.map((x) => PD.setTime(x, '20:00'));", ["", "# 설정\n\n[daily]\nenabled = true\n", 'language = "en"\n[review]\nwait_until = "12:00"\n'])
        for text in bare:                                                                      # 줄이 없는 파일에도
            self.assertEqual(config.parse(text).send_time.hour, 20, text)

    def test_clock(self):
        """고른 시각과 그 몇 분 전을 읽는 말. 알람은 프로그램이 기다려 주는 만큼만 먼저 울린다."""
        korean, english = (node(f"PD.english = {flag}; return data.map(([time, early]) => PD.clock(time, early).words.replace(/\\u00a0/g, ' '));", [["07:00", 0], ["12:00", 0], ["12:00", 30], ["20:00", 103], ["00:10", 15]])
                           for flag in ("false", "true"))
        self.assertEqual(korean, ["오전 7시", "낮 12시", "오전 11시 30분", "오후 6시 17분", "오후 11시 55분"])
        self.assertEqual(english, ["7 AM", "noon", "11:30 AM", "6:17 PM", "11:55 PM"])
        for hour in range(5, 22):
            ring, about = node("return PD.ring(data);", f"{hour:02}:00"), dt.timedelta(minutes=15)                # Apps Script 는 정한 시각의 앞뒤 15분 안에 울린다
            before = dt.timedelta(hours=hour) - dt.timedelta(hours=ring["MORNING_HOUR"], minutes=ring["MORNING_MINUTE"])
            self.assertLessEqual(about, before)
            self.assertLessEqual(before + about, run.MAX_WAIT)

    def test_version_line(self):
        """페이지 맨 아래의 버전과 연락처는 메일의 것과 같은 말이다."""
        self.addCleanup(lang.use, lang.current())
        files = [str(SETUP / name) for name in ("lib.js", "map.js", "about.js")]
        for language in ("ko", "en"):
            line = node("""globalThis.window = globalThis;
                globalThis.document = { documentElement: { lang: data.language, dataset: { template: "a/b" } } };
                for (const name of data.files) { delete require.cache[require.resolve(name)]; require(name); }
                return globalThis.PD.made(data);""", {"language": language, "files": files, "version": version.VERSION, "contact": version.CONTACT})
            lang.use(language)
            self.assertEqual(re.sub(r"<[^>]+>", "", line), render.made_by())
            self.assertIn(f'href="mailto:{version.CONTACT}?', line)

    def drawn(self, script, language="ko"):
        """전체 구조 그림(map.js)을 읽은 node 에서 script 의 결과. 문서는 표시를 옮기는 데 필요한 만큼만 흉내 낸다. see(그림) 은 표시와 글, 몇 번 그렸는지."""
        return node("""globalThis.window = globalThis;
            const part = ([, names, n, inside]) => { const marks = new Set(), em = inside.includes("<em>") ? { textContent: "" } : null, here = {};
              return { dataset: { part: n }, name: /at-(\\w+)/.exec(names)[1], marks, em, here, classList: { toggle: (mark, on) => on ? marks.add(mark) : marks.delete(mark) }, setAttribute: (k, v) => { here[k] = v; }, removeAttribute: (k) => { delete here[k]; }, querySelector: () => em }; };
            globalThis.document = { documentElement: { lang: data.language, dataset: {} }, createElement: () => ({ dataset: {}, times: 0, set innerHTML(html) { this.html = html; this.times++; this.parts = [...html.matchAll(/<li class="([^"]*)" data-part="(\\d)">(.*?)<\\/li>/gs)].map(part); }, querySelectorAll() { return this.parts; }, querySelector: () => ({ addEventListener() {} }) }) };
            for (const name of data.files) { delete require.cache[require.resolve(name)]; require(name); }
            const map = globalThis.PD.map, see = (box) => ({ state: box.dataset.state, times: box.times, parts: box.parts.map((p) => [p.name, [...p.marks].sort().join(" "), p.here["aria-current"] || "", p.em?.textContent]) });
            """ + script, {"language": language, "files": [str(SETUP / name) for name in ("lib.js", "map.js")]})

    def test_marks_on_the_drawing(self):
        """끝난 곳부터 차례로 켜지고 지금 하는 곳은 하나다. 꼭 하는 넷이 끝나야 다 이어진 것이고, 그림은 한 번만 그린다."""
        first, almost, extra, again, strip, opened = self.drawn("""const big = map.big(), mini = map.mini(() => {}), out = [];
            for (const [now, far] of [[1, 1], [3, 3], [4, 4], [0, 6]]) { map.show(now, (n) => n < far, ["mitophagy", "me/PaperDigest", "bot", "7시", "6시 45분", "Claude"]); out.push(see(big)); }
            return [...out, see(mini), see(map.whole())];""")
        names = ["interests", "github", "gmail", "inbox", "alarm", "ai"]
        self.assertEqual((first["state"], first["parts"]), ("before", [["interests", "done", "", "mitophagy"], ["github", "now", "step", "설정 약 3분"], ["gmail", "", "", "설정 약 3분"],
                                                                      ["inbox", "", "", "설정 약 5분"], ["alarm", "", "", "설정 약 5분"], ["ai", "", "", "설정 약 10분"]]))
        self.assertEqual((almost["state"], [mark for _, mark, *_ in almost["parts"]]), ("before", ["done"] * 3 + ["now", "", ""]))
        self.assertEqual((extra["state"], [mark for _, mark, *_ in extra["parts"]]), ("after", ["done"] * 4 + ["now", ""]))
        self.assertEqual(again["parts"][0], ["interests", "done now", "step", "mitophagy"])                  # 고치러 다시 온 곳에는 지금 값이 보인다
        self.assertEqual([(box["state"], [name for name, *_ in box["parts"]], [mark for _, mark, *_ in box["parts"]]) for box in (strip, opened)], [("after", names, ["done now"] + ["done"] * 5)] * 2)
        self.assertEqual([box["times"] for box in (first, almost, extra, again, strip, opened)], [1] * 6)

    def test_order_of_the_drawing(self):
        """꼭 하는 넷에만 번호가 있고, 고르는 둘은 '선택' 아래에 따로 있다. 첫 화면은 내가 한 번 하는 일과 저절로 되는 일을 나눈다."""
        for language, once, daily, optional in (("ko", "처음 한 번", "그다음은 날마다 저절로", "(선택)"), ("en", "Once, at the start", "Then every day, by itself", "(optional)")):
            with self.subTest(lang=language):
                plain, whole = self.drawn("return [map.plain(), map.whole().html];", language)
                order = rf"({re.escape(once)}|{re.escape(daily)}|{re.escape(optional)}|(?<=part at-)\w+)"
                self.assertEqual(re.findall(order, plain), [once, "interests", daily, "github", "gmail", "inbox", optional, "alarm", "ai"])
                self.assertEqual(re.findall(rf'({re.escape(optional)}|(?<=class="no">)\d|(?<=part at-)\w+)', whole), ["interests", "1", "github", "2", "gmail", "3", "inbox", "4", optional, "alarm", "ai"])

    def test_changes_interests_like_the_program(self):
        """설정 바꾸기에서 낱말과 연구자를 더하고 뺀 관심사는, 메일 창구(edit.py)가 고친 것과 글자 하나 다르지 않다."""
        themed = "# 내 관심사\n\n## 연구 요약\n예쁜꼬마선충을 연구한다.\n\n# 테마: 노화\n\n## 키워드\n- lifespan\n- daf-2, insulin signaling\n\n## 주목 저자\n> 이름을 적습니다\n- \n\n# 테마: 신경 퇴행\n<!--\n## 키워드\n- 예시\n-->\n## 키워드\n* tau (함께: neuron)\n"
        texts = [p.read_text(encoding="utf-8") for p in (INTERESTS, ENGLISH_INTERESTS, *(FIXTURES / name for name in ("관심사-빈칸.md", "interests-blank.md")))] + [themed, themed.rstrip("\n")]
        new = {"keywords": ["zyxin, zyx-1", "새 낱말 (함께: neuron)"], "authors": ["Zyx Q. Newperson"]}
        for text in texts:
            regions = node("return PD.listsOf(data);", text)
            lists = {name: got for name, got in InterestsDoc(text).overview() if name or got.get("keywords") or got.get("authors") or len(regions) == 1}
            self.assertEqual({r["name"]: (r["keywords"], r["authors"]) for r in regions}, {name: (got.get("keywords", []), got.get("authors", [])) for name, got in lists.items()})
            for region in regions:
                for kind, add in new.items():
                    for drop in ([], region[kind][:1], region[kind][-1:], region[kind]):
                        for adds in (add, []):
                            doc, theme = InterestsDoc(text), region["name"] or ("공통" if len(regions) > 1 else None)
                            doc.add(kind, adds, theme)
                            doc.remove(drop, kind, theme)
                            got = node("return PD.changeList(data.text, data.name, data.kind, data.add, data.drop);", {"text": text, "name": region["name"], "kind": kind, "add": adds, "drop": drop})
                            self.assertEqual(got, doc.text, (region["name"], kind, adds, drop))
        self.assertEqual(node("return PD.changeList(data, '없는 테마', 'keywords', ['x'], []);", themed), themed)                 # 그사이 사라진 테마

    THEMED = "# 내 관심사\n\n## 제외어\n- cancer\n\n# 테마: 노화\n\n## 키워드\n- lifespan\n\n\n# Theme: 'C. elegans' ##\n\n## 키워드\n- tau\n\n## 받을 메일\n- 주간\n"

    def test_adds_a_topic(self):
        """주제를 더해도 이제까지의 관심사는 이름만 붙고 그대로 남는다. 새 주제의 낱말과 섞이지 않는다."""
        new = {"first": "지금 연구", "name": "리소좀", "research": "리소좀을 본다.", "keywords": ["lysosome", "TFEB (함께: lysosome)"], "authors": []}
        texts = [p.read_text(encoding="utf-8") for p in (INTERESTS, ENGLISH_INTERESTS)] + [self.THEMED, self.THEMED.rstrip("\n") + "\n\n\n", "## 메모\n- 읽지 않음\n\n## Keywords\n- a, b\n\n## Mails\n- weekly"]
        bare = lambda p: {**vars(p), "name": "", **{kind: [{**vars(x), "line": 0} for x in getattr(p, kind)] for kind in ("keywords", "authors", "exclude")}}
        for text in texts:
            before, got = interests.parse(text), node("return PD.addTheme(data.text, data);", {"text": text, **new})
            after = interests.parse(got)
            self.assertEqual([p.name for p in after.profiles], ([p.name for p in before.profiles] if before.themed else ["지금 연구"]) + ["리소좀"])
            self.assertEqual([bare(p) for p in after.profiles[:-1]], [bare(p) for p in before.profiles])
            added = after.profiles[-1]
            common = ["cancer"] if before.themed else []
            self.assertEqual((added.summary, added.topics, [k.terms for k in added.keywords], added.keywords[1].context, added.authors, [t for x in added.exclude for t in x.terms], added.mails),
                             ("리소좀을 본다.", [], [["lysosome"], ["TFEB"]], ["lysosome"], [], common, set(interests.MAIL_KINDS)))
            self.assertTrue(got.endswith("\n") and not got.endswith("\n\n"))
            doc = InterestsDoc(got)                                      # 새 주제도 메일로 고칠 수 있다
            doc.add("authors", ["Zyx Q. Newperson"], "리소좀")
            self.assertEqual([a.name for a in interests.parse(doc.text).profiles[-1].authors], ["Zyx Q. Newperson"])

    def test_renames_and_removes_topics(self):
        change = lambda text, names: node("return PD.changeThemes(data.text, data.names);", {"text": text, "names": names})
        self.assertEqual(node("return PD.listsOf(data).map((r) => r.name);", self.THEMED), ["노화", "C. elegans"])
        self.assertEqual(change(self.THEMED, {}), self.THEMED)
        self.assertEqual(change(self.THEMED, {"노화": "수명", "C. elegans": "C. elegans"}), self.THEMED.replace("# 테마: 노화", "# 테마: 수명"))
        both = interests.parse(change(self.THEMED, {"노화": "C. elegans", "C. elegans": "노화"}))               # 서로 바꿔도 된다
        self.assertEqual([(p.name, [k.terms for k in p.keywords]) for p in both.profiles], [("C. elegans", [["lifespan"]]), ("노화", [["tau"]])])
        for gone, left, word in (("노화", "C. elegans", "tau"), ("C. elegans", "노화", "lifespan")):
            [p] = interests.parse(change(self.THEMED, {gone: None})).profiles
            self.assertEqual((p.name, [k.terms for k in p.keywords], [x.terms for x in p.exclude]), (left, [[word]], [["cancer"]]))

    def test_names_of_topics(self):
        """프로그램이 받지 않을 이름은 페이지가 먼저 알려 준다."""
        for names in (["노화", "리소좀"], ["노화", "노 화"], ["PINK1", "pink-1"], ["노화", "``"], ["C++", "C"], ["노화", "' '"]):
            with self.subTest(names=names):
                text = "".join(f"# 테마: {n}\n## 키워드\n- word\n" for n in names)
                try:
                    fine = bool(interests.parse(text))
                except interests.InterestsError:
                    fine = False
                got = node("return [PD.wrongName(data.names.map(PD.cleanName)), PD.readInterests(data.text).ok];", {"names": names, "text": text})
                self.assertEqual(got[1], fine)
                if not fine:
                    self.assertIsNotNone(got[0])
        self.assertEqual(node("return data.map((n) => PD.wrongName(['노화', n])?.why);", [*COMMON_WORDS, "노 화", "", " . "]), ["all"] * len(COMMON_WORDS) + ["same", "empty", "empty"])
        self.assertIsNone(node("return PD.wrongName(['노화', 'C. elegans', 'C++']);"))
        for name in ('# "미토 `파지`" ', "'Parkinson's'", "<!-- a", "piRNA 경로 ##"):
            clean = node("return PD.cleanName(data);", name)
            [p] = interests.parse(f"# 테마: {clean}\n## 키워드\n- word\n").profiles
            self.assertEqual(p.name, clean)

    def test_searches_like_the_program(self):
        terms = ["mitophagy", "PINK1", "C. elegans", "autophag*", "stress granule*", 'the "P body"', "kinesis", "α-synuclein"]
        self.assertEqual(node("return data.map(PD.clause);", terms), [europepmc.text_clause(t) for t in terms])
        url = node("return PD.recentUrl('mitophagy', new Date('2026-12-29T03:00:00Z'));")
        query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["query"][0]
        self.assertEqual(query, europepmc.window_query([europepmc.text_clause("mitophagy")], dt.date(2026, 12, 22), dt.date(2026, 12, 29)))

    def test_errors_do_not_tell_the_key(self):
        """열쇠는 api.github.com 에 보내는 머리글에만 들어가고, 오류에는 까닭의 이름만 남는다."""
        got = node("""const seen = [], out = {};
            for (const [status, message] of [[401, "Bad"], [403, "Resource not accessible"], [403, "API rate limit exceeded"], [404, "Not Found"], [429, ""], [502, ""], [422, "x"]]) {
              const call = PD.github("github_pat_SECRET", async (url, options) => { seen.push([url, options]); return { ok: false, status, json: async () => ({ message }) }; });
              await call("PUT", "/repos/me/x", { a: 1 }).catch((e) => { out[`${status} ${message}`] = [e.code, `${e} ${JSON.stringify(e)} ${e.message}`]; });
            }
            await PD.github("github_pat_SECRET", async () => { throw new TypeError("github_pat_SECRET"); })("GET", "/user").catch((e) => { out.gone = [e.code, `${e} ${e.stack}`]; });
            return { out, hosts: seen.map(([url]) => new URL(url).host), keys: seen.filter(([url, o]) => url.includes("SECRET") || (o.body || "").includes("SECRET")).length, auth: seen[0][1].headers.Authorization };""")
        self.assertEqual({k: v[0] for k, v in got["out"].items()}, {"401 Bad": "key", "403 Resource not accessible": "scope", "403 API rate limit exceeded": "busy",
                         "404 Not Found": "scope", "429 ": "busy", "502 ": "busy", "422 x": "other", "gone": "offline"})
        self.assertNotIn("SECRET", "".join(v[1] for v in got["out"].values()))
        self.assertEqual((set(got["hosts"]), got["keys"], got["auth"]), ({"api.github.com"}, 0, "Bearer github_pat_SECRET"))

    def test_first_mail(self):
        """저장소 찾기 → 실행 → 결과 읽기. 이름을 바꿔 만든 저장소도 찾고, 꺼져 있으면 켜고, 실행 번호를 안 주는 GitHub 에서도 된다."""
        got = node("""const log = [], file = (o) => ({ sha: "1", content: PD.toBase64(new TextEncoder().encode(typeof o === "string" ? o : JSON.stringify(o))) });
            let runs = [{ id: 1 }], state = "disabled_manually", asked = 0;
            const lost = () => { throw new PD.Trouble("scope", 404); };
            const call = async (method, path, body) => {
              log.push(`${method} ${path}`);
              if (path === "/user") return { login: "me" };
              if (path.startsWith("/user/repos")) return [{ full_name: "me/notes" }, { full_name: "me/papers" }];
              if (path === "/repos/me/papers") return { full_name: "me/papers", default_branch: "main", private: true };
              if (!path.startsWith("/repos/me/papers/")) return lost();
              if (path.endsWith("/enable")) { state = "active"; return null; }
              if (path.endsWith("/dispatches")) { runs = [{ id: 7 }, ...runs]; log.push(JSON.stringify(body)); return null; }
              if (path.includes("/runs?")) return { workflow_runs: runs };
              if (path.includes("/workflows/")) return { state };
              if (path.includes("/runs/7")) return { status: "in_progress", conclusion: null };
              if (path.endsWith("/state.json?ref=data")) return ++asked < 3 ? file({ last: { run: "1", sent: 9 } }) : file({ last: { run: "7", sent: 1, found: 4, problems: [] } });
              return {};
            };
            const now = async () => {}, repo = await PD.findRepo(call), run = await PD.startRun(call, repo, "지금 보내기", now);
            const ended = (conclusion) => PD.watchRun(async (m, path) => (path.includes("/runs/") ? { status: "completed", conclusion } : lost()), "me/papers", 7, now);
            return { repo, run, result: await PD.watchRun(call, repo.full, run, now), enabled: log.some((l) => l.endsWith("/enable")), asked: log.filter((l) => l.startsWith("{")),
                     good: await ended("success"), bad: await ended("failure"), pushed: await ended("cancelled"),
                     none: await PD.findRepo(async (m, path) => (path === "/user" ? { login: "me" } : path.startsWith("/user/repos") ? [] : lost())).catch((e) => e.code) };""")
        self.assertEqual(got["repo"], {"login": "me", "full": "me/papers", "branch": "main", "open": False})
        self.assertEqual((got["run"], got["enabled"]), (7, True))
        self.assertEqual(json.loads(got["asked"][0]), {"ref": "main", "inputs": {"action": "지금 보내기"}, "return_run_details": True})
        self.assertEqual(got["result"], {"run": "7", "sent": 1, "found": 4, "problems": []})
        self.assertEqual((got["good"], got["bad"], got["none"]), ({"problems": []}, {"problems": ["run"]}, "scope"))
        self.assertEqual(got["pushed"], {"problems": ["cancelled"]})                # 알람이 깨운 실행에 밀려난 것은 고장이 아니다

    def test_look_like_a_stranger(self):
        """맨 아래의 말을 하기 전에, 열쇠 없이 저장소가 열리는지 본다. 알 수 없으면(연결 안 됨, 너무 자주 물음) 그렇다고 한다."""
        got = node("""const asked = [], look = (status) => PD.isOpen("me/papers", async (url, options) => { asked.push([url, options.headers]); if (!status) throw new TypeError("offline"); return { ok: status === 200, status }; });
            return { seen: [await look(200), await look(404), await look(403), await look(0)], asked: asked[0] };""")
        self.assertEqual(got, {"seen": [True, False, None, None], "asked": ["https://api.github.com/repos/me/papers", None]})

    def test_alarm_script(self):
        """칸을 채운 알람 글을 가짜 Google Apps Script 에서 실행해 본다: 매일 한 번 울리게 맞추고, 지금 한 번 깨운다."""
        for e in EDITIONS:
            for zone, time in (("", "07:00"), ("Europe/London", "20:00")):
                with self.subTest(lang=e.side, zone=zone):
                    got = node("""const text = PD.fillAlarm(data.script, { REPO: "me/papers", TOKEN: "github_pat_ALARM", TIMEZONE: data.zone }, data.time);
                        const run = (status) => {
                          const triggers = ["old"], sent = [], chain = (t) => new Proxy({}, { get: (_, name) => (value) => { if (name === "create") triggers.push(t); else t[name] = value ?? true; return chain(t); } });
                          const google = {
                            ScriptApp: { getProjectTriggers: () => [...triggers], deleteTrigger: (t) => triggers.splice(triggers.indexOf(t), 1), newTrigger: (name) => chain({ name }) },
                            UrlFetchApp: { fetch: (url, options) => { sent.push({ url, ...options }); return { getResponseCode: () => status, getContentText: () => '{"message":"Bad credentials"}' }; } } };
                          let error = "";
                          try { require("vm").runInNewContext(`${text}\nmyFunction();`, google); } catch (x) { error = x.message; }
                          return { triggers, sent, error };
                        };
                        return { ok: run(204), bad: run(401) };""", {"script": e.read("tools/morning-alarm.gs"), "zone": zone, "time": time})
                    rings = dt.datetime.combine(dt.date(2026, 1, 1), dt.time.fromisoformat(time)) - dt.timedelta(minutes=15)
                    [trigger], [sent] = got["ok"]["triggers"], got["ok"]["sent"]         # 전에 맞춘 알람은 지우고 하나만
                    self.assertEqual(trigger, {"name": "morning", "timeBased": True, "atHour": rings.hour, "nearMinute": rings.minute, "everyDays": 1,
                                               "inTimezone": zone or ("Asia/Seoul", "America/New_York")[e.side]})
                    self.assertEqual((sent["url"], sent["method"]), (f"https://api.github.com/repos/me/papers/actions/workflows/{config.WORKFLOW}/dispatches", "post"))
                    self.assertEqual((sent["headers"]["Authorization"], json.loads(sent["payload"])), ("Bearer github_pat_ALARM", {"ref": "main", "inputs": {"action": wake.ACTIONS["auto"][e.side]}}))
                    self.assertEqual(got["ok"]["error"], "")
                    self.assertIn("401", got["bad"]["error"])
                    self.assertNotIn("github_pat", got["bad"]["error"])

    def test_alarm_key(self):
        """알람용 열쇠: 깨울 수 있는지를 아무것도 바꾸지 않고 확인하고, 손으로 설치한 사람의 저장소는 열쇠로 찾는다."""
        got = node("""const log = [], opens = (full, status = 404) => async (method, path) => {
              log.push(`${method} ${path}`);
              if (path === "/user") return { login: "me" };
              if (path.startsWith("/user/repos")) return [{ full_name: "me/PaperDigest" }, { full_name: "me/notes" }, { full_name: "me/papers" }];
              if (path.startsWith(`/repos/${full}/actions/workflows/`)) return path.includes("/runs?") ? { workflow_runs: [{ id: 5 }, { id: 3 }] } : null;
              throw new PD.Trouble(status === 422 ? "other" : "scope", status);
            }, code = (e) => e.code;
            return { known: await PD.findAlarmRepo(opens("me/papers"), "me/papers"), found: await PD.findAlarmRepo(opens("me/papers"), ""), wrong: await PD.findAlarmRepo(opens("me/papers"), "me/other").catch(code),
                     none: await PD.findAlarmRepo(opens("you/papers"), "").catch(code), odd: await PD.findAlarmRepo(opens("", 422), "me/papers"), runs: await PD.startedRuns(opens("me/papers"), "me/papers"), log };""")
        self.assertEqual({k: got[k] for k in ("known", "found", "wrong", "none", "odd", "runs")},
                         {"known": "me/papers", "found": "me/papers", "wrong": "scope", "none": "scope", "odd": "me/papers", "runs": [5, 3]})
        self.assertEqual({line.split()[0] + " " + line.rsplit("/", 1)[1].split("?")[0] for line in got["log"]}, {"GET user", "GET repos", "PUT enable", "GET runs"})


if __name__ == "__main__":
    unittest.main()
