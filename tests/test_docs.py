"""안내 문서: 링크가 가리키는 파일과 제목이 있는지, 그림이 있는지, 눌러서 표시하는 체크리스트가 README.md 와 같은지.

한국어 안내는 최상위에, 영어 공유용 저장소에만 들어가는 영어 안내는 영어판/ 에 있다 (그 저장소에서는 최상위에 놓인다). 있는 것은 모두 본다.

프로그램이나 설치 페이지를 고쳤으면 버전(paperdigest/version.py)을 오늘 날짜로 바꾸고, README.md 의 3단계부터를 고쳤으면
체크리스트(.github/ISSUE_TEMPLATE/setup.md)와 설치 페이지가 쓰는 글(docs/requests.js)을 다시 만들고,
한국어 글을 고쳤으면 영어판의 같은 글도 맞춰 고친 뒤 기록(영어판/맞춘-글.txt)을 다시 쓴다:

  python3 tests/test_docs.py --write                    (영어판도 고쳤을 때)
  python3 tests/test_docs.py --write docs/사용법.md       (고친 것이 영어판에는 옮길 것이 없을 때, 그 파일을 적음)
"""

import datetime as dt
import hashlib
import json
import posixpath
import re
import sys
import textwrap
import tomllib
import unittest
import xml.etree.ElementTree as ET
from dataclasses import dataclass, replace
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from paperdigest import ask, config, lang, run, version, wake  # noqa: E402
from paperdigest.store import DATA_BRANCH, REQUEST_FILE  # noqa: E402

GUIDE, CHECKLIST, WORKFLOW = "README.md", ".github/ISSUE_TEMPLATE/setup.md", f".github/workflows/{config.WORKFLOW}"
PAGE, REQUESTS = "docs/index.html", "docs/requests.js"      # 클릭하며 설치하는 페이지와, 그 페이지가 복사해 주는 글
DOORBELL, ALARM = "tools/gmail-doorbell.gs", "tools/morning-alarm.gs"
VERSION = ROOT / "paperdigest/version.py"
AHEAD = {name: int(n) for name, n in re.findall(r"(\w+): (\d+)", re.search(r"const AHEAD = \{(.*)\};", (ROOT / "docs/setup/app.js").read_text(encoding="utf-8"))[1])}     # AI 마다 메일보다 몇 분 먼저 시작하는지
REPO = "/주인/저장소"            # GitHub 에서 문서를 연 주소는 <저장소>/blob/main/<문서>
SCREENS = rf"(settings(/access|/secrets/actions(/new)?)?|actions/workflows/paper-digest\.yml|issues/new\?template=setup\.md|blob/{DATA_BRANCH}/{REQUEST_FILE})$"
OVERLAY = ROOT / "영어판"
RECORD = OVERLAY / "맞춘-글.txt"


@dataclass(frozen=True)
class Edition:
    """한 말로 쓴 안내 한 벌."""
    side: int                       # say 와 (한국어, 영어) 짝에서 몇 번째
    base: Path                      # 이 글들이 놓인 폴더
    manual: str
    pictures: str
    forms: dict[str, str]           # 쓰는 사람이 채우는 파일 → 공유용 저장소에 넣는 빈 양식 (tests/fixtures/)
    step: str                       # 단계 제목
    step_called: str                # 프로그램·설정에서 안내의 단계와 제목을 부르는 모양
    title_called: str
    first_step: str                 # 체크리스트로 옮길 곳의 처음과, 그다음에 오는 제목
    after_steps: str
    open_picture: str
    summaries: str                  # 요약 받는 법의 제목. 메일이 이 이름으로 부른다
    front: str                      # 체크리스트 머리글

    def path(self, name: str) -> Path:
        """저장소에서 name 이 될 파일. 영어판/ 에 없으면 함께 쓰는 프로그램·시험이거나, 빈 양식에서 온 것이다."""
        if self.base == ROOT or (self.base / name).exists():
            return self.base / name
        if name in self.forms:
            return ROOT / "tests/fixtures" / self.forms[name]
        return (ROOT if name.startswith(("paperdigest/", "tests/", "docs/setup/")) else self.base) / name

    def read(self, name: str) -> str:
        return self.path(name).read_text(encoding="utf-8")

    @property
    def callers(self) -> list[str]:
        """안내 문서를 부르는 글이 들어 있을 만한 파일."""
        return [*self.forms, *(f"tests/fixtures/{form}" for form in self.forms.values()), "config.toml", ".claude/CLAUDE.md",
                DOORBELL, ALARM, WORKFLOW, GUIDE, *(f"paperdigest/{p.name}" for p in sorted((ROOT / "paperdigest").glob("*.py")))]


