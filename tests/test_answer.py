"""채팅 답(JSON) 읽기: AI 마다 조금씩 다른 모양을 받아들이고, 못 읽는 답은 까닭을 말한다."""

import json
import unittest

from paperdigest import answer

FULL = {"id": "MED:1", "score": 8, "reason": "이유", "basis": "full_text", "conclusions": ["결론."], "results": ["가.", "나.", "다."],
        "relevance": ["관련성."]}


class ParseTest(unittest.TestCase):
    def one(self, data, name="") -> answer.Answer:
        got = answer.parse(data if isinstance(data, str) else json.dumps(data, ensure_ascii=False), name)
        self.assertEqual(len(got), 1)
        return got[0]

    def test_asked_shape(self):
        a = self.one({"by": "ChatGPT", "period": "daily-2026-12-28", "papers": [FULL, {"id": "PPR:PPR2", "score": 2, "reason": "무관"}]})
        self.assertEqual((a.period, a.by, [p.id for p in a.papers]), ("daily-2026-12-28", "ChatGPT", ["MED:1", "PPR:PPR2"]))
        self.assertEqual(a.papers[0].summary, {"basis": "full_text", "conclusions": ["결론."], "results": ["가.", "나.", "다."],
                                               "relevance": ["관련성."]})
        self.assertIsNone(a.papers[1].summary)

    def test_chat_wrapping(self):
        """앞뒤 인사말, 코드 상자, 끝에 남은 쉼표, 문장 안의 줄바꿈."""
        body = '{"by": "Gemini", "papers": [\n {"id": "MED:1", "score": 8, "reason": "첫 줄\n둘째 줄",},\n]}'
        for text in (body, f"네, 메일용입니다.\n\n```json\n{body}\n```\n더 필요하면 말씀해 주세요.", f"\ufeff아래와 같습니다. {body} 끝."):
            a = self.one(text, "daily-2026-12-28")
            self.assertEqual((a.period, a.by, a.papers[0].reason), ("daily-2026-12-28", "Gemini", "첫 줄 둘째 줄"))

    def test_scores(self):
        for value, want in ((8, 8), (8.0, 8), ("8", 8), ("8/10", 8), ("8점", 8), (7.5, 8), (0, 0), (10, 10)):
            self.assertEqual(self.one({"papers": [{"id": "MED:1", "score": value}]}).papers[0].score, want, value)
        for value in (11, -1, "높음", None, True):
            with self.assertRaises(answer.AnswerError, msg=value):
                answer.parse(json.dumps({"papers": [{"id": "MED:1", "score": value}]}))

    def test_several_mails(self):
        topic = {"name": "주제", "summary": "한 문장.", "papers": ["MED:1"]}
        got = answer.parse(json.dumps({"by": "ChatGPT", "mails": [
            {"period": "daily-2026-12-20", "papers": [FULL]}, {"period": "weekly-2026-12-21", "papers": [], "topics": [topic]},
            {"period": "monthly-2027-01-01", "papers": []}]}))
        self.assertEqual([(a.period, a.by, len(a.papers), len(a.topics)) for a in got],
                         [("daily-2026-12-20", "ChatGPT", 1, 0), ("weekly-2026-12-21", "ChatGPT", 0, 1), ("monthly-2027-01-01", "ChatGPT", 0, 0)])

    def test_other_shapes(self):
        self.assertEqual(self.one([FULL], "daily-2026-12-28").papers[0].score, 8)                        # 바깥 괄호를 빼먹음
        self.assertEqual(self.one({"papers": [{"id": "MED:1", "score": 8, "summary": {"results": "1. 가\n2. 나"}}]})
                         .papers[0].summary["results"], ["가", "나"])                                   # 요약을 따로 묶고 글 하나로 줌
        a = self.one({"period": "weekly-2026-12-21", "by": "Claude", "sections": [
            {"theme": "암", "scores": {"MED:1": {"score": 8, "reason": "이유"}}, "summaries": {"MED:1": {"conclusions": ["결론."]}},
             "topics": [{"name": "주제", "summary": "한 문장.", "papers": ["MED:1"]}]}]})                 # 저장소에서 일하는 AI 의 모양
        self.assertEqual((a.papers[0].theme, a.papers[0].summary["conclusions"], a.topics[0]["theme"]), ("암", ["결론."], "암"))

    def test_too_long(self):
        long = dict(FULL, reason="가" * 1000, conclusions=["나" * 1000] * 9, results=["- 다"] * 9, relevance=["라"] * 9)
        p = self.one({"papers": [long]}).papers[0]
        self.assertEqual((len(p.reason), len(p.summary["conclusions"][0])), (answer.MAX_REASON, answer.MAX_LINE))
        self.assertEqual([len(p.summary[k]) for k in ("conclusions", "results", "relevance")], [3, 5, 2])
        self.assertEqual(p.summary["results"][0], "다")

    def test_unreadable(self):
        for text, why in (("죄송하지만 할 수 없습니다.", "JSON 이 들어 있지 않습니다"), ('{"papers": [{"id": "MED:1", "score": 8', "JSON"),
                          ('{"papers": [{"id": "MED:1", "score": 8, "reason": "그는 "안녕" 했다"}]}', "1번째 줄"),
                          ('{"papers": [{"title": "점수 없음"}]}', "점수가 보이지 않습니다"), ('{"score": 8}', "점수가 보이지 않습니다")):
            with self.assertRaises(answer.AnswerError) as cm:
                answer.parse(text)
            self.assertIn(why, str(cm.exception))

    def test_nothing_to_do(self):
        self.assertEqual(answer.parse('{"papers": []}'), [])


if __name__ == "__main__":
    unittest.main()
