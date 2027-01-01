"""메일 모양: 제목(메일 이름 먼저), 관심사 점수(20점 만점 분수), 관심사 키워드·주목 저자 강조."""

import copy
import datetime as dt
import os
import re
import unittest
from unittest import mock

from paperdigest import periods, render
from paperdigest.ask import Ask
from paperdigest.match import Matcher
from paperdigest.models import Author, Impact, Paper, ThemeMatch
from paperdigest.version import CONTACT, VERSION

from helpers import sample_config, sample_interests, sample_papers


class MarkedTest(unittest.TestCase):
    def test_escape_and_merge(self):
        pats = [re.compile("PRG-1"), re.compile("PRG"), re.compile("piRNA")]
        out = render.marked("<x> PRG-1 & piRNA", pats)
        self.assertEqual(out, f"&lt;x&gt; {render.BOLD}PRG-1</b> &amp; {render.BOLD}piRNA</b>")   # 겹친 곳은 한 번만
        self.assertEqual(render.marked("a < b", []), "a &lt; b")
        self.assertEqual(render.marked("PRG-1 은", pats, on_bold=True), f"{render.MARK}PRG-1</span> 은")   # 굵은 글엔 형광펜

    def test_subject_line(self):
        self.assertEqual(render.subject_line("일일 새 논문", 4, "12월 18일"), "일일 새 논문 4편 · 12월 18일")
        self.assertEqual(render.subject_line("일일 새 논문", 0, "12월 18일", test=True), "[시험] 일일 새 논문 없음 · 12월 18일")
        self.assertEqual(render.subject_line("주간 주목 논문", 3, "12월 14~20일", "미토파지"),
                         "주간 주목 논문 3편 · 12월 14~20일 · 미토파지")


class AuthorsTest(unittest.TestCase):
    """저자 이름 옆 번호와 그 아래 소속 줄."""

    @staticmethod
    def paper(n: int, places: dict[int, list[int]], texts: list[str]) -> Paper:
        return Paper(key="MED:1", affiliations=texts,
                     authors=[Author(last=f"A{i}", initials="X", places=places.get(i, [])) for i in range(n)])

    @staticmethod
    def plain(html: str) -> str:
        html = re.sub(r"<sup[^>]*>([^<]*)</sup>", r"^\1", html.replace("</div>", "\n"))
        return re.sub(r"<[^>]+>", "", html).strip()

    def test_numbers(self):
        p = self.paper(3, {0: [0], 1: [0, 1], 2: [1]}, ["Yale University, USA", "Lab of <b>, Kyoto University, Japan"])
        self.assertEqual(self.plain(render.authors_html(p, [])),
                         "A0 X^1, A1 X^1,2, A2 X^2\n^1 Yale University, USA · ^2 Kyoto University, Japan")
        self.assertEqual(render.authors_text(p), ["저자: A0 X [1], A1 X [1,2], A2 X [2]",
                                                  "소속: [1] Yale University, USA; [2] Kyoto University, Japan"])

    def test_one_place_and_none(self):
        one = self.paper(2, {0: [0], 1: [0]}, ["Yale University, USA"])
        self.assertEqual(self.plain(render.authors_html(one, [])), "A0 X, A1 X\nYale University, USA")      # 모두 같으면 번호 없이
        some = self.paper(2, {1: [0]}, ["Yale University, USA"])
        self.assertEqual(self.plain(render.authors_html(some, [])), "A0 X, A1 X^1\n^1 Yale University, USA")
        self.assertEqual(self.plain(render.authors_html(self.paper(2, {}, []), [])), "A0 X, A1 X")
        self.assertEqual((render.authors_html(self.paper(0, {}, []), []), render.authors_text(self.paper(0, {}, []))), ("", []))

    def test_long_list_shows_places_of_shown_authors(self):
        texts = [f"{n} University, USA" for n in ("Yale", "Duke", "Brown")]
        p = self.paper(12, {**{i: [0] for i in range(11)}, 5: [1], 7: [2], 11: [1, 0]}, texts)
        hits = [i == 7 for i in range(12)]                                    # 주목 저자는 가운데에 있어도 보인다
        self.assertEqual(self.plain(render.authors_html(p, hits)),
                         "A0 X^1, A1 X^1, A2 X^1 … A7 X^2 … A10 X^1, A11 X^3,1 (12명)\n"
                         "^1 Yale University, USA · ^2 Brown University, USA · ^3 Duke University, USA")
        self.assertIn('<b style="color:#b4235a;">A7 X</b>', render.authors_html(p, hits))
        many = self.paper(8, {i: [i] for i in range(8)}, [f"University of Place{chr(65 + i)}, USA" for i in range(8)])
        self.assertTrue(self.plain(render.authors_html(many, [])).endswith("· 외 2곳"))


