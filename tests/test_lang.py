"""두 말로 적은 글: 사용자에게 보이는 글은 모두 say("한국어", "English") 로 나란히 있고, 영어 쪽에 한국어가 섞이지 않는지."""

import ast
import datetime as dt
import shutil
import tempfile
import unittest
from pathlib import Path

from paperdigest import config, lang

from helpers import HANGUL, ROOT

PACKAGE = ROOT / "paperdigest"
# 사용자가 적은 글(관심사 제목, 메일 명령, 설정)을 읽는 표. 어느 말로 적어도 읽으므로 두 말이 한데 섞여 있다.
READ = {"config.py": {"WEEKDAYS"}, "edit.py": {"COMMON_WORDS"}, "interests.py": {"_SECTIONS", "_MAIL_WORDS", "_MAIL_FILLER"},
        "lang.py": {"LANGUAGES"}, "mailcmd.py": {"_ADD", "LABELS", "_ADD_SUFFIX", "_REMOVE_SUFFIX", "WORDS", "_PERIOD_UNIT"}}
READ_WORDS = {("answer.py", "전문"), ("mailcmd.py", "일")}
BOTH_IN_ONE = "language 는"          # config.py: 말을 잘못 적었을 때는 한 줄에 두 말로 알린다


def words(node: ast.AST) -> str:
    return "".join(n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str))


def name_of(node: ast.AST) -> str:
    return getattr(node, "id", getattr(node, "attr", ""))


class Module:
    def __init__(self, path):
        self.name = path.name
        self.tree = ast.parse(path.read_text(encoding="utf-8"))
        self.parent = {child: node for node in ast.walk(self.tree) for child in ast.iter_child_nodes(node)}
        self.docstrings = {node.body[0].value for node in ast.walk(self.tree)
                           if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef)) and node.body
                           and isinstance(node.body[0], ast.Expr)}

    def up(self, node):
        """(아래쪽 마디, 그 위 마디) 를 한 단계씩 올라가며."""
        while (above := self.parent.get(node)) is not None:
            yield node, above
            node = above

    def problem(self, node: ast.Constant) -> str:
        """한국어가 든 글 하나: 제자리에 있으면 ""."""
        if node in self.docstrings or (self.name, node.value) in READ_WORDS or node.value.startswith(BOTH_IN_ONE):
            return ""
        for child, above in self.up(node):
            if isinstance(above, ast.Call):
                called = name_of(above.func)
                if called == "say":
                    return "" if child is above.args[0] else "영어 자리에 한국어"
                if name_of(getattr(above.func, "value", above.func)) == "re":       # 받은 글을 읽는 정규식
                    return ""
                if called == "update" and name_of(above.func.value) in READ.get(self.name, ()):
                    return ""
            if isinstance(above, ast.Tuple) and len(above.elts) == 2 and child is above.elts[0] and words(above.elts[1]) \
                    and not HANGUL.search(words(above.elts[1])):
                return ""                                                           # say(*짝) 으로 쓰는 (한국어, 영어) 짝
            if isinstance(above, (ast.Assign, ast.AnnAssign)):
                targets = above.targets if isinstance(above, ast.Assign) else [above.target]
                if any(name_of(t) in READ.get(self.name, ()) for t in targets):
                    return ""
        return "say(…) 밖의 한국어"


class SayTest(unittest.TestCase):
    MODULES = [Module(path) for path in sorted(PACKAGE.glob("*.py"))]

    def test_every_text_has_both_languages(self):
        problems = []
        for m in self.MODULES:
            for node in ast.walk(m.tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str) and HANGUL.search(node.value) and (why := m.problem(node)):
                    problems.append(f"{m.name}:{node.lineno} {why}: {node.value[:50]}")
        self.assertEqual(problems, [], "\n" + "\n".join(problems))

    def test_language_is_chosen_when_used(self):
        """say 를 모듈을 읽을 때(맨 바깥, 기본값) 부르면 설정을 읽기 전의 말로 굳는다. 함수나 lambda 안에서만 부른다."""
        for m in self.MODULES:
            for node in ast.walk(m.tree):
                if not (isinstance(node, ast.Call) and name_of(node.func) == "say"):
                    continue
                inside = any(isinstance(above, (ast.FunctionDef, ast.Lambda)) and child is not above.args
                             and child not in getattr(above, "decorator_list", ()) for child, above in m.up(node))
                self.assertTrue(inside, f"{m.name}:{node.lineno}")
                if not any(isinstance(a, ast.Starred) for a in node.args):
                    self.assertEqual(len(node.args), 2, f"{m.name}:{node.lineno}")


class LanguageSettingTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(lang.use, lang.current())

    def test_setting(self):
        for text, expected in (("", "ko"), ('language = "ko"\n', "ko"), ('language = "en"\n', "en"), ("language = 'English' # x\n", "en"),
                               ('# language = "en"\n', "ko")):
            config.parse(text)
            self.assertEqual(lang.current(), expected, text)
        with self.assertRaisesRegex(config.ConfigError, r'"ko" 또는 "en".*Write language = "ko" or "en"'):
            config.parse('language = "fr"\n')

    def test_other_errors_are_in_that_language(self):
        """다른 줄이 틀렸어도 그 오류를 고른 말로 알린다."""
        with self.assertRaises(config.ConfigError) as got:
            config.parse('send_time = "7am"\nlanguage = "en"\n')
        self.assertIn("must be a 24-hour time", str(got.exception))
        with self.assertRaises(config.ConfigError) as got:
            config.parse('language = "en"\nsend_time = 07:00:\n')
        self.assertIn("is not valid", str(got.exception))

    def test_defaults_follow_the_language(self):
        self.assertEqual((config.parse("").sender_name, config.parse('language = "en"\n').sender_name), ("논문 알리미", "PaperDigest"))

    def test_time_zone_from_the_workflow(self):
        """영어판은 시간대를 자동 실행 파일에만 적는다. config.toml 에 적으면 메일은 그것을 따른다."""
        repo = Path(tempfile.mkdtemp(prefix="pd-zone-"))
        self.addCleanup(shutil.rmtree, repo)
        self.assertEqual((config.load(repo / "config.toml").timezone, config.cron_zone(repo)), ("Asia/Seoul", dt.timezone.utc))
        workflow = config.workflow_file(repo)
        workflow.parent.mkdir(parents=True)
        workflow.write_text("on:\n  schedule:\n    - cron: '47 6 * * *'\n      timezone: 'Europe/London'   # your time zone\n", encoding="utf-8")
        self.assertEqual((config.load(repo / "config.toml").timezone, str(config.cron_zone(repo))), ("Europe/London",) * 2)
        (repo / "config.toml").write_text('timezone = "America/New_York"\n', encoding="utf-8")
        self.assertEqual((config.load(repo / "config.toml").timezone, str(config.cron_zone(repo))), ("America/New_York", "Europe/London"))
        workflow.write_text(workflow.read_text(encoding="utf-8").replace("Europe/London", "Europe/Londn"), encoding="utf-8")
        (repo / "config.toml").unlink()
        with self.assertRaisesRegex(config.ConfigError, "Europe/Londn"):
            config.load(repo / "config.toml")

    def test_many(self):
        self.assertEqual([lang.many(1, "paper"), lang.many(3, "paper"), lang.many(0, "query", "queries")], ["1 paper", "3 papers", "0 queries"])


if __name__ == "__main__":
    unittest.main()
