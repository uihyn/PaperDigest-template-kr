import datetime as dt
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from paperdigest import interests, periods, review
from paperdigest.config import PeriodConfig
from paperdigest.match import Matcher
from paperdigest.models import Paper, ThemeMatch
from paperdigest.store import Store

from helpers import sample_config, sample_interests, sample_papers


def filled(sections, scores: dict[str, int]) -> dict:
    data = review.skeleton(sections[0].period, sections, {"by": "Gemini (Antigravity)"})
    for sd in data["sections"]:
        for key, v in sd["scores"].items():
            v["score"] = scores.get(key, 5)
            v["reason"] = "시험용 이유"
    return data


def summary(n_results=5):
    return {"basis": "abstract", "conclusions": ["결론 문장."], "results": [f"결과 {i}." for i in range(n_results)],
            "relevance": ["관련성 문장."]}


class ReviewTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.cfg = sample_config()
        self.ints = sample_interests()
        self.store = Store(self.tmp, dt.date(2026, 12, 20))
        profile = self.ints.profiles[0]
        m = Matcher(profile)
        papers = []
        for p in sample_papers():
            tm = m.evaluate(p)
            if tm:
                p.themes[""] = tm
                p.day = "2026-12-15"
                papers.append(p)
        self.store.add_papers(papers)
        self.period = periods.parse_id("weekly-2026-12-21")
        self.sections = review.build_sections(self.store, self.cfg, self.ints, self.period)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_sections(self):
        self.assertEqual(len(self.sections), 1)
        keys = [p.key for p in self.sections[0].candidates]
        self.assertEqual(keys[0], "MED:41500001")       # 관심사 점수 높은 순
        self.assertEqual(set(keys), {"MED:41500001", "PPR:PPR1100001"})
        self.assertEqual(review.build_sections(self.store, self.cfg, self.ints, periods.parse_id("weekly-2026-12-14")), [])

    def test_choose(self):
        sec = self.sections[0]
        rule = PeriodConfig(min_picks=2, max_picks=5)
        self.assertEqual(review.choose(sec, {"MED:41500001": 9, "PPR:PPR1100001": 6}, rule, 7),
                         ["MED:41500001", "PPR:PPR1100001"])                   # 최소 2편까지 채움
        self.assertEqual(review.choose(sec, {"MED:41500001": 9, "PPR:PPR1100001": 3}, rule, 7),
                         ["MED:41500001"])                                     # 4점 아래로는 채우지 않음
        self.assertEqual(review.choose(sec, {"MED:41500001": 8, "PPR:PPR1100001": 9}, PeriodConfig(min_picks=1, max_picks=1), 7),
                         ["PPR:PPR1100001"])

    def test_validate_flow(self):
        data = review.skeleton(self.period, self.sections)
        problems, _ = review.validate(data, self.sections, self.cfg, fill=True)
        self.assertTrue(any("score" in p for p in problems))
        self.assertNotIn("picks", data["sections"][0])

        data = filled(self.sections, {"MED:41500001": 9, "PPR:PPR1100001": 6})
        problems, _ = review.validate(data, self.sections, self.cfg, fill=True)
        sd = data["sections"][0]
        self.assertEqual(sd["picks"], ["MED:41500001", "PPR:PPR1100001"])
        self.assertEqual(set(sd["summaries"]), {"MED:41500001", "PPR:PPR1100001"})   # 요약 칸이 더해짐
        self.assertTrue(any("summaries" in p for p in problems))
        self.assertTrue(any("topics" in p for p in problems))

        sd["summaries"] = {"MED:41500001": summary(), "PPR:PPR1100001": summary(3)}
        sd["topics"] = [{"name": "piRNA 표적 인식", "summary": "한 문장.", "papers": ["MED:41500001"]}]
        problems, notes = review.validate(data, self.sections, self.cfg, fill=True)
        self.assertEqual(problems, [])
        self.assertTrue(any("5개를 권합니다" in n for n in notes))

        bad = dict(summary(), basis="guess", conclusions=["a", "b", "c", "d"])
        sd["summaries"]["MED:41500001"] = bad
        problems, _ = review.validate(data, self.sections, self.cfg)
        self.assertEqual(len(problems), 2)

    def test_skeleton_keeps_existing(self):
        data = filled(self.sections, {"MED:41500001": 9})
        again = review.skeleton(self.period, self.sections, data)
        self.assertEqual(again["sections"][0]["scores"]["MED:41500001"]["score"], 9)

    def test_monthly_reuses_weekly_scores(self):
        data = filled(self.sections, {"MED:41500001": 9, "PPR:PPR1100001": 6})
        data["sections"][0]["summaries"] = {"MED:41500001": summary(), "PPR:PPR1100001": summary()}
        self.store.save_review(self.period.id, data)
        month = periods.parse_id("monthly-2027-01-01")
        secs = review.build_sections(self.store, self.cfg, self.ints, month)
        self.assertEqual(secs[0].earlier_scores["MED:41500001"]["score"], 9)
        sk = review.skeleton(month, secs)
        self.assertEqual(sk["sections"][0]["scores"]["MED:41500001"]["from"], "weekly-2026-12-21")
        problems, notes = review.validate(sk, secs, self.cfg, fill=True)
        self.assertTrue(any("요약을 옮겨" in n for n in notes))   # 앞선 요약을 가져옴
        self.assertEqual(sk["sections"][0]["summaries"]["MED:41500001"]["results"], summary()["results"])

    # ------------------------------------------------------------------ 일일 메일

    def daily(self, scores: dict[str, int], noted: bool = False):
        """시험 논문은 둘 다 주목 저자가 있다. noted=False 면 주목 저자가 없는 논문처럼 기록을 고쳐 둔다."""
        if not noted:
            self.store.update_papers({p.key: {"themes": {"": dict(p.themes[""].to_dict(), noted=[])}}
                                      for p in self.store.recent(30)})
        day = periods.parse_id("daily-2026-12-15")
        secs = review.build_sections(self.store, self.cfg, self.ints, day)
        return day, secs, filled(secs, scores)

    def test_daily_flow(self):
        day, secs, data = self.daily({"MED:41500001": 9, "PPR:PPR1100001": 5})
        self.assertNotIn("topics", data["sections"][0])
        problems, _ = review.validate(data, secs, self.cfg, fill=True)
        self.assertEqual(data["sections"][0]["picks"], ["MED:41500001", "PPR:PPR1100001"])      # 4점 이상이면 요약
        self.assertTrue(any("MED:41500001: 꼭 볼 논문" in p and "주요 결과 5개" in p for p in problems))
        self.assertTrue(any("PPR:PPR1100001: 관련 논문" in p and "주요 결과 3개" in p for p in problems))
        data["sections"][0]["summaries"] = {"MED:41500001": summary(), "PPR:PPR1100001": summary(3)}
        self.assertEqual(review.validate(data, secs, self.cfg, fill=True), ([], []))               # 핵심 주제는 묻지 않음

        self.store.save_review(day.id, data)
        out = review.daily_results(self.store, self.cfg, self.ints.profiles[0], secs[0].candidates)
        self.assertEqual({k: (v["score"], bool(v["summary"])) for k, v in out.items()},
                         {"MED:41500001": (9, True), "PPR:PPR1100001": (5, True)})

    def test_skipped_papers(self):
        """AI 의 안전장치가 글을 멈춘 칸은 건너뛰고 나머지는 받는다. 평가한 것이 하나도 없는 파일은 올리지 않게 한다."""
        skip = {"skip": True}
        day, secs, data = self.daily({"MED:41500001": 9})
        sd = data["sections"][0]
        sd["scores"]["PPR:PPR1100001"] = dict(skip)
        sd["summaries"] = {"MED:41500001": summary()}
        problems, notes = review.validate(data, secs, self.cfg, fill=True)
        self.assertEqual((problems, sd["picks"]), ([], ["MED:41500001"]))
        self.assertEqual(notes, ["PPR:PPR1100001: 평가를 건너뛰어 점수 없이 싣습니다."])
        again = review.skeleton(day, secs, data)["sections"][0]                 # review start 를 다시 해도 남는다
        self.assertEqual(again["scores"]["PPR:PPR1100001"], skip)

        sd["summaries"] = {"MED:41500001": dict(skip)}
        problems, notes = review.validate(data, secs, self.cfg, fill=True)
        self.assertEqual((problems, len(notes)), ([], 2))
        kept = review.without_skipped(data)
        self.assertEqual((list(kept["sections"][0]["scores"]), kept["sections"][0]["summaries"]), (["MED:41500001"], {}))
        self.store.save_review(day.id, kept)
        out = review.daily_results(self.store, self.cfg, self.ints.profiles[0], secs[0].candidates)
        self.assertEqual({k: (v["score"], v["summary"]) for k, v in out.items()}, {"MED:41500001": (9, None)})

        sd["scores"]["MED:41500001"] = dict(skip)
        for fill in (True, False):
            problems, _ = review.validate(data, secs, self.cfg, fill=fill)
            self.assertEqual(len(problems), 1)
            self.assertIn("올리지 마세요", problems[0])

    def test_daily_low_score_has_no_summary(self):
        day, secs, data = self.daily({"MED:41500001": 9, "PPR:PPR1100001": 3})
        data["sections"][0]["summaries"] = {"MED:41500001": summary(), "PPR:PPR1100001": "모양이 다른 요약"}
        self.assertEqual(review.validate(data, secs, self.cfg)[0], [])
        self.store.save_review(day.id, data)
        out = review.daily_results(self.store, self.cfg, self.ints.profiles[0], secs[0].candidates)
        self.assertEqual(out["PPR:PPR1100001"], {"score": 3, "reason": "시험용 이유", "summary": None, "by": "Gemini"})
        self.cfg.daily_summaries = 0                      # 꺼 두면 예전 요약도 쓰지 않음
        self.assertEqual(review.daily_results(self.store, self.cfg, self.ints.profiles[0], secs[0].candidates), {})

    def test_daily_noted_author_is_summarized(self):
        """주목 저자의 논문은 점수가 낮아도 짧게 요약한다 (정기 메일의 꼭 볼 논문은 점수로만)."""
        _, secs, data = self.daily({"MED:41500001": 2, "PPR:PPR1100001": 1}, noted=True)
        problems, _ = review.validate(data, secs, self.cfg, fill=True)
        self.assertEqual(data["sections"][0]["picks"], ["MED:41500001", "PPR:PPR1100001"])
        self.assertTrue(any("MED:41500001: 주목 저자의 논문" in p and "주요 결과 3개" in p for p in problems))
        self.assertEqual(review.picks_of(self.sections[0], data["sections"][0], self.cfg), [])

    def test_daily_limit(self):
        self.cfg.daily_summaries = 1
        _, secs, data = self.daily({"MED:41500001": 7, "PPR:PPR1100001": 8})
        self.assertEqual(review.picks_of(secs[0], data["sections"][0], self.cfg), ["PPR:PPR1100001"])

    def test_no_abstract_no_text(self):
        """초록도 전문도 없는 논문에 결과를 지어내게 하지 않는다."""
        day, secs, data = self.daily({"MED:41500001": 9, "PPR:PPR1100001": 2})
        empty = {"basis": "abstract", "conclusions": [], "results": [], "relevance": ["제목만 보고 판단했다."]}
        data["sections"][0]["summaries"] = {"MED:41500001": empty}
        self.assertEqual(len(review.validate(data, secs, self.cfg)[0]), 2)       # 초록이 있으면 결론·결과를 써야 함
        secs[0].candidates[0].abstract = ""
        self.assertEqual(review.validate(data, secs, self.cfg)[0], [])
        empty["basis"] = "full_text"                                            # 전문을 읽었다면 비워 둘 수 없음
        self.assertEqual(len(review.validate(data, secs, self.cfg)[0]), 2)

    def test_weekly_continues_daily(self):
        day, secs, data = self.daily({"MED:41500001": 9, "PPR:PPR1100001": 6})
        data["sections"][0]["summaries"] = {"MED:41500001": summary()}
        self.store.save_review(day.id, data)
        self.store.save_fulltext("MED:41500001", "Full text body.")
        sec = review.build_sections(self.store, self.cfg, self.ints, self.period)[0]
        self.assertEqual(sec.earlier_scores["MED:41500001"], {"score": 9, "reason": "시험용 이유", "from": day.id})
        text = review.describe(sec, self.store, self.cfg)
        self.assertIn("앞선 결론(초록 기준): 결론 문장.", text)
        self.assertIn("전문이 그 뒤에 들어왔습니다", text)                             # 다시 읽고 고칠 까닭을 알려 줌
        self.assertIn("MED_41500001.txt (15자)", text)
        self.assertIn("초록: Background: ", text)                                  # 요약이 없던 6점 논문은 초록을 보여 줌
        self.assertIn("[새로 평가할 후보 0편]", text)
        sk = review.skeleton(self.period, [sec])
        _, notes = review.validate(sk, [sec], self.cfg, fill=True)
        self.assertTrue(any("daily-2026-12-15 의 요약을 옮겨" in n for n in notes))
        self.assertEqual([p.key for p in review.reading_list(sec, 10)], ["MED:41500001", "PPR:PPR1100001"])
        data["sections"][0]["summaries"]["MED:41500001"]["basis"] = "full_text"
        self.store.save_review(day.id, data)
        sec = review.build_sections(self.store, self.cfg, self.ints, self.period)[0]
        self.assertEqual([p.key for p in review.reading_list(sec, 10)], ["PPR:PPR1100001"])      # 전문으로 요약한 논문은 뺌

    def test_broader_review_wins(self):
        self.store.add_papers([Paper(key="MED:1", source="MED", pmid="1", title="November.", day="2026-11-20", themes={"": ThemeMatch(score=9)})])
        for pid, score in (("weekly-2026-12-21", 7), ("daily-2026-12-15", 9), ("monthly-2027-01-01", 5)):
            data = filled(self.sections, {"MED:41500001": score})
            self.store.save_review(pid, data)
        quarter = review.build_sections(self.store, self.cfg, self.ints, periods.parse_id("quarterly-2027-01-01"))[0]
        self.assertEqual(quarter.earlier_scores["MED:41500001"]["from"], "monthly-2027-01-01")
        month = review.build_sections(self.store, self.cfg, self.ints, periods.parse_id("monthly-2027-01-01"))[0]
        self.assertEqual(month.earlier_scores["MED:41500001"]["from"], "weekly-2026-12-21")

    def test_candidate_added_after_review(self):
        """요약을 쓴 뒤에 후보가 늘어도(늦게 모은 날 등) 요약을 버리지 않는다. 쓰는 쪽 검사는 그대로 엄격하다."""
        data = filled(self.sections, {"MED:41500001": 9})
        sd = data["sections"][0]
        del sd["scores"]["PPR:PPR1100001"]
        sd["summaries"] = {"MED:41500001": summary()}
        sd["topics"] = [{"name": "주제", "summary": "요약.", "papers": ["MED:41500001"]}]
        problems, notes = review.validate(data, self.sections, self.cfg)
        self.assertEqual(problems, [])
        self.assertTrue(any("평가한 뒤에 들어온 후보" in n for n in notes))
        self.assertTrue(review.validate(data, self.sections, self.cfg, fill=True)[0])
        sd["scores"] = {}
        self.assertTrue(review.validate(data, self.sections, self.cfg)[0])

    def test_reviewed_papers_stay_candidates(self):
        """평가한 뒤에 다른 요약이 도착해 후보 순위가 달라져도, 평가한 논문은 후보에서 빠지지 않는다."""
        self.cfg.review_candidates = 1
        data = filled(self.sections, {})
        sec = review.build_sections(self.store, self.cfg, self.ints, self.period)[0]
        self.assertEqual([p.key for p in sec.candidates], ["MED:41500001"])
        sec = review.build_sections(self.store, self.cfg, self.ints, self.period, data)[0]
        self.assertEqual({p.key for p in sec.candidates}, {"MED:41500001", "PPR:PPR1100001"})

    def test_update_papers(self):
        self.assertEqual(self.store.update_papers({"PPR:PPR1100001": {"pmcid": "PMC77"}, "MED:0": {"pmcid": "PMC1"}}), 1)
        self.assertEqual(self.store.update_papers({"PPR:PPR1100001": {"pmcid": "PMC77"}}), 0)     # 이미 같으면 그대로
        papers = {p.key: p for p in self.store.recent(30)}
        self.assertEqual(papers["PPR:PPR1100001"].pmcid, "PMC77")
        self.assertEqual(len(papers), 2)
        self.assertEqual(papers["MED:41500001"].pmcid, "PMC12900001")

    def test_describe(self):
        text = review.describe(self.sections[0], self.store, self.cfg)
        self.assertIn("[내 연구]", text)
        self.assertIn("MED:41500001", text)
        self.assertIn("전문: 없음", text)


