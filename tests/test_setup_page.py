"""클릭하며 설치하는 페이지(docs/index.html, docs/setup/): 비밀값을 제대로 잠그는지, 프로그램과 같은 이름과 규칙을 쓰는지, 두 말이 모두 있는지.

페이지의 계산(lib.js)은 node 로 돌려 파이썬과 견준다. node 가 없는 컴퓨터에서는 그 시험만 건너뛴다.
화면을 눈으로 보려면 python3 tests/preview.py 가 만드는 preview/setup.html 을 Chrome 이나 Edge 로 연다.
"""

import base64
import datetime as dt
import hashlib
import json
import re
import shutil
import subprocess
import unittest
import urllib.parse

from paperdigest import config, europepmc, interests, mailer, periods, run, wake
from paperdigest.store import DATA_BRANCH

from helpers import FIXTURES, HANGUL, INTERESTS, ROOT, ENGLISH_INTERESTS
from preview import setup_page
from test_docs import EDITIONS, PAGE

SETUP = ROOT / "docs/setup"
OURS = ("lib.js", "map.js", "scenes.js", "app.js")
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

    def test_one_file(self):
        """열어 보라고 건네는 파일 하나(preview/setup.html): 빠진 조각이 없고, 안에 넣은 코드만 돌고, 연결할 수 있는 곳은 올려 둔 페이지와 같다."""
        for e, html in self.shells():
            one = setup_page(html, [e.path(PAGE).parent, ROOT / "docs"])
            rules = dict(r.strip().split(" ", 1) for r in re.search(r'Content-Security-Policy" content="([^"]+)"', one)[1].split(";"))
            for tag in ("script", "style"):
                inside = re.findall(rf"<{tag}>(.*?)</{tag}>", one, re.S)
                self.assertEqual(rules[f"{tag}-src"].split(), [f"'sha256-{base64.b64encode(hashlib.sha256(s.encode()).digest()).decode()}'" for s in inside])
            self.assertEqual((len(re.findall("<script>", one)), rules["default-src"], rules["connect-src"]), (6, "'none'", "https://api.github.com https://www.ebi.ac.uk"))
            self.assertEqual(re.findall(r'(?:src|href)=\\?"(?!data:|https:)[^"]+"|url\((?!["\']?data:)[^)]*\)', one), [])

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
        reads = {"lib.js": r"const SECTIONS = \{.*?\n\};|const (HEADING|CONDITION).*?\n|\^\(함께\|with\)\$",      # 관심사를 읽는 규칙은 두 말을 모두 알아듣는다
                 "app.js": r"const PARTICLE = .*?\n"}                                                       # 줄을 바꿀 곳을 고르는 한국어 조사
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
        names = re.findall(r'\["(\w+)", say\("(\S+?)", "(\S+?)"\), say\(', self.app[self.app.index("const MAILS ="):].split("\n")[0])
        self.assertEqual(names, [(kind, *periods.KIND_NAMES[kind]) for kind in config.SUGGESTED])
        for e in EDITIONS:
            lines = re.findall(r"^(?:\[(\w+)\]|(max_papers) = 0 +#)", e.read("config.toml"), re.M)
            self.assertEqual([lines[i - 1][0] for i, (_, name) in enumerate(lines) if name], list(config.SUGGESTED))

    def test_secrets(self):
        names = {"SMTP_USER", "SMTP_PASSWORD", "DIGEST_TO"}
        self.assertEqual(set(mailer.Secrets("", "", []).missing()), names)
        for name in names:
            self.assertEqual(len(re.findall(rf"\b{name}\b", self.app)), 2, name)       # 자동으로 넣을 때와 직접 넣을 때

    def test_result_of_the_run(self):
        """'지금 보내기'가 남기는 결과(run.leave_result)의 이름을 그대로 읽고, 까닭마다 할 말이 있는지."""
        source = (ROOT / "paperdigest/run.py").read_text(encoding="utf-8")
        self.assertTrue(run.leave_result)
        for word in ("sent", "found", "problems"):
            self.assertIn(f'"{word}":', source)
            self.assertIn(f"result.{word}", self.app)
        said = set(re.findall(r"^  (\w+): \[say\(", self.app[self.app.index("const TROUBLE"):], re.M))
        self.assertLessEqual({"login", "mail", "search", "key", "scope", "busy", "offline", "slow", "run"}, said)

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

    def test_answer_of_the_ai(self):
        """설명이 앞뒤에 붙은 답에서 파일만 고르고, 프로그램이 읽지 못할 줄은 뺀다."""
        plain = ANSWER[ANSWER.index("# 내"):ANSWER.index("```\n더")]
        for answer in (ANSWER, plain, ANSWER.replace("```", "~~~~")):
            got = node("const text = PD.tidyAnswer(data); return { text, read: PD.readInterests(text) };", answer)
            [p] = interests.parse(got["text"]).profiles
            self.assertEqual([k.terms for k in p.keywords], [["mitophagy", "mitochondrial autophagy"], ["PINK1", "Parkin"], ["OPTN", "NDP52"]])
            self.assertEqual([a.name for a in p.authors], ["Richard J. Youle"])
            self.assertEqual((got["read"]["ok"], got["read"]["counts"]), (True, {"keywords": 3, "authors": 1}))
            self.assertNotIn("더 고칠 것", got["text"])
        self.assertEqual(node("return PD.tidyAnswer(data);", "키워드를 더 알려 주시면 채워 드릴게요."), "")

    def test_reads_interests_like_the_program(self):
        for path in (INTERESTS, ENGLISH_INTERESTS):
            text = path.read_text(encoding="utf-8")
            read, parsed = node("return PD.readInterests(data);", text), interests.parse(text)
            self.assertEqual(read["counts"], {"keywords": sum(len(p.keywords) for p in parsed.profiles), "authors": sum(len(p.authors) for p in parsed.profiles)})
            self.assertEqual((read["ok"], read["blank"]), (True, False))
        names = [(kind, n) for kind, all_names in interests._SECTIONS.items() if kind != "queries" for n in all_names]
        got = node("return data.map(([, n]) => { const r = PD.readInterests(`## ${n}\\n- Some Word`); return Object.keys(r).find((k) => k === 'summary' ? r[k] : Array.isArray(r[k]) && k !== 'themes' && r[k].length); });", names)
        self.assertEqual(got, [{"groups": "keywords"}.get(kind, kind) for kind, _ in names])

    def test_most_papers(self):
        """설정 파일에서 최대 논문 수만 바꾸고 나머지는 글자 하나 건드리지 않는다. 그 줄이 없는 예전 파일이면 손대지 않는다."""
        for e in EDITIONS:
            text, most = e.read("config.toml"), {"daily": 7, "weekly": 0, "monthly": 100, "quarterly": 12}
            got = node("const text = PD.setMost(data.text, data.most); return [text, PD.setMost(text, data.most), PD.setMost(data.text, { ...data.most, daily: 0, monthly: 0, quarterly: 0 })];", {"text": text, "most": most})
            cfg = config.parse(got[0])
            self.assertEqual({kind: cfg.period(kind).max_papers for kind in most}, most)
            self.assertEqual(got[1:], [got[0], text])                                    # 다시 적어도 그대로, 0 으로 되돌리면 처음 파일
            before, after = text.splitlines(), got[0].splitlines()
            changed = [(a, b) for a, b in zip(before, after, strict=True) if a != b]
            self.assertEqual([(a.split("=")[0], a.index("#"), a[a.index("#"):]) for a, _ in changed], [(b.split("=")[0], b.index("#"), b[b.index("#"):]) for _, b in changed])       # 설명은 제자리
            self.assertEqual(len(changed), 3)
        odd = '[daily]\r\nmax_papers="15"\r\n[weekly]\r\n  max_papers = 5 # 다섯\r\n[review]\r\nmax_papers = 9\r\n'
        self.assertEqual(node('return PD.setMost(data, { daily: 8, weekly: 100 });', odd),
                         '[daily]\r\nmax_papers=8\r\n[weekly]\r\n  max_papers = 100 # 다섯\r\n[review]\r\nmax_papers = 9\r\n')
        self.assertIsNone(node("return PD.setMost(data, PD.SUGGESTED);", re.sub(r"(?m)^max_papers.*\n", "", EDITIONS[0].read("config.toml"), count=1)))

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

    def test_alarm_script(self):
        """칸을 채운 알람 글을 가짜 Google Apps Script 에서 실행해 본다: 매일 한 번 울리게 맞추고, 지금 한 번 깨운다."""
        for e in EDITIONS:
            for zone in ("", "Europe/London"):
                with self.subTest(lang=e.side, zone=zone):
                    got = node("""const text = PD.fillAlarm(data.script, { REPO: "me/papers", TOKEN: "github_pat_ALARM", TIMEZONE: data.zone });
                        const run = (status) => {
                          const triggers = ["old"], sent = [], chain = (t) => new Proxy({}, { get: (_, name) => (value) => { if (name === "create") triggers.push(t); else t[name] = value ?? true; return chain(t); } });
                          const google = {
                            ScriptApp: { getProjectTriggers: () => [...triggers], deleteTrigger: (t) => triggers.splice(triggers.indexOf(t), 1), newTrigger: (name) => chain({ name }) },
                            UrlFetchApp: { fetch: (url, options) => { sent.push({ url, ...options }); return { getResponseCode: () => status, getContentText: () => '{"message":"Bad credentials"}' }; } } };
                          let error = "";
                          try { require("vm").runInNewContext(`${text}\nmyFunction();`, google); } catch (x) { error = x.message; }
                          return { triggers, sent, error };
                        };
                        return { ok: run(204), bad: run(401) };""", {"script": e.read("tools/morning-alarm.gs"), "zone": zone})
                    rings = dt.datetime.combine(dt.date(2026, 1, 1), config.Config().send_time) - dt.timedelta(minutes=15)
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
