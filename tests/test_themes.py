"""관심사를 주제로 나누거나 이름을 바꿔도 지난 논문·점수·보낸 기록이 이어지는지 (paperdigest/themes.py)."""

import datetime as dt
import unittest

from paperdigest import interests, lang, review
from paperdigest.store import Store, open_data

from helpers import KST, sample_records
from test_run import RunBase, at, paper_like, summary

PIRNA, VIRUS = "MED:41500001", "PPR:PPR1100001"        # 시험 논문: PRG-1 의 표적 인식 / 바이러스에 맞서는 Argonaute

WORDS = "## 키워드\n- piRNA, Piwi-interacting RNA\n- PRG-1\n- Argonaute (함께: elegans)\n"
TARGETS = "# 테마: 표적 인식\n## 연구 요약\npiRNA 가 표적을 알아보는 규칙을 연구한다.\n## 키워드\n- piRNA, Piwi-interacting RNA\n- PRG-1\n"
DEFENSE = "# 테마: 바이러스 방어\n## 키워드\n- virus, viral (함께: RNA interference, Argonaute)\n"


class ThemesTest(RunBase):
    def setUp(self):
        super().setUp()
        self.use(WORDS)

    def use(self, text: str) -> None:
        self.ints = interests.parse("## 제외어\n- carcinoma\n" + text)        # 암 논문은 빼서 시험 논문이 둘만 남게

    def names(self, day: int = 14) -> dict[str, list[str]]:
        """기록된 논문마다 붙어 있는 테마."""
        return {p.key: sorted(p.themes) for p in self.store(day).recent(120)}

    def scores(self, pid: str, day: int = 14) -> dict[str, dict[str, int]]:
        return {s["theme"]: review.scores_of(s) for s in (self.store(day).review(pid) or {}).get("sections", [])}

    def rated_monday(self) -> None:
        """12월 14일(월): 모으고, AI 가 평가하고, 일일 메일까지 보냈다 (나누지 않은 관심사)."""
        self.run_at(at(14, 4, 14))
        self.write_review(at(14, 5, 20), {PIRNA: 9, VIRUS: 6})
        self.run_at(at(14, 6, 55))
        self.assertEqual(self.subjects(), ["일일 새 논문 2편 · 12월 14일"])
        self.finder.batches = []

    def test_divide(self):
        """하나이던 관심사를 둘로 나눔: 논문과 점수가 제 주제를 따라가고, 보낸 메일은 다시 가지 않는다."""
        self.rated_monday()
        self.use(TARGETS + DEFENSE)
        ctx = self.run_at(at(14, 8, 13))
        self.assertEqual((ctx.errors, len(self.sender.sent)), ([], 1))
        self.assertIn("관심사의 주제가 바뀌어 지난 기록을 이었습니다: (나누기 전) → 표적 인식, 새 주제 바이러스 방어", ctx.report)
        self.assertEqual(self.names(), {PIRNA: ["표적 인식"], VIRUS: ["바이러스 방어"]})
        self.assertEqual(self.scores("daily-2026-12-14"), {"표적 인식": {PIRNA: 9}, "바이러스 방어": {VIRUS: 6}})
        state = self.store(14).state
        self.assertEqual((state["themes"], state["daily"]),
                         (["표적 인식", "바이러스 방어"], {"표적 인식": "2026-12-14", "바이러스 방어": "2026-12-14"}))

        # 다음 실행부터는 할 일이 없고, 새 논문은 제 주제의 메일로 온다
        self.finder.batches = [[paper_like(sample_records()[1], "41500091", "A new antiviral Argonaute in elegans and Orsay virus")]]
        ctx = self.run_at(at(15, 6, 55))
        self.assertFalse(any("이었습니다" in line for line in ctx.report))
        self.assertEqual(self.subjects()[1:], ["일일 새 논문 1편 · 12월 15일 · 바이러스 방어"])

        # 주간 메일: 두 주제 모두 나누기 전의 논문과 점수를 이어 쓴다
        self.finder.batches = []
        store = self.store(20)
        (_, sections), = review.pending(self.t.repo, store, self.cfg, self.ints, dt.date(2026, 12, 20))
        self.assertEqual({s.theme: {k: v["score"] for k, v in s.earlier_scores.items()} for s in sections},
                         {"표적 인식": {PIRNA: 9}, "바이러스 방어": {VIRUS: 6}})
        self.assertEqual({s.theme: len(s.candidates) for s in sections}, {"표적 인식": 1, "바이러스 방어": 2})
        self.run_at(at(21, 18, 47))
        self.assertEqual(self.subjects()[2:], ["주간 주목 논문 후보 1편 · 12월 14~20일 · 표적 인식", "주간 주목 논문 후보 2편 · 12월 14~20일 · 바이러스 방어"])

    def test_add_a_topic(self):
        """쓰던 관심사에 이름을 붙이고 새 주제를 더함: 둘 다에 걸리는 논문의 점수는 쓰던 주제에만 남고, 새 주제에서는 새로 매긴다."""
        self.rated_monday()
        self.use("# 테마: 작은 RNA\n" + WORDS + DEFENSE)
        self.run_at(at(14, 8, 13))
        self.assertEqual(self.names(), {PIRNA: ["작은 RNA"], VIRUS: ["바이러스 방어", "작은 RNA"]})
        self.assertEqual(self.scores("daily-2026-12-14"), {"작은 RNA": {PIRNA: 9, VIRUS: 6}})
        self.assertEqual(len(self.sender.sent), 1)
        ready = dict(self.pending_sections(20))
        self.assertEqual({t: sorted(s.earlier_scores) for t, s in ready.items()}, {"작은 RNA": [PIRNA, VIRUS], "바이러스 방어": []})

        # 하나 더: 다른 주제가 그대로 있으면 그 기록은 건드리지 않는다
        self.use("# 테마: 작은 RNA\n" + WORDS + DEFENSE + "# 테마: 씨앗 부위\n## 키워드\n- seed mismatches\n")
        ctx = self.run_at(at(14, 10, 47))
        self.assertTrue(any(line.endswith(": 새 주제 씨앗 부위") for line in ctx.report))
        self.assertEqual(self.names(), {PIRNA: ["씨앗 부위", "작은 RNA"], VIRUS: ["바이러스 방어", "작은 RNA"]})
        self.assertEqual(self.scores("daily-2026-12-14"), {"작은 RNA": {PIRNA: 9, VIRUS: 6}})
        self.assertEqual((self.store(14).state["daily"]["씨앗 부위"], len(self.sender.sent)), ("2026-12-14", 1))

    def pending_sections(self, day: int) -> list[tuple[str, review.Section]]:
        (_, sections), = review.pending(self.t.repo, self.store(day), self.cfg, self.ints, dt.date(2026, 12, day))
        return [(s.theme, s) for s in sections]

    def test_rename_and_join(self):
        """이름을 바꾸고, 나중에 다시 하나로 합친다."""
        self.use(TARGETS + DEFENSE)
        self.run_at(at(14, 4, 14))
        self.write_review(at(14, 5, 20), {PIRNA: 9, VIRUS: 6})
        self.run_at(at(14, 6, 55))
        self.assertEqual(len(self.sender.sent), 2)
        self.finder.batches = []
        self.use(TARGETS.replace("표적 인식", "표적 규칙") + DEFENSE)
        ctx = self.run_at(at(14, 8, 13))
        self.assertTrue(any(line.endswith(": 표적 인식 → 표적 규칙") for line in ctx.report))
        self.assertEqual(self.names(), {PIRNA: ["표적 규칙"], VIRUS: ["바이러스 방어"]})
        self.assertEqual(self.scores("daily-2026-12-14"), {"표적 규칙": {PIRNA: 9}, "바이러스 방어": {VIRUS: 6}})
        self.assertEqual(self.store(14).state["daily"], {"표적 규칙": "2026-12-14", "바이러스 방어": "2026-12-14"})

        self.use(WORDS + "- virus\n")
        self.run_at(at(15, 8, 13))
        self.assertEqual(self.names(), {PIRNA: [""], VIRUS: [""]})
        self.assertEqual(self.scores("daily-2026-12-14"), {"": {PIRNA: 9, VIRUS: 6}})
        self.assertEqual((self.store(15).state["daily"], len(self.sender.sent)), ({"": "2026-12-15"}, 2))

    def test_topic_joined_into_another(self):
        """한 주제를 지우고 그 낱말을 남은 주제에 옮김: 논문과 점수가 남은 주제로 온다. 그저 지우면 아무것도 옮기지 않는다."""
        self.use(TARGETS + DEFENSE)
        self.run_at(at(14, 4, 14))
        self.write_review(at(14, 5, 20), {PIRNA: 9, VIRUS: 6})
        self.run_at(at(14, 6, 55))
        self.finder.batches = []
        self.use(TARGETS)
        ctx = self.run_at(at(14, 8, 13))
        self.assertFalse(any("이었습니다" in line for line in ctx.report))
        self.assertEqual(self.names(), {PIRNA: ["표적 인식"], VIRUS: ["바이러스 방어"]})
        self.use(TARGETS + DEFENSE)                                      # 다시 넣으면 앞의 기록이 그대로 있다
        self.run_at(at(14, 10, 47))
        self.assertEqual(self.scores("daily-2026-12-14"), {"표적 인식": {PIRNA: 9}, "바이러스 방어": {VIRUS: 6}})
        self.use(TARGETS + "- virus\n")
        self.run_at(at(14, 13, 17))
        self.assertEqual(self.names(), {PIRNA: ["표적 인식"], VIRUS: ["표적 인식"]})
        self.assertEqual(self.scores("daily-2026-12-14"), {"표적 인식": {PIRNA: 9, VIRUS: 6}})
        self.assertEqual(len(self.sender.sent), 2)

    def test_divide_after_a_periodic_mail(self):
        """주간 메일이 나간 날 나눠도 주간 메일이 새 이름으로 또 가지 않는다. 아직 안 나간 메일은 나뉘어 간다."""
        self.rated_monday()
        self.write_review(at(20, 21, 37), {PIRNA: 9, VIRUS: 6})
        self.run_at(at(21, 6, 55))
        self.assertEqual(self.subjects()[1:], ["주간 주목 논문 2편 · 12월 14~20일"])
        self.use(TARGETS + DEFENSE)
        self.run_at(at(21, 8, 13))
        self.run_at(at(22, 18, 47))
        self.assertEqual(len(self.sender.sent), 2)
        got = self.store(22).state["periodic"]["weekly-2026-12-21"]
        self.assertEqual({n: s["mode"] for n, s in got.items()}, {"표적 인식": "review", "바이러스 방어": "empty"})
        topics = {s["theme"]: s.get("topics") for s in self.store(22).review("weekly-2026-12-21")["sections"]}
        self.assertEqual((len(topics["표적 인식"]), topics["표적 인식"][0]["papers"], topics["바이러스 방어"]), (1, [PIRNA], None))

    def test_divide_before_the_monthly_mail(self):
        """받기 전날 평가까지 끝난 월간·분기 메일: 그 뒤에 나눠도 두 주제의 메일 모두 점수와 요약을 싣고 간다."""
        self.rated_monday()
        self.run_at(at(31, 4, 14))
        for _ in range(2):
            store = self.store(31)
            period, sections = review.pending(self.t.repo, store, self.cfg, self.ints, dt.date(2026, 12, 31))[0]
            data = review.skeleton(period, sections)
            data["sections"][0]["summaries"] = {PIRNA: summary(), VIRUS: summary()}
            data["sections"][0]["topics"] = [{"name": "작은 RNA", "summary": "요약.", "papers": [VIRUS, PIRNA]}]
            self.assertEqual(review.validate(data, sections, self.cfg)[0], [])
            self.t.push_review("claude/" + period.id, period.id, data)
        self.run_at(at(31, 8, 13))
        self.sender.sent.clear()
        self.use(TARGETS + DEFENSE)
        self.run_at(at(31, 13, 17))
        self.assertEqual(self.subjects(), [])
        self.run_at(dt.datetime(2027, 1, 1, 6, 55, tzinfo=KST))
        self.assertEqual(self.subjects(), [f"{name} 주목 논문 1편 · {when} · {theme}" for name, when in (("월간", "2026년 12월"), ("분기", "2026년 4분기"))
                                           for theme in ("표적 인식", "바이러스 방어")])
        for mail in self.sender.sent:
            self.assertIn("씨앗 부위 불일치를 허용한다", mail.html)       # 앞서 쓴 요약

    def test_failed_mail_still_goes(self):
        """오늘 메일이 나가지 못한 채 나누면, 오늘 논문은 새 이름의 메일로 간다."""
        self.run_at(at(14, 4, 14))
        self.use(TARGETS + DEFENSE)
        self.run_at(at(14, 6, 55))
        self.assertEqual(self.subjects(), ["일일 새 논문 1편 · 12월 14일 · 표적 인식", "일일 새 논문 1편 · 12월 14일 · 바이러스 방어"])

    def test_unmatched_papers_stay(self):
        """이름과 함께 낱말도 줄이면, 이제 걸리지 않는 논문은 후임에게 그대로 남는다. 옛 기록에 이름 목록이 없어도 알아낸다."""
        self.rated_monday()
        store = self.store(14)
        del store.state["themes"]
        store.commit("이름 목록이 없던 때의 기록")
        self.use("# 테마: 표적 인식\n## 키워드\n- PRG-1\n")
        self.run_at(at(14, 8, 13))
        self.assertEqual(self.names(), {PIRNA: ["표적 인식"], VIRUS: ["표적 인식"]})
        self.assertEqual(self.scores("daily-2026-12-14"), {"표적 인식": {PIRNA: 9, VIRUS: 6}})

    def test_nothing_to_carry(self):
        ctx = self.run_at(at(14, 4, 14))                                 # 첫 실행: 이을 기록이 없다
        self.assertFalse(any("이었습니다" in line for line in ctx.report))
        self.assertEqual(self.store(14).state["themes"], [""])

    def test_english(self):
        self.rated_monday()
        self.use(TARGETS + DEFENSE)
        self.addCleanup(lang.use, lang.current())
        lang.use("en")
        ctx = self.run_at(at(14, 8, 13))
        self.assertIn("The topics in the interests changed, so earlier records were carried over: (undivided) → 표적 인식, new topic 바이러스 방어", ctx.report)


if __name__ == "__main__":
    unittest.main()