KOREAN = Edition(
    side=0, base=ROOT, manual="docs/사용법.md", pictures="docs/그림",
    forms={"관심사.md": "관심사-빈칸.md", "학술지-IF.md": "학술지-IF-빈칸.md"},
    step=r"(?m)^## (\d+)단계\. ", step_called=r"README\.md`? (\d+)단계", title_called=r"사용법\.md 의 ['\"]([^'\"]+)['\"]",
    first_step="## 3단계.", after_steps="## 이 저장소에 든 것", open_picture="그림 열기", summaries="**AI 요약 받기**",
    front="""---
name: 설정 체크리스트
about: 저장소 첫 화면의 3단계부터, 칸을 눌러 표시하며 설정하기
title: PaperDigest 설정
---

네모 칸을 누르면 표시됩니다. [저장소 첫 화면](../blob/main/README.md)의 3단계부터와 같은 내용입니다. 질문이 나오면 내게 맞는 답(👉)만 펼치세요. 다 하면 맨 아래 **Close issue** 로 닫습니다.

""")
ENGLISH = Edition(
    side=1, base=OVERLAY if OVERLAY.is_dir() else ROOT, manual="docs/guide.md", pictures="docs/pictures",
    forms={"interests.md": "interests-blank.md", "journal-IF.md": "journal-IF-blank.md"},
    step=r"(?m)^## Step (\d+)\. ", step_called=r"step (\d+) of `?README\.md", title_called=r"['\"]([^'\"]+)['\"] in docs/guide\.md",
    first_step="## Step 3.", after_steps="## What is in this repository", open_picture="Open the picture", summaries="**Get AI summaries**",
    front="""---
name: Setup checklist
about: The front page of the repository from step 3 on, with boxes you can tick
title: PaperDigest setup
---

Press a box to tick it. The text is the same as on the [front page of the repository](../blob/main/README.md) from step 3 on. When there is a question, open only the answer that fits you (👉). When you are done, close this with **Close issue** at the bottom.

""")
EDITIONS = [e for e in (KOREAN, ENGLISH) if e.path(e.manual).is_file()]

# 한국어 글과, 그것을 옮긴 영어 글. (config.toml 은 쓰는 사람이 고치는 파일이라 들어 있는 설정의 이름만 견준다)
SAME = [GUIDE, WORKFLOW, DOORBELL, ALARM, ".claude/CLAUDE.md", ".agents/AGENTS.md",
        ".claude/skills/paper-review/SKILL.md", ".claude/skills/interests/SKILL.md", ".claude/skills/journal-if/SKILL.md"]
PAIRS = {**{name: name for name in (*SAME, PAGE)}, KOREAN.manual: ENGLISH.manual,
         "docs/그림/설치-버튼.svg": "docs/pictures/setup-button.svg", "docs/그림/본떠-만들기.svg": "docs/pictures/use-template.svg", "docs/그림/저장하기.svg": "docs/pictures/save.svg",
         "docs/그림/비밀값-넣기.svg": "docs/pictures/secrets.svg", "docs/그림/실행하기.svg": "docs/pictures/run.svg",
         "docs/그림/정보의-흐름.svg": "docs/pictures/data-flow.svg",
         **{f"tests/fixtures/{ko}": f"tests/fixtures/{en}" for ko, en in zip(KOREAN.forms.values(), ENGLISH.forms.values())}}


def checklist(e: Edition) -> str:
    """README.md 의 3단계부터를 이슈 양식으로. 이슈 화면(…/issues/1)에서도 링크가 내 저장소로 이어지게 고친다.
    저장소 안의 그림이 이슈에서도 그대로 보인다는 보장이 없어, 그림은 여는 링크로 바꾼다."""
    text = e.read(GUIDE)
    steps = text[text.index(e.first_step):text.index(e.after_steps)].replace("](../../", "](../")
    steps = re.sub(r'<img src="([^"]+)"[^>]*>', rf"[{e.open_picture}](\1)", steps)
    steps = steps.replace("](#", f"]({GUIDE}#")
    return e.front + re.sub(r"\]\((?!\.\./|https?:)", "](../blob/main/", steps)