class ImpactTest(unittest.TestCase):
    @staticmethod
    def note(*impacts: Impact | None, day=dt.date(2026, 12, 26)) -> str:
        papers = [Paper(key=str(i), journal="Genes Dev", impact=x) for i, x in enumerate(impacts)]
        return re.sub(r"<[^>]+>", "", render.impact_note(papers, day))

    def test_note_says_what_the_numbers_are(self):
        official, old, guess = Impact("7.4", 2025), Impact("6.0", 2024), Impact("3.7")
        self.assertEqual(self.note(None), "")
        self.assertEqual(self.note(official, None), "IF · 2025년 공식 값 (Journal Impact Factor)")
        self.assertIn("2024~2025년 공식 값", self.note(official, old))
        self.assertIn("2025년 공식 값 (Journal Impact Factor). '추정 IF'는", self.note(official, guess))
        self.assertTrue(self.note(guess).startswith("IF · '추정 IF'는"))
        self.assertNotIn("새 IF 가 나왔으니", self.note(official))
        self.assertIn("새 IF 가 나왔으니 AI 에게 '학술지-IF.md 를 올해 IF 로 고쳐 줘'", self.note(official, day=dt.date(2027, 7, 15)))
        self.assertNotIn("새 IF 가 나왔으니", self.note(guess, day=dt.date(2027, 7, 15)))


class MailTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = sample_config()
        cls.profile = sample_interests().profiles[0]
        m = Matcher(cls.profile)
        cls.papers = []
        for p in sample_papers():
            tm = m.evaluate(p)
            if tm:
                p.themes[""] = tm
                cls.papers.append(p)

    def test_daily(self):
        n = len(self.papers)
        mail = render.daily(self.papers, self.profile, self.cfg, dt.date(2026, 12, 18), "12월 21일 (월) 주간 주목 논문")
        self.assertEqual(mail.subject, f"일일 새 논문 {n}편 · 12월 18일")
        self.assertIn("12월 18일 (금) · 일일 새 논문", mail.html)
        self.assertRegex(mail.html, r"관심사 점수 1\d/20")
        self.assertNotRegex(mail.html, r"관심사 점수 [\d.]+<")                        # 분모 없는 점수는 없음
        self.assertIn(f"{render.MARK}PRG-1</span> tolerates", mail.html)              # 제목의 관심사 키워드
        self.assertIn(f"{render.BOLD}MUT-16</b>", mail.html)                          # 주요 결과 문장의 관심사 키워드
        self.assertRegex(mail.text, r"관심사 점수 \d+/20")
        empty = render.daily([], self.profile, self.cfg, dt.date(2026, 12, 18), test=True)
        self.assertEqual(empty.subject, "[시험] 일일 새 논문 없음 · 12월 18일")

    def reviewed(self, first: int, second: int, summaries: int = 2, noted: bool = False, by: tuple = ("Claude", "Claude"), **kw):
        """시험 논문 두 편을 AI 가 평가한 것처럼 만든 매일 메일 (noted=False 면 주목 저자가 없는 논문으로)."""
        papers = copy.deepcopy(self.papers)
        for p in papers:
            p.themes[""].noted = p.themes[""].noted if noted else []
        body = {"basis": "abstract", "conclusions": ["PRG-1 은 불일치를 허용한다."], "results": ["piRNA 결과."],
                "relevance": ["주장 1 을 지지한다."]}
        self.assertEqual(len(papers), 2)
        reviews = {p.key: {"score": s, "reason": f"이유 {s}", "summary": body if i < summaries and (s >= 4 or noted) else None, "by": who}
                   for i, (p, s, who) in enumerate(zip(papers, (first, second), by))}
        return render.daily(papers, self.profile, self.cfg, dt.date(2026, 12, 18), "12월 21일 (월) 주간 주목 논문",
                            reviews=reviews, **kw)

    def test_daily_reviewed(self):
        mail = self.reviewed(9, 5)
        self.assertEqual(mail.subject, "일일 새 논문 2편 · 12월 18일")                     # 제목은 요약이 있든 없든 같음
        html = mail.html
        self.assertLess(html.index("⭐ 꼭 볼 논문"), html.index("📌 관련 논문"))
        self.assertIn("Claude 9/10", html)
        self.assertIn(f"{render.MARK}PRG-1</span> 은 불일치를 허용한다.", html)
        self.assertIn("요약 근거: 초록 (Claude 요약)", html)
        self.assertNotIn("AI 요약 아님", html)
        self.assertIn("12월 21일 (월) 주간 주목 논문 메일에서 모두 견줘 다시 고릅니다", html)
        self.assertIn('opacity:0;">PRG-1 은 불일치를 허용한다. / ', html)                  # 받은편지함 미리보기는 결론부터
        self.assertIn("   ◆ PRG-1 은 불일치를 허용한다.", mail.text)

    def test_any_ai(self):
        """점수 앞, 요약 근거, 설명, 꼬리말에 평가한 AI 의 이름이 그대로 나온다."""
        mail = self.reviewed(9, 5, by=("ChatGPT", "ChatGPT"))
        for text in ("ChatGPT 9/10", "초록 (ChatGPT 요약)", "점수·결론·관련성은 ChatGPT 가", "ChatGPT 평가가 높은 순",
                     "<b>평가·요약</b> · ChatGPT · 10점 만점", "내 연구와의 관련성", "<b>평가</b> · 이유 9"):
            self.assertIn(text, mail.html)
        self.assertIn("ChatGPT 9/10", mail.text)
        self.assertNotIn("Claude", mail.html + mail.text)
        self.assertIn("점수·결론·관련성은 Gemini·Claude 가", self.reviewed(9, 5, by=("Gemini", "Claude")).html)     # 며칠 치를 모아 보낼 때

    def test_daily_again(self):
        """요약 없이 나간 뒤에 온 채팅 답: 제목과 맨 위 한 줄로 요약본임을 알린다."""
        mail = self.reviewed(9, 5, by=("Gemini", "Gemini"), again=True)
        self.assertEqual(mail.subject, "일일 새 논문 요약본 2편 · 12월 18일")
        self.assertIn("요약 없이 먼저 보낸 메일의 <b>요약본</b>입니다. 그 뒤에 온 Gemini 의 답을", mail.html)

    def test_ask_box(self):
        """요약 없이 나가는 메일: 첨부 파일을 채팅에 올리는 법과, 답을 메일로도 받는 법."""
        ask = Ask("papers-for-ai-daily-2026-12-18.txt", "부탁 글", "https://github.com/o/r/new/main?filename=review/daily-2026-12-18.json")
        daily = render.daily(self.papers, self.profile, self.cfg, dt.date(2026, 12, 18), "12월 21일 (월) 주간 주목 논문", ask=ask)
        week = render.periodic(periods.parse_id("weekly-2026-12-21"), self.profile, self.cfg, self.papers, None, [], ask=ask)
        for mail in (daily, week):
            self.assertEqual(mail.attachments, [(ask.name, "부탁 글".encode(), "text/plain")])
            for text in (ask.name, "첨부 파일에 적힌 대로 해 줘", "메일용으로 줘"):
                self.assertIn(text, mail.html)
                self.assertIn(text, mail.text)
            self.assertIn('href="https://github.com/o/r/new/main?filename=review/daily-2026-12-18.json"', mail.html)
        self.assertIn("한 주의 논문은 12월 21일 (월) 주간 주목 논문 메일에서 다시 추려 보냅니다", daily.html)
        unknown = render.daily(self.papers, self.profile, self.cfg, dt.date(2026, 12, 18), ask=Ask(ask.name, "글", ""))
        self.assertNotIn("메일용으로 줘", unknown.html + unknown.text)                     # 저장소 주소를 모르면 붙여 넣기는 권하지 않음
        plain = render.daily(self.papers, self.profile, self.cfg, dt.date(2026, 12, 18))
        self.assertEqual((plain.attachments, "AI 요약 받기" in plain.html), ([], False))

    def test_impact_and_places_everywhere(self):
        """카드·한 줄 목록·글자만 있는 판에 모두 IF 가 보이고, 소속은 저자를 보이는 곳에 (채팅용 첨부 파일은 test_ask.py)."""
        papers = copy.deepcopy(self.papers)
        papers[0].impact = Impact("15.0", 2025)
        week = periods.parse_id("weekly-2026-12-21")
        fallback = render.periodic(week, self.profile, self.cfg, papers, None, [])
        sec = {"theme": "", "scores": {p.key: {"score": 3, "reason": "이유"} for p in papers}}
        listed = render.periodic(week, self.profile, self.cfg, papers, sec, [])       # 모두 '다음 순위 논문' 한 줄로
        daily = render.daily(papers, self.profile, self.cfg, dt.date(2026, 12, 18))
        for text in (daily.html, daily.text, fallback.html, fallback.text):
            self.assertIn("IF 15.0", text)
            self.assertIn("University of Chicago, USA", text)
        self.assertIn("<i>Nucleic Acids Res</i> · IF 15.0 · 이유", listed.html)
        for mail in (daily, fallback, listed):
            self.assertIn("2025년 공식 값", mail.html)

    def test_daily_order_follows_review(self):
        mail = self.reviewed(2, 8)                                                   # 관심사 점수가 높아도 무관하면 아래로
        first, second = (p.title for p in self.papers)
        self.assertLess(mail.text.index(second), mail.text.index(first))
        self.assertIn("키워드만 겹친 논문 1편", mail.html)
        self.assertIn("<b>2/10</b>", mail.html)
        self.assertIn("이유 2", mail.html)
        self.assertIn("꼭 볼 논문 1편", mail.html)
        self.assertIn("꼭 볼 논문 없음", self.reviewed(3, 5).html)

    def test_daily_noted_author_stays_visible(self):
        """주목 저자의 논문은 주제가 달라 점수가 낮아도 카드로 남는다 (꼭 볼·관련 논문 다음에)."""
        html = self.reviewed(2, 8, noted=True).html
        self.assertLess(html.index("⭐ 꼭 볼 논문"), html.index("👤 주목 저자의 다른 논문"))
        self.assertIn("Claude 2/10", html)
        self.assertNotIn("키워드만 겹친 논문", html)

    def test_daily_partly_reviewed(self):
        mail = self.reviewed(9, 6, summaries=1)                                        # 요약 편수를 넘긴 논문: 점수와 초록 발췌
        self.assertIn("Claude 6/10", mail.html)
        self.assertIn("이유 6", mail.html)
        self.assertIn("초록 발췌 (AI 요약 아님)", mail.html)
        key = self.papers[0].key
        one = render.daily(self.papers, self.profile, self.cfg, dt.date(2026, 12, 18),
                           reviews={key: {"score": 8, "reason": "이유", "summary": None, "by": "Claude"}})
        self.assertIn("아직 평가 전인 논문", one.html)                                     # 며칠 치를 모아 보낼 때

    def test_daily_missing_summary_note(self):
        def html(missing):
            return render.daily(self.papers, self.profile, self.cfg, dt.date(2026, 12, 18), missing=missing).html
        self.assertIn("오늘은 Gemini 요약이 제시간에 오지 않아", html("Gemini"))
        self.assertNotIn("제시간에 오지 않아", html(""))

    def test_periodic(self):
        week = periods.parse_id("weekly-2026-12-21")
        key = self.papers[0].key
        sec = {"theme": "", "scores": {p.key: {"score": 8, "reason": "PRG-1 표적 규칙"} for p in self.papers},
               "summaries": {key: {"conclusions": ["PRG-1 은 불일치를 허용한다."], "results": ["piRNA 결과."],
                                   "relevance": ["22G-RNA 와 이어진다."]}}}
        mail = render.periodic(week, self.profile, self.cfg, self.papers, sec, [key])
        self.assertEqual(mail.subject, "주간 주목 논문 1편 · 12월 14~20일")
        self.assertIn("12월 21일 (월) · 주간 주목 논문", mail.html)
        self.assertIn(f"{render.MARK}PRG-1</span> 은 불일치를 허용한다.", mail.html)   # AI 가 쓴 결론
        self.assertIn(f"{render.BOLD}piRNA</b> 결과.", mail.html)
        self.assertIn(f"{render.BOLD}22G-RNA</b> 와 이어진다.", mail.html)
        self.assertIn(f"{render.BOLD}PRG-1</b> 표적 규칙", mail.html)                 # 평가 이유

        fallback = render.periodic(week, self.profile, self.cfg, self.papers, None, [])
        self.assertEqual(fallback.subject, f"주간 주목 논문 후보 {min(len(self.papers), 5)}편 · 12월 14~20일")
        self.assertIn("주간 주목 논문 후보", fallback.html)
        self.assertIn("AI 요약 없이 관심사 점수로 고른 후보입니다", fallback.html)
        waited = render.periodic(week, self.profile, self.cfg, self.papers, None, [], by="Gemini")
        self.assertIn("Gemini 요약이 18:00까지 오지 않아", waited.html)                     # 늘 오던 요약을 저녁까지 기다린 때

        quarter = periods.parse_id("quarterly-2027-01-01")
        none = render.periodic(quarter, self.profile, self.cfg, self.papers, {"theme": "", "scores": {}}, [])
        self.assertEqual(none.subject, "분기 주목 논문 없음 · 2026년 4분기")
        month = periods.parse_id("monthly-2027-01-01")
        self.assertEqual(render.periodic(month, self.profile, self.cfg, self.papers, sec, [key], test=True).subject,
                         f"[시험] 월간 주목 논문 {len(self.papers)}편 · 2026년 12월")           # 제목만 보이는 꼭 볼 논문도 센다


