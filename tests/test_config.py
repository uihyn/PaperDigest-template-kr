"""config.toml 읽기: 받는 시각과, 한 통에 실을 최대 논문 수."""

import datetime as dt
import unittest

from paperdigest import config
from paperdigest.config import SUGGESTED, Config, ConfigError
from paperdigest.periods import KINDS


class TimeTest(unittest.TestCase):
    def test_evening(self):
        """저녁에 받는 사람은 send_time 한 줄만 고쳐도 된다. 정기 메일이 AI 를 기다리는 시각은 저절로 그 뒤로."""
        for send, wait, until in (("07:00", "18:00", dt.time(18)), ("17:00", "18:00", dt.time(18)), ("18:00", "18:00", dt.time(22)),
                                  ("19:30", "18:00", dt.time(23, 30)), ("21:00", "18:00", dt.time(23, 59)), ("21:00", "23:00", dt.time(23))):
            cfg = config.parse(f'send_time = "{send}"\n[review]\nwait_until = "{wait}"\n')
            self.assertEqual((cfg.send_time.strftime("%H:%M"), cfg.wait_until), (send, until))


class PapersTest(unittest.TestCase):
    @staticmethod
    def read(text: str) -> dict[str, tuple[int, int, int]]:
        """메일마다 (요약할 논문의 최소, 최대, 한 통에 실을 최대 논문 수)."""
        cfg = config.parse(text)
        return {k: (r.min_picks, r.max_picks, r.max_papers) for k in KINDS for r in [cfg.period(k)]}

    def test_no_limit_at_first(self):
        usual = {"daily": (0, 10, 0), "weekly": (2, 5, 0), "monthly": (3, 10, 0), "quarterly": (10, 10, 0)}
        self.assertEqual(self.read(""), usual)
        self.assertEqual(self.read("".join(f"[{k}]\nmax_papers = 0\n" for k in KINDS)), usual)
        self.assertEqual(self.read('[weekly]\npapers = "1-3"\n[quarterly]\npapers = "8"\n'),
                         {**usual, "weekly": (1, 3, 0), "quarterly": (8, 8, 0)})
        self.assertEqual(config.parse("[daily]\nmax_cards = 9\n").daily_max_cards, 9)

    def test_every_mail_has_its_own_number(self):
        """싣지 않을 논문까지 AI 에게 요약해 달라고 하지 않는다. 최대 논문 수가 더 크면 요약할 수는 그대로."""
        got = self.read('[daily]\nmax_papers = "7"\n[weekly]\nmax_papers = 8\n[quarterly]\nmax_papers = 4\n')      # 따옴표로 감싸도 읽힌다
        self.assertEqual(got, {"daily": (0, 7, 7), "weekly": (2, 5, 8), "monthly": (3, 10, 0), "quarterly": (4, 4, 4)})
        self.assertFalse(Config(daily_summaries=0, daily_max_papers=5).period("daily").enabled)

    def test_suggested_numbers(self):
        """권하는 수대로 정해도 AI 가 요약하는 논문은 줄지 않는다."""
        self.assertEqual(set(SUGGESTED), set(KINDS))
        usual, got = self.read(""), self.read("".join(f"[{k}]\nmax_papers = {n}\n" for k, n in SUGGESTED.items()))
        self.assertEqual(got, {k: (*usual[k][:2], SUGGESTED[k]) for k in KINDS})

    def test_wrong_numbers(self):
        for text, name in (("[daily]\nmax_papers = -1\n", "daily.max_papers"), ('[weekly]\nmax_papers = "많이"\n', "weekly.max_papers"),
                           ("[monthly]\nmax_papers = 500\n", "monthly.max_papers"), ("[daily]\nmax_cards = 0\n", "daily.max_cards")):
            with self.assertRaisesRegex(ConfigError, name):
                config.parse(text)


if __name__ == "__main__":
    unittest.main()