def requests(e: Edition) -> str:
    """설치 페이지가 쓰는 글: 빈 관심사 양식, README.md 의 상자에 든 요청문·지시문, 아침 알람. 그리고 버전과 제작자 연락처."""
    boxes = [textwrap.dedent(m) for m in re.findall(r"^ *```text\n(.*?)^ *```$", e.read(GUIDE), re.S | re.M)]
    texts = {"form": e.read(f"tests/fixtures/{next(iter(e.forms.values()))}"),
             **dict(zip(("ask", "claude", "gemini_try", "gemini", "chatgpt"), boxes, strict=True)), "alarm": e.read(ALARM),
             "version": version.VERSION, "contact": version.CONTACT}
    head = say_in(e, f"README.md, 빈 관심사 양식, {ALARM}, paperdigest/version.py 에서 옮겨 온 글. 손으로 고치지 않는다: python3 tests/test_docs.py --write",
                  f"Texts taken from README.md, the blank interests form, {ALARM} and paperdigest/version.py. Do not edit by hand: python3 tests/test_docs.py --write")
    return f"/* {head} */\nwindow.PD_TEXT = {json.dumps(texts, ensure_ascii=False, indent=1)};\n"


def say_in(e: Edition, korean: str, english: str) -> str:
    return (korean, english)[e.side]


def without_code(text: str) -> str:
    return re.sub(r"^ *```.*?^ *```$", "", text, flags=re.S | re.M)


def links(text: str) -> list[str]:
    return re.findall(r"\]\(([^)\s]+)\)", without_code(text))


def anchors(text: str) -> set[str]:
    """GitHub 가 제목에 붙이는 이름: 소문자로, 문장 부호는 빼고, 빈칸은 하이픈으로."""
    heads = re.findall(r"^#+ (.+)$", without_code(text), re.M)
    return {re.sub(r"[^\w\- ]", "", h.strip().lower()).replace(" ", "-") for h in heads}