class OrderTest(unittest.TestCase):
    """점수가 높은 논문부터 싣는다. 처음에는 모두 싣고, 최대 논문 수(max_papers)를 정하면 거기서 끊는다."""

    DAY = dt.date(2026, 12, 18)
    WEEK = periods.parse_id("weekly-2026-12-21")

    def setUp(self):
        self.cfg = sample_config()
        self.profile = sample_interests().profiles[0]

    @staticmethod
    def papers(*scores: float, noted: tuple[int, ...] = ()) -> list[Paper]:
        """관심사 점수가 scores 인 논문들. 제목은 '논문 <몇 번째>.', noted 는 주목 저자의 논문."""
        return [Paper(key=f"MED:{i}", source="MED", pmid=str(i), title=f"논문 {i}.", abstract=f"초록 {i}.", journal="Genes Dev",
                      themes={"": ThemeMatch(score=s, labels=["piRNA"], noted=["Craig C. Mello"] if i in noted else [])})
                for i, s in enumerate(scores, 1)]

    @staticmethod
    def shown(text: str) -> list[int]:
        """메일 글에 나오는 논문의 차례."""
        return [int(n) for n in dict.fromkeys(re.findall(r"논문 (\d+)\.", text))]

    @staticmethod
    def rated(papers: list[Paper], *scores: int, summaries: int = 0) -> dict[str, dict]:
        body = {"basis": "abstract", "conclusions": ["결론."], "results": ["결과."], "relevance": ["관련성."]}
        return {p.key: {"score": s, "reason": f"이유 {p.pmid}", "summary": body if i < summaries else None, "by": "Claude"}
                for i, (p, s) in enumerate(zip(papers, scores))}

    def daily(self, papers, most: int = 0, **kw):
        self.cfg.daily_max_papers = most
        return render.daily(papers, self.profile, self.cfg, self.DAY, **kw)

    def test_interest_score_order(self):
        """요약이 없는 날: 주목 저자도 묶음도 따로 없이 점수 순. 3점 미만은 맨 아래에 제목만."""
        mail = self.daily(self.papers(6, 12, 2, 9, 9.4, 3, noted=(1,)))
        self.assertEqual((self.shown(mail.text), self.shown(mail.html)), ([2, 5, 4, 1, 6, 3],) * 2)
        self.assertNotIn("주목 저자의", mail.html)
        self.assertIn("그 밖에 관심사가 조금 겹친 논문 1편", mail.html)
        self.assertEqual(re.findall(r">#(\d)</div>", mail.html), list("12345"))                # 카드 번호는 순위
        self.assertNotIn("뺐습니다", mail.html + mail.text)

    def test_all_papers_without_a_limit(self):
        """제한이 없으면 카드로 다 보이지 못한 논문도 제목은 모두 나온다. 아주 많을 때만 제목도 60편까지."""
        papers = self.papers(*(20 - i / 10 for i in range(90)))
        self.cfg.daily_max_cards = 4
        mail = self.daily(papers[:30])
        self.assertEqual((mail.subject, self.shown(mail.html)), ("일일 새 논문 30편 · 12월 18일", list(range(1, 31))))
        self.assertIn("그 밖의 논문 26편", mail.html)
        self.assertNotIn("뺐습니다", mail.html + mail.text)
        many = self.daily(papers)
        self.assertEqual((self.shown(many.html), self.shown(many.text)), (list(range(1, 65)), list(range(1, 91))))
        self.assertIn("그 밖의 논문 86편 가운데 60편", many.html)
        rated = self.daily(papers[:9], reviews=self.rated(papers, 9, 8, 7, 6, 5, 4, 3, 2, 1))
        self.assertIn("그 밖의 논문 5편", rated.html)                                     # 관련 논문(4~6점)도 카드 자리가 없으면 제목만

    def test_cut_at_most_papers(self):
        mail = self.daily(self.papers(6, 12, 2, 9, 9.4, 3, noted=(1,)), most=3)
        self.assertEqual(mail.subject, "일일 새 논문 3편 · 12월 18일")
        self.assertEqual((self.shown(mail.text), self.shown(mail.html)), ([2, 5, 4],) * 2)
        self.assertIn(">새 논문 3편</div>", mail.html)
        self.assertRegex(mail.html, r"새로 들어온 관심 논문 6편 가운데 <b[^>]*>3편</b> · 관심사 점수\(20점 만점\)가 높은 순")
        for text in (mail.html, mail.text):
            self.assertIn("한 통에 최대 3편까지만 실어서, 점수가 낮은 3편은 뺐습니다 (주목 저자 1편 포함).", text)
        titles = self.daily(self.papers(6, 2, 2, 1), most=2)                                    # 제목만 보이는 논문도 센다
        self.assertEqual(self.shown(titles.html), [1, 2])
        self.assertIn("점수가 낮은 2편은 뺐습니다.", titles.html)

    def test_cut_by_ai_score(self):
        """AI 가 평가한 날은 AI 점수 순. 제목 줄의 꼭 볼 논문 수는 실은 것만 센다."""
        papers = self.papers(12, 11, 10, 9, 8, 7, noted=(6,))
        mail = self.daily(papers, reviews=self.rated(papers, 2, 8, 5, 9, 7, 1))
        self.assertEqual(self.shown(mail.text), [4, 2, 5, 3, 6, 1])                              # 6: 주목 저자, 1: 키워드만 겹침
        self.assertIn("꼭 볼 논문 3편 · Claude 평가가 높은 순", mail.html)
        cut = self.daily(papers, most=2, reviews=self.rated(papers, 2, 8, 5, 9, 7, 1))
        self.assertEqual((self.shown(cut.text), self.shown(cut.html)), ([4, 2],) * 2)
        self.assertIn("꼭 볼 논문 2편 · Claude 평가가 높은 순", cut.html)
        self.assertIn("점수가 낮은 4편은 뺐습니다 (꼭 볼 논문 점수 1편, 주목 저자 1편 포함).", cut.text)

    def test_periodic(self):
        """정기 메일: 꼭 볼 논문은 카드로, 나머지는 다음 점수부터 제목만. 최대 논문 수를 정했으면 남은 자리만큼만 싣고 그다음은 뺀다."""
        papers = self.papers(7, 8, 9, 10, 11, 12, 13)
        sec = {"theme": "", "scores": self.rated(papers, 8, 3, 7, 6, 2, 9, 5), "summaries": {}}
        everything = render.periodic(self.WEEK, self.profile, self.cfg, papers, sec, ["MED:6", "MED:1", "MED:3"], by="Claude")
        self.assertEqual((everything.subject, self.shown(everything.html)), ("주간 주목 논문 3편 · 12월 14~20일", [6, 1, 3, 4, 7, 2, 5]))
        self.assertIn("함께 평가한 논문 4편", everything.html)
        waiting = render.periodic(self.WEEK, self.profile, self.cfg, papers, None, [])           # AI 요약이 없으면 관심사 점수 순
        self.assertEqual((waiting.subject, self.shown(waiting.html)), ("주간 주목 논문 후보 5편 · 12월 14~20일", [7, 6, 5, 4, 3, 2, 1]))
        self.assertIn("다음 순위 후보 2편", waiting.html)
        self.assertNotIn("뺐습니다", everything.html + everything.text + waiting.html + waiting.text)

        self.cfg.weekly.max_papers = 5
        mail = render.periodic(self.WEEK, self.profile, self.cfg, papers, sec, ["MED:6", "MED:1", "MED:3"], by="Claude")
        self.assertEqual((mail.subject, self.shown(mail.html)), ("주간 주목 논문 3편 · 12월 14~20일", [6, 1, 3, 4, 7]))
        self.assertIn("함께 평가한 논문 2편", mail.html)
        for text in (mail.html, mail.text):
            self.assertIn("한 통에 최대 5편까지만 실어서, 점수가 낮은 2편은 뺐습니다.", text)
        self.cfg.weekly.max_papers = 6
        self.assertIn("다음 순위 후보 1편", render.periodic(self.WEEK, self.profile, self.cfg, papers, None, []).html)      # 카드 5편과 제목 1편
        self.cfg.weekly.max_papers = 2
        few = render.periodic(self.WEEK, self.profile, self.cfg, papers, sec, ["MED:6", "MED:1"], by="Claude")
        self.assertEqual(self.shown(few.html), [6, 1])
        self.assertIn("점수가 낮은 5편은 뺐습니다 (꼭 볼 논문 점수 1편 포함).", few.html)
        candidates = render.periodic(self.WEEK, self.profile, self.cfg, papers, None, [])
        self.assertEqual((candidates.subject, self.shown(candidates.html)), ("주간 주목 논문 후보 2편 · 12월 14~20일", [7, 6]))
        self.assertIn("점수가 낮은 5편은 뺐습니다.", candidates.html)

    def test_must_read_papers_only(self):
        """월간부터는 꼭 볼 논문만 싣는다: 요약 카드 다음의 제목도 7점 이상만 나오고, 핵심 주제에서도 그 밖의 논문은 빠진다."""
        papers = self.papers(7, 8, 9, 10, 11, 12, 13)
        topics = [{"name": "함께 묶은 주제", "summary": "요약 하나.", "papers": ["MED:6", "MED:2", "MED:3"]},
                  {"name": "낮은 논문의 주제", "summary": "요약 둘.", "papers": ["MED:4", "MED:5"]}]
        sec = {"theme": "", "scores": self.rated(papers, 8, 3, 7, 6, 2, 9, 7), "summaries": {}, "topics": topics}
        for pid, when in (("monthly-2027-01-01", "월간 주목 논문 4편 · 2026년 12월"), ("quarterly-2027-01-01", "분기 주목 논문 4편 · 2026년 4분기"),
                          ("halfyearly-2027-01-01", "반기 주목 논문 4편 · 2026년 하반기"), ("yearly-2027-01-01", "연간 주목 논문 4편 · 2026년")):
            mail = render.periodic(periods.parse_id(pid), self.profile, self.cfg, papers, sec, ["MED:6", "MED:1"], by="Claude", total=30)
            self.assertEqual((mail.subject, self.shown(mail.text), sorted(self.shown(mail.html))), (when, [6, 1, 7, 3], [1, 3, 6, 7]))
        self.assertIn("2026년에 모은 관심 논문 30편 가운데 Claude 가 7점 이상으로 평가한 논문만 실었습니다.", mail.html)
        self.assertIn(">지난해 꼭 볼 논문 4편</div>", mail.html)
        self.assertIn("그 밖의 꼭 볼 논문 2편", mail.html)
        self.assertIn("함께 묶은 주제", mail.html)
        self.assertNotIn("낮은 논문의 주제", mail.html)
        self.assertIn("7점 이상인 논문만, 요약은 최대 10편", mail.html)
        self.assertNotIn("평가하지 않은", mail.html)

        self.cfg.yearly.max_papers = 3
        cut = render.periodic(periods.parse_id("yearly-2027-01-01"), self.profile, self.cfg, papers, sec, ["MED:6", "MED:1"], by="Claude")
        self.assertEqual((cut.subject, self.shown(cut.text)), ("연간 주목 논문 3편 · 2026년", [6, 1, 7]))
        self.assertIn("점수가 낮은 1편은 뺐습니다 (꼭 볼 논문 점수 1편 포함).", cut.text)
        self.cfg.yearly.only_must_read, self.cfg.yearly.max_papers = False, 0                        # 바꾼 사람의 메일은 예전 모양
        full = render.periodic(periods.parse_id("yearly-2027-01-01"), self.profile, self.cfg, papers, sec, ["MED:6", "MED:1"], by="Claude")
        self.assertEqual((full.subject, sorted(self.shown(full.html))), ("연간 주목 논문 2편 · 2026년", list(range(1, 8))))

    def test_no_must_read_paper(self):
        """꼭 볼 논문이 없으면 없다고만 알린다. AI 가 평가하지 않은 논문이 있으면 그 수도."""
        month, papers = periods.parse_id("monthly-2027-01-01"), self.papers(9, 8, 7)
        none = render.periodic(month, self.profile, self.cfg, papers, {"theme": "", "scores": self.rated(papers, 6, 5)}, [], by="Claude")
        self.assertEqual((none.subject, self.shown(none.html + none.text)), ("월간 주목 논문 없음 · 2026년 12월", []))
        for part in (">지난달 꼭 볼 논문 없음</div>", "2026년 12월 관심 논문 3편을 Claude 가 평가해 골랐습니다.",
                     "이번에는 7점 이상인 논문이 없어 실을 논문이 없습니다.", "Claude 가 평가하지 않은 논문 1편은 싣지 않았습니다."):
            self.assertIn(part, none.html)
        self.assertIn("(관심 논문 3편 중) Claude 가 평가하지 않은 논문 1편은 싣지 않았습니다.", none.text)

    def test_candidates_of_the_long_mails(self):
        """AI 요약이 없을 때: 꼭 볼 논문만 싣는 메일은 관심사 점수가 높은 순으로 10편만 보인다 (나머지 제목은 없음)."""
        papers = self.papers(*range(20, 7, -1))
        year = render.periodic(periods.parse_id("yearly-2027-01-01"), self.profile, self.cfg, papers, None, [], total=200)
        self.assertEqual((year.subject, self.shown(year.html), self.shown(year.text)),
                         ("연간 주목 논문 후보 10편 · 2026년", list(range(1, 11)), list(range(1, 11))))
        self.assertIn("2026년 관심 논문 200편 가운데 관심사 점수가 높은 순입니다.", year.html)
        self.assertIn("점수가 높은 순, 최대 10편", year.html)
        for word in ("다음 순위 후보", "뺐습니다"):
            self.assertNotIn(word, year.html + year.text)
        self.cfg.yearly.max_papers = 4
        self.assertEqual(self.shown(render.periodic(periods.parse_id("yearly-2027-01-01"), self.profile, self.cfg, papers, None, []).html), [1, 2, 3, 4])

    def test_more_papers_after_the_summaries(self):
        """요약이 온 뒤에 요약할 편수를 늘리면 요약이 없는 논문은 초록에서 고른 문장으로 보인다."""
        papers = self.papers(9, 8)
        sec = {"theme": "", "scores": self.rated(papers, 9, 8), "summaries": {"MED:1": self.rated(papers, 9, summaries=1)["MED:1"]["summary"]}}
        html = render.periodic(self.WEEK, self.profile, self.cfg, papers, sec, ["MED:1", "MED:2"], by="Claude").html
        self.assertIn("초록 (Claude 요약)", html)
        self.assertIn("초록 발췌 (AI 요약 아님)", html)
        self.assertIn("Claude 8/10", html)
        self.assertIn("이유 2", html)

    def test_where_to_change_it(self):
        """메일 맨 아래에 지금의 최대 논문 수와, 내 저장소의 설정을 바꾸는 화면을 여는 버튼. GitHub 밖에서 돌면 고칠 파일을 알린다."""
        def mails():
            papers = self.papers(9)
            return ((self.daily(papers, most=8), "최대 8편"), (self.daily(papers), "제한 없음"),
                    (render.periodic(self.WEEK, self.profile, self.cfg, papers, None, []), "제한 없음"))

        url = "https://uihyn.github.io/PaperDigest-template-kr/#settings/o/r"
        with mock.patch.dict(os.environ, {"GITHUB_SERVER_URL": "https://github.com", "GITHUB_REPOSITORY": "o/r"}):
            for mail, most in mails():
                self.assertIn(f"<b>논문 수</b> · 점수가 높은 순, {most}<", mail.html)
                self.assertRegex(mail.html, rf'<a href="{re.escape(url)}" [^>]*>설정 바꾸기</a>')
                self.assertRegex(mail.text, rf"\n\n설정 바꾸기 [^\n]*: {re.escape(url)}\nPaperDigest 가 [^\n]+\n왜 그런지 보기: \S+\nPaperDigest · 버전 [\d.]+ · 제작자 연락처 \S+$")
        for server in ("", "https://git.example.com"):
            with mock.patch.dict(os.environ, {"GITHUB_SERVER_URL": server, "GITHUB_REPOSITORY": "o/r"}):
                for mail, _ in mails():
                    self.assertIn("<b>설정 바꾸기</b> · 저장소의 관심사.md (관심사), config.toml", mail.html)
                    self.assertNotIn("설정 바꾸기", mail.text)
                    self.assertTrue(mail.text.endswith(f"/#privacy\nPaperDigest · 버전 {VERSION.replace('-', '.')} · 제작자 연락처 {CONTACT}"))
                    self.assertRegex(mail.html, rf'버전 {VERSION.replace("-", ".")} · 제작자 연락처 <a href="mailto:{re.escape(CONTACT)}[?"]')


if __name__ == "__main__":
    unittest.main()