class LongMailTest(unittest.TestCase):
    """월간, 분기, 반기, 연간 메일: 그 기간에 모은 논문에서 꼭 볼 논문(7점 이상)만 다시 고른다."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.cfg = sample_config()
        self.ints = interests.parse("## 키워드\n- piRNA\n")
        self.store = Store(self.tmp, dt.date(2027, 12, 31))

    def collect(self, day: str, *numbers: int, **over) -> None:
        """그날 모은 논문들. 번호가 클수록 관심사 점수가 낮다."""
        self.store.add_papers([Paper(**{"key": f"MED:{n}", "source": "MED", "pmid": str(n), "title": f"Paper {n}.", "abstract": f"Abstract {n}.",
                                        "day": day, "themes": {"": ThemeMatch(score=20 - n / 10)}, **over}) for n in numbers])

    def rate(self, pid: str, scores: dict[int, int], summaries: tuple[int, ...] = ()) -> None:
        self.store.save_review(pid, {"period": pid, "by": "Claude", "sections": [
            {"theme": "", "scores": {f"MED:{n}": {"score": s, "reason": f"이유 {n}"} for n, s in scores.items()},
             "summaries": {f"MED:{n}": summary() for n in summaries}}]})

    def section(self, pid: str, **kw) -> review.Section:
        return review.build_section(self.store, self.cfg, self.ints.profiles[0], periods.parse_id(pid), **kw)

    @staticmethod
    def keys(sec: review.Section) -> list[int]:
        return [int(p.pmid) for p in sec.candidates]

    def test_picks_are_not_filled_up(self):
        """7점 이상이 모자라도 채우지 않는다. 고른 논문의 요약과, 그 논문들만의 핵심 주제만 묻는다."""
        self.collect("2027-06-03", 1, 2, 3, 4)
        sec = self.section("monthly-2027-07-01")
        data = filled([sec], {"MED:1": 9, "MED:2": 6, "MED:3": 7, "MED:4": 6})
        sd = data["sections"][0]
        sd["summaries"] = {"MED:1": summary(), "MED:3": summary()}
        sd["topics"] = [{"name": "주제", "summary": "요약.", "papers": ["MED:1", "MED:2"]}]
        problems, _ = review.validate(data, [sec], self.cfg, fill=True)
        self.assertEqual(sd["picks"], ["MED:1", "MED:3"])
        self.assertEqual(problems, ["topics 1번째: papers 에 이 주제에 속한 꼭 볼 논문 id 를 적으세요."])
        self.assertEqual(review.validate(data, [sec], self.cfg)[0], [])                  # 이미 온 요약은 받고, 6점 논문은 메일에서 뺀다
        sd["topics"][0]["papers"] = ["MED:1", "MED:3"]
        self.assertEqual(review.validate(data, [sec], self.cfg, fill=True), ([], []))
        self.cfg.monthly = PeriodConfig(True, 3, 10)                                       # papers = "3-10", only_must_read = false 로 바꾼 사람은 3편까지 채운다
        review.validate(data, [sec], self.cfg, fill=True)
        self.assertEqual(sd["picks"], ["MED:1", "MED:3", "MED:2"])

    def test_few_must_reads_need_no_topics(self):
        self.collect("2027-06-03", 1, 2, 3)
        sec = self.section("yearly-2028-01-01")
        data = filled([sec], {"MED:1": 8, "MED:2": 6})
        data["sections"][0]["summaries"] = {"MED:1": summary()}
        self.assertEqual(review.validate(data, [sec], self.cfg, fill=True), ([], []))      # 한 편으로는 묶을 것이 없다
        none = filled([sec], {})
        self.assertEqual(review.validate(none, [sec], self.cfg, fill=True), ([], []))
        self.assertEqual(none["sections"][0]["picks"], [])

    def test_every_must_read_is_a_candidate(self):
        """한 해 동안 꼭 볼 논문이 아무리 많아도 빠뜨리지 않는다. 낮은 점수의 논문은 편수를 정해 둔다."""
        self.cfg.review_candidates, self.cfg.yearly.max_picks = 3, 1
        self.collect("2027-03-03", *range(1, 21))
        self.collect("2027-04-03", 30, 31, 32, 33)
        self.rate("monthly-2027-04-01", {n: 8 if n > 12 else 5 for n in range(1, 21)})
        sec = self.section("yearly-2028-01-01")
        self.assertEqual(self.keys(sec), [*range(13, 21), 30, 31, 32])                     # 8점은 모두, 평가 전인 논문은 관심사 점수 순으로 3편
        self.assertEqual((len(sec.candidates), sec.total), (11, 24))
        self.cfg.yearly.only_must_read = False
        self.assertEqual(self.keys(self.section("yearly-2028-01-01")), [13, 14, 15, 30, 31, 32])

    def test_same_papers_go_once(self):
        """쓰기 시작한 첫 달이 지나면 지난달의 논문이 지난 분기와 지난해의 논문 전부다. 같은 메일을 여러 통 보내지 않는다."""
        longer = ("quarterly-2028-01-01", "halfyearly-2028-01-01", "yearly-2028-01-01")
        self.collect("2027-12-20", 1, 2)
        self.assertEqual(self.keys(self.section("monthly-2028-01-01")), [1, 2])
        for pid in longer:
            sec = self.section(pid)
            self.assertEqual((sec.candidates, sec.same_as.id, sec.total), ([], "monthly-2028-01-01", 2))
        self.cfg.monthly.enabled = False                                                 # 월간을 받지 않으면 그다음으로 짧은 것을 보낸다
        self.assertEqual([x.same_as and x.same_as.kind for x in map(self.section, longer)], [None, "quarterly", "quarterly"])
        self.cfg.monthly.enabled = True
        self.ints = interests.parse("## 키워드\n- piRNA\n## 받을 메일\n- 매일, 주간, 연간\n")
        self.assertIsNone(self.section("yearly-2028-01-01").same_as)
        self.ints = interests.parse("## 키워드\n- piRNA\n")
        self.collect("2027-08-20", 3)                                                     # 그 앞의 논문이 있으면 따로 보낸다
        self.assertEqual([x.same_as and x.same_as.kind for x in map(self.section, longer)], ["monthly", None, "halfyearly"])
        self.assertEqual([s.period.kind for s in review.build_sections(self.store, self.cfg, self.ints, periods.parse_id(longer[1]))], ["halfyearly"])
        self.assertEqual(review.build_sections(self.store, self.cfg, self.ints, periods.parse_id(longer[2])), [])
        self.assertIsNone(self.section("weekly-2027-12-27").same_as)

    def test_preprint_that_was_published(self):
        """프리프린트가 같은 기간에 학술지에 실렸으면 학술지 논문만. 기간이 다르면 그대로 둔다."""
        self.collect("2027-02-03", 1, key="PPR:1", source="PPR", pmid="", preprint=True, title="Small RNAs in C. elegans", themes={"": ThemeMatch(score=19)})
        self.collect("2027-02-03", 2)
        self.collect("2027-09-03", 3, title="Small RNAs in C. Elegans.")
        self.assertEqual([p.key for p in self.section("yearly-2028-01-01").candidates], ["MED:2", "MED:3"])
        self.assertEqual([p.key for p in self.section("monthly-2027-03-01").candidates], ["MED:2", "PPR:1"])

    def test_drafts_of_the_same_morning(self):
        """1월 1일에는 여러 메일을 잇달아 요약한다: 방금 쓴 월간의 점수와 요약을 분기가, 그것을 다시 반기가 이어 쓴다."""
        self.collect("2027-11-03", 1)
        self.collect("2027-12-03", 2)
        folder = self.tmp / "repo" / "review"
        folder.mkdir(parents=True)
        month = {"period": "monthly-2028-01-01", "sections": [{"theme": "", "scores": {"MED:2": {"score": 9, "reason": "한 달을 견준 이유"}},
                                                               "summaries": {"MED:2": summary()}}]}
        (folder / "monthly-2028-01-01.json").write_text(json.dumps(month), encoding="utf-8")
        (folder / "broken.json").write_text("{", encoding="utf-8")
        (folder / "2027-12-31.json").write_text('{"papers": []}', encoding="utf-8")       # 채팅 답 모양은 기록으로 옮긴 뒤에 쓴다
        fresh = review.drafts(self.tmp / "repo")
        self.assertEqual([pid for pid, _ in fresh], ["monthly-2028-01-01"])
        self.assertEqual(self.section("quarterly-2028-01-01").earlier_scores, {})
        sec = self.section("quarterly-2028-01-01", fresh=fresh)
        self.assertEqual(sec.earlier_scores, {"MED:2": {"score": 9, "reason": "한 달을 견준 이유", "from": "monthly-2028-01-01"}})
        self.assertEqual(list(sec.earlier_summaries), ["MED:2"])
        self.assertEqual(review.drafts(self.tmp / "nowhere"), [])

    def test_with_earlier(self):
        """이 메일의 평가에 없는 논문은 앞선 메일의 점수와 요약으로 채운다. 이 메일에서 새로 매긴 것이 먼저다."""
        self.collect("2027-06-03", 1, 2, 3)
        self.rate("weekly-2027-06-07", {1: 9, 2: 8}, summaries=(1, 2))
        sec = self.section("monthly-2027-07-01")
        sd = review.with_earlier(sec, {"theme": "", "scores": {"MED:1": {"score": 6, "reason": "한 달을 견주면 낮음"}, "MED:2": {"skip": True}}})
        self.assertEqual({k: v["score"] for k, v in sd["scores"].items()}, {"MED:1": 6, "MED:2": 8})
        self.assertEqual(list(sd["summaries"]), ["MED:2"])
        self.assertEqual(review.picks_of(sec, sd, self.cfg), ["MED:2"])

    def test_describe(self):
        """요약이 없는 논문은 꼭 볼 논문이 될 수 있는 것만 읽을거리를 준다. 규칙도 함께 알려 준다."""
        self.collect("2027-06-03", 1, 2, 3)
        self.rate("weekly-2027-06-07", {1: 7, 2: 6, 3: 5})
        text = review.describe(self.section("monthly-2027-07-01"), self.store, self.cfg)
        self.assertEqual([f"Abstract {n}." in text for n in (1, 2, 3)], [True, True, False])
        self.assertIn("이 메일에는 7점 이상인 논문만 실립니다", text)
        self.assertIn("편수를 맞추려고 점수를 올리지 마세요", text)


if __name__ == "__main__":
    unittest.main()