def mark(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


def code() -> str:
    """세 저장소가 똑같이 가진 프로그램과 설치 페이지의 지문. 이것이 달라지면 버전도 달라져야 한다."""
    files = [p for folder in (ROOT / "paperdigest", ROOT / "docs/setup") for p in folder.rglob("*")
             if p.is_file() and p != VERSION and "__pycache__" not in p.parts]
    marks = sorted(f"{p.relative_to(ROOT).as_posix()} {mark(p)}" for p in files)
    return hashlib.sha256("\n".join(marks).encode()).hexdigest()[:12]


def recorded() -> dict[str, tuple[str, str]]:
    """영어판을 맞춰 고친 때의 {한국어 글: (한국어, 영어) 글의 해시}."""
    lines = RECORD.read_text(encoding="utf-8").splitlines() if RECORD.exists() else []
    return {name: (ko, en) for ko, en, name in (line.split(" ", 2) for line in lines if line and not line.startswith("#"))}


class DocTest(unittest.TestCase):
    def each(self, *names: str):
        """있는 말마다, 이름을 준 문서마다 한 번씩 (이름의 'manual' 은 그 말의 사용법)."""
        for e in EDITIONS:
            for name in names or ("",):
                name = e.manual if name == "manual" else name
                with self.subTest(edition=e.manual, doc=name):
                    yield (e, name) if names else e


class LinkTest(DocTest):
    def follow(self, e: Edition, page: str, link: str) -> None:
        """page(저장소 안의 주소)를 열고 link 를 누르면 있는 파일·제목이나 내 저장소의 화면이 나와야 한다."""
        path, _, anchor = link.partition("#")
        there = posixpath.normpath(posixpath.join(REPO, posixpath.dirname(page), path)) if path else posixpath.join(REPO, page)
        self.assertTrue(there.startswith(REPO + "/"), f"저장소 밖으로 나가는 링크: {there}")
        there = there.removeprefix(REPO + "/")
        if (found := re.match(r"(?:blob|edit)/main/(.+)", there)) is None:
            self.assertRegex(there, SCREENS)
            return
        self.assertTrue(e.path(found.group(1)).is_file(), there)
        if anchor:
            self.assertIn(anchor, anchors(e.read(found.group(1))))

    def test_documents(self):
        for e, name in self.each(GUIDE, "manual"):
            for link in links(e.read(name)):
                if not link.startswith(("https://", "mailto:")):
                    with self.subTest(link=link):
                        self.follow(e, f"blob/main/{name}", link)

    def test_checklist(self):
        for e in self.each():
            found = links(checklist(e))
            self.assertIn("../settings/secrets/actions/new", found)
            self.assertIn(f"../edit/main/{next(iter(e.forms))}", found)
            for link in found:
                if not link.startswith("https://"):
                    with self.subTest(link=link):
                        self.follow(e, "issues/1", link)

    def test_names_called_from_program(self):
        """사용자가 보는 글에서 부르는 단계와 제목이 안내 문서에 정말 있는지."""
        for e in self.each():
            steps, manual, called = re.findall(e.step, e.read(GUIDE)), without_code(e.read(e.manual)), 0
            for name in e.callers:
                text = e.read(name)
                for n in re.findall(e.step_called, text):
                    called += 1
                    self.assertIn(n, steps, f"{name}: {n}단계")
                for title in re.findall(e.title_called, text):
                    called += 1
                    self.assertRegex(manual, rf"(?m)^#+ {re.escape(title)}", f"{name}: {title}")
            self.assertGreater(called, 5)               # 부르는 모양이 바뀌어 하나도 못 찾는 일이 없게

    def test_words_shared_with_program(self):
        """AI 에게 할 말과 부탁 글의 주소는 프로그램이 메일과 data 갈래에 쓰는 것과 같아야 한다."""
        for e, name in self.each(GUIDE, "manual"):
            for part in (f"/blob/{DATA_BRANCH}/{REQUEST_FILE}", f"`{ask.SAY_FIRST[e.side]}`", f"`{ask.SAY_MAIL[e.side]}`", "papers-for-ai-",
                         e.summaries):
                self.assertIn(part, e.read(name))


class PictureTest(DocTest):
    def test_pictures(self):
        """안내에 넣은 그림이 있고, 그림을 못 보는 사람을 위한 글(alt)이 붙어 있는지. 안 쓰는 그림은 두지 않는다."""
        for e in self.each():
            used = set()
            for name in (GUIDE, e.manual):
                for tag in re.findall(r"<img [^>]*>", e.read(name)):
                    self.assertRegex(tag, r' alt="[^"]+"')
                    path = e.path(posixpath.normpath(posixpath.join(posixpath.dirname(name), re.search(r' src="([^"]+)"', tag).group(1))))
                    self.assertTrue(path.is_file(), tag)
                    used.add(path)
            drawn = set(e.path(e.pictures).glob("*.svg"))
            self.assertTrue(drawn)
            self.assertEqual(drawn - used, set())
            for path in drawn:
                self.assertTrue(ET.parse(path).getroot().tag.endswith("svg"), path.name)

    def test_checklist_opens_pictures_by_link(self):
        for e in self.each():
            self.assertNotIn("<img", checklist(e))
            self.assertRegex(checklist(e), rf"\[{e.open_picture}\]\(\.\./blob/main/{e.pictures}/[\w-]+\.svg\)")


class GuideTest(DocTest):
    def test_checklist_is_up_to_date(self):
        for e in self.each():
            self.assertTrue(e.read(CHECKLIST) == checklist(e), "README.md 와 체크리스트가 다릅니다: python3 tests/test_docs.py --write")
            self.assertTrue(e.read(REQUESTS) == requests(e), "README.md 와 설치 페이지의 글이 다릅니다: python3 tests/test_docs.py --write")

    def test_version_is_up_to_date(self):
        """메일과 설치 페이지에 보이는 버전은 프로그램을 마지막으로 고친 날이다."""
        self.assertEqual(version.CODE, code(), "프로그램이나 설치 페이지가 바뀌었습니다. 버전도 바꾸세요: python3 tests/test_docs.py --write")
        self.assertRegex(version.VERSION, r"^20\d\d-\d\d-\d\d$")

    def test_contact(self):
        """설명서에 적은 연락처는 메일과 설치 페이지에 나오는 제작자의 것이고, 다른 주소는 없다."""
        for e in self.each():
            self.assertEqual(set(re.findall(r"[\w.+-]+@[\w-]+(?:\.\w+)+", e.read(e.manual))), {version.CONTACT})

    def test_only_one_document_to_read_first(self):
        """저장소에 들어오면 무엇부터 읽을지 헷갈리지 않게, 최상위에는 안내 문서를 README.md 하나만 둔다."""
        for e in self.each():
            self.assertEqual({p.name for p in e.base.glob("*.md")} - set(e.forms), {GUIDE})

    def test_other_ai_find_the_same_procedures(self):
        """.agents/ 는 Codex 와 Antigravity 가 읽는 곳: 이름과 설명은 .claude/ 의 것과 같고, 본문은 그 파일로 보낸다."""
        for e in self.each():
            skills = sorted(p.parent.name for p in e.path(".claude/skills").glob("*/SKILL.md"))
            self.assertEqual(sorted(p.parent.name for p in e.path(".agents/skills").glob("*/SKILL.md")), skills)
            for name in skills:
                there, here = e.read(f".claude/skills/{name}/SKILL.md"), e.read(f".agents/skills/{name}/SKILL.md")
                front = there[:there.index("\n---\n", 4)]
                self.assertTrue(here.startswith(front), f"{name}: 이름이나 설명이 다릅니다")
                self.assertIn(f"`.claude/skills/{name}/SKILL.md`", here[len(front):])
            self.assertIn("`.claude/CLAUDE.md`", e.read(".agents/AGENTS.md"))

    def test_rules_every_ai_gets(self):
        """부탁 글(ask.py)이 절차에서 그대로 옮기는 두 부분. 저장소를 못 보는 AI 도 읽으므로 명령이나 틀 이야기를 쓰지 않는다."""
        for e, name in self.each(".claude/skills/paper-review/SKILL.md"):
            with mock.patch.object(ask, "SKILL", e.path(name)):
                rules = ask.shared_rules()
            self.assertEqual(re.findall("(?m)^## (.+)$", rules), [title[e.side] for title in ask.SHARED])
            for word in ("python3", "틀", "template", "`from`", "Actions", "check"):
                self.assertNotIn(word, rules)
            for word in ("- 9-10: ", "IF", "`relevance`", "`topics`"):
                self.assertIn(word, rules)

    def test_english_files_are_in_english(self):
        if ENGLISH in EDITIONS:
            for name in (*PAIRS.values(), CHECKLIST, REQUESTS, "config.toml"):
                with self.subTest(file=name):
                    self.assertEqual(re.findall(".*[ㄱ-ㅎ가-힣].*", ENGLISH.read(name)), [])

    def test_every_fold_is_closed(self):
        for e, name in self.each(GUIDE, "manual"):
            text = without_code(e.read(name))
            self.assertEqual(text.count("<details>"), text.count("</details>"))


class SettingsTest(DocTest):
    def test_config(self):
        for e, name in self.each("config.toml"):
            self.addCleanup(lang.use, lang.current())
            cfg = config.load(e.path(name))             # 영어판의 시간대는 자동 실행 파일에서 읽는다
            self.assertEqual(lang.current(), ("ko", "en")[e.side])
            self.assertNotEqual(cfg.timezone, "" if e.side == 0 else config.Config().timezone)

    def test_suggested_numbers(self):
        """안내에 적은 추천하는 최대 논문 수가 프로그램이 권하는 수(config.SUGGESTED)와 같은지."""
        for e in self.each():
            rows = re.findall(r"(?m)^ *\| `\[(\w+)\]` \|[^|]*\| (\d+) \|$", e.read(GUIDE))
            self.assertEqual([(kind, int(n)) for kind, n in rows], list(config.SUGGESTED.items()))
            row = next(line for line in e.read(e.manual).splitlines() if "`max_papers`" in line and "`[quarterly]`" in line)
            self.assertEqual([int(n) for n in re.findall(r"[1-9]\d*", row)], list(config.SUGGESTED.values()))

    def test_choices_in_actions(self):
        """Actions 에서 고르는 일의 이름은 프로그램이 알아듣는 이름과 같아야 한다."""
        for e, name in self.each(WORKFLOW):
            text, names = e.read(name), [pair[e.side] for pair in wake.ACTIONS.values()]
            self.assertEqual(sorted(re.findall(r'"([^"]+)"', re.search(r"options: \[(.*)\]", text).group(1))), sorted(names))
            self.assertIn(re.search(r'default: "([^"]+)"', text).group(1), names)
            self.assertIn(f"&& inputs.action || '{wake.ACTIONS['auto'][e.side]}' ", text)

    def test_doorbell_and_alarm(self):
        """Google 에서 프로그램을 깨우는 두 글: 자동 실행 파일과 할 일의 이름이 맞는지, 보내는 시각에 맞춰 울리는지."""
        for e, name in self.each(DOORBELL, ALARM):
            text = e.read(name)
            self.assertIn({DOORBELL: f"const WORKFLOW = '{config.WORKFLOW}';", ALARM: f"/actions/workflows/{config.WORKFLOW}/dispatches'"}[name], text)
            self.assertIn(f"inputs: {{ action: '{wake.ACTIONS['auto'][e.side]}' }}", text)
            self.assertIn("const REPO = 'OWNER/", text)              # 한 사람의 저장소 이름이 남지 않게
            hour, minute = (int(re.search(rf"const MORNING_{part} = (\d+);", text)[1]) for part in ("HOUR", "MINUTE"))
            rings, send = dt.timedelta(hours=hour, minutes=minute), config.Config().send_time
            send, about = dt.timedelta(hours=send.hour, minutes=send.minute), dt.timedelta(minutes=15)      # Apps Script 는 정한 시각의 앞뒤 15분 안에 울린다
            self.assertLessEqual(rings + about, send)                # 늦어도 보내는 시각에는 깨우고
            self.assertLessEqual(send - (rings - about), run.MAX_WAIT)      # 일찍 깨워도 프로그램이 보내는 시각까지 기다린다
            rows = [[dt.timedelta(hours=int(h), minutes=int(m)) for h, m in re.findall(r"(\d+)(?::|시 )(\d+)", line)]
                    for line in re.findall(r"(?m)^\| \d\d:\d\d.*\|$", e.read(e.manual))]       # '메일 시각 바꾸기' 의 표: 메일, AI 세 가지, 알람
            self.assertGreater(len(rows), 3)
            for mail, *early in rows:
                self.assertEqual([(mail - x) / dt.timedelta(minutes=1) for x in early], [*AHEAD.values(), (send - rings) / dt.timedelta(minutes=1)], mail)


@unittest.skipUnless(OVERLAY.is_dir(), "영어판/ 이 있는 저장소에서만")
class TwoEditionsTest(unittest.TestCase):
    """한국어 글을 고치면 영어판도 따라 고치게."""

    def test_translation_is_up_to_date(self):
        old = recorded()
        for ko, en in PAIRS.items():
            with self.subTest(file=ko):
                self.assertEqual(old.get(ko, ("", ""))[0], mark(KOREAN.path(ko)),
                                 f"{ko} 가 바뀌었습니다. 영어판의 {en} 도 맞춰 고친 뒤 python3 tests/test_docs.py --write")

    def test_every_file_has_a_pair(self):
        """영어 저장소에만 있는 파일도, 영어판에 빠진 파일도 없는지."""
        made = {CHECKLIST, REQUESTS, "docs/.nojekyll", "config.toml", ".gitignore", ".github/mail-example.png", RECORD.name,
                *(f".agents/skills/{p.parent.name}/SKILL.md" for p in (ROOT / ".agents/skills").glob("*/SKILL.md"))}
        there = {p.relative_to(OVERLAY).as_posix() for p in OVERLAY.rglob("*") if p.is_file()}
        self.assertEqual(there - made, {en for en in PAIRS.values() if not en.startswith("tests/")})
        self.assertEqual(made - there, set())
        for folder in (".claude/skills", "docs/그림", "tools", ".github/workflows"):
            for path in (ROOT / folder).rglob("*.*"):
                self.assertIn(path.relative_to(ROOT).as_posix(), PAIRS)

    def test_same_steps_and_pictures(self):
        self.assertEqual(re.findall(KOREAN.step, KOREAN.read(GUIDE)), re.findall(ENGLISH.step, ENGLISH.read(GUIDE)))
        ko, en = (re.findall(r'<img src="(docs/[^"]+)"', e.read(GUIDE)) for e in (KOREAN, ENGLISH))        # .github/ 의 메일 예시는 빼고
        self.assertEqual([PAIRS[p] for p in ko], en)
        ko, en = (re.findall(r'<img src="([^"]+)"', e.read(e.manual)) for e in (KOREAN, ENGLISH))
        self.assertEqual([PAIRS[f"docs/{p}"] for p in ko], [f"docs/{p}" for p in en])

    def test_same_settings(self):
        """설정 이름이 같은지. 말은 영어판에만, 시간대는 한국어판에만 적는다 (영어판은 자동 실행 파일에서 읽음)."""
        ko, en = (tomllib.loads(e.read("config.toml")) for e in (KOREAN, ENGLISH))
        self.assertEqual(set(ko) - {"timezone"}, set(en) - {"language"})
        for part in (p for p, value in ko.items() if isinstance(value, dict)):
            self.assertEqual(set(ko[part]), set(en[part]), part)
        self.addCleanup(lang.use, lang.current())
        cfg, usual = config.load(ENGLISH.path("config.toml")), config.Config()          # 공유용 저장소에는 기본값을 넣는다
        self.assertEqual(replace(cfg, timezone=usual.timezone, sender_name=usual.sender_name), usual)

    def test_same_code(self):
        """초인종, 알람, 자동 실행은 설명과 이름만 다르고 하는 일은 같은지."""
        def code(e: Edition, name: str, comment: str) -> str:
            text = re.sub(rf"/\*.*?\*/|{comment}[^\n]*|- name: [^\n]*", "", e.read(name), flags=re.S)
            return re.sub(r"\s+", " ", re.sub(r"""'[^'\n]*'|"[^"\n]*\"""", "''", text))
        for name in (DOORBELL, ALARM):
            self.assertEqual(code(KOREAN, name, r"(?m:^|\s)//"), code(ENGLISH, name, r"(?m:^|\s)//"), name)
        ko, en = (code(e, WORKFLOW, r"(?m:^|\s)#").partition(" push: ")[2] for e in (KOREAN, ENGLISH))
        self.assertTrue(ko)
        self.assertEqual(ko, en)


def renew_version() -> None:
    """프로그램이 바뀌었으면 버전을 오늘(한국 날짜)로."""
    if version.CODE == (now := code()):
        return
    version.VERSION, version.CODE = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date().isoformat(), now
    text = VERSION.read_text(encoding="utf-8")
    for name in ("VERSION", "CODE"):
        text = re.sub(rf'(?m)^{name} = "[^"]*"( *)', lambda m: f'{name} = "{getattr(version, name)}"'.ljust(len(m[0])) if m[1] else f'{name} = "{getattr(version, name)}"', text)
    VERSION.write_text(text, encoding="utf-8")
    print(f"버전을 {version.VERSION} 로 바꿨습니다")


def write(nothing_to_translate: list[str]) -> None:
    renew_version()
    for e in EDITIONS:
        e.path(CHECKLIST).parent.mkdir(parents=True, exist_ok=True)
        for name, text in ((CHECKLIST, checklist(e)), (REQUESTS, requests(e))):
            e.path(name).write_text(text, encoding="utf-8")
            print(f"{e.path(name).relative_to(ROOT)} 를 다시 만들었습니다")
    if not OVERLAY.is_dir():
        return
    old, lines = recorded(), []
    for ko, en in PAIRS.items():
        before, now = old.get(ko, ("", "")), (mark(KOREAN.path(ko)), mark(ENGLISH.path(en)))
        if before[0] and before[0] != now[0] and before[1] == now[1] and ko not in nothing_to_translate:
            print(f"⚠ {ko} 는 바뀌었는데 영어판의 {en} 는 그대로입니다. 영어판도 고치거나, 옮길 것이 없으면 --write 뒤에 {ko} 를 적어 주세요.")
            now = before
        lines.append(" ".join((*now, ko)))
    RECORD.write_text("# 영어판을 맞춰 고친 때의 글 (한국어 · 영어 해시 앞 12자, 한국어 글). tests/test_docs.py 가 씀\n" + "\n".join(lines) + "\n",
                      encoding="utf-8")


if __name__ == "__main__":
    if "--write" in sys.argv:
        write(sys.argv[sys.argv.index("--write") + 1:])
    else:
        unittest.main()
