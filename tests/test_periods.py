import datetime as dt
import unittest

from paperdigest import config, periods

from helpers import sample_config

D = dt.date


class PeriodTest(unittest.TestCase):
    def test_ranges(self):
        w = periods.weekly(D(2026, 12, 21))
        self.assertEqual((w.start, w.end, w.id), (D(2026, 12, 14), D(2026, 12, 20), "weekly-2026-12-21"))
        self.assertEqual(periods.parse_id(w.id), w)
        for pid, start, end in (("monthly-2027-01-01", D(2026, 12, 1), D(2026, 12, 31)), ("monthly-2028-03-01", D(2028, 2, 1), D(2028, 2, 29)),
                                ("quarterly-2027-01-01", D(2026, 10, 1), D(2026, 12, 31)), ("quarterly-2027-04-01", D(2027, 1, 1), D(2027, 3, 31)),
                                ("halfyearly-2027-07-01", D(2027, 1, 1), D(2027, 6, 30)), ("halfyearly-2028-01-01", D(2027, 7, 1), D(2027, 12, 31)),
                                ("yearly-2028-01-01", D(2027, 1, 1), D(2027, 12, 31))):
            p = periods.parse_id(pid)
            self.assertEqual((p.id, p.start, p.end), (pid, start, end))
            self.assertEqual((p.contains(start.isoformat()), p.contains(p.send_date.isoformat())), (True, False))      # 받는 날 모은 논문은 다음 메일에

    def test_due(self):
        cfg = sample_config()
        self.assertEqual([p.kind for p in periods.due_on(D(2026, 12, 21), cfg)], ["weekly"])
        self.assertEqual([p.kind for p in periods.due_on(D(2026, 12, 22), cfg)], [])
        for day, kinds in ((D(2027, 1, 1), ["monthly", "quarterly", "halfyearly", "yearly"]), (D(2027, 2, 1), ["weekly", "monthly"]),
                           (D(2027, 4, 1), ["monthly", "quarterly"]), (D(2027, 7, 1), ["monthly", "quarterly", "halfyearly"]),
                           (D(2027, 10, 1), ["monthly", "quarterly"]), (D(2027, 7, 2), [])):
            self.assertEqual([p.kind for p in periods.due_on(day, cfg)], kinds)                                    # 짧은 기간부터
        fewer = config.parse("[monthly]\nenabled = false\n[yearly]\nenabled = false\n")
        self.assertEqual([p.kind for p in periods.due_on(D(2027, 1, 1), fewer)], ["quarterly", "halfyearly"])
        thursday = config.parse('[weekly]\nweekday = "목"\n')
        self.assertEqual([p.kind for p in periods.due_on(D(2026, 12, 24), thursday)], ["weekly"])

    def test_recent(self):
        cfg = sample_config()
        ids = [p.id for p in periods.recent(D(2026, 12, 23), cfg, back=6, ahead=0)]
        self.assertEqual(ids, ["weekly-2026-12-21"])
        ids = [p.id for p in periods.recent(D(2026, 12, 31), cfg, back=0, ahead=1)]
        self.assertEqual(ids, ["monthly-2027-01-01", "quarterly-2027-01-01", "halfyearly-2027-01-01", "yearly-2027-01-01"])

    def test_mail_names(self):
        w = periods.weekly(D(2026, 12, 21))
        self.assertEqual((w.mail_name, w.short_label), ("주간 주목 논문", "12월 14~20일"))
        self.assertEqual(periods.weekly(D(2027, 1, 4)).short_label, "12월 28일~1월 3일")
        for pid, name, title, short, whole in (
                ("monthly-2027-01-01", "월간 주목 논문", "지난달", "2026년 12월", "2026년 12월"),
                ("quarterly-2027-01-01", "분기 주목 논문", "지난 분기", "2026년 4분기", "2026년 4분기 (10~12월)"),
                ("halfyearly-2027-07-01", "반기 주목 논문", "지난 반기", "2027년 상반기", "2027년 상반기 (1~6월)"),
                ("halfyearly-2028-01-01", "반기 주목 논문", "지난 반기", "2027년 하반기", "2027년 하반기 (7~12월)"),
                ("yearly-2028-01-01", "연간 주목 논문", "지난해", "2027년", "2027년")):
            p = periods.parse_id(pid)
            self.assertEqual((p.mail_name, p.title, p.short_label, p.range_label), (name, title, short, whole))
        self.assertEqual(periods.daily_mail(), "일일 새 논문")

    def test_show_date(self):
        self.assertEqual(periods.show_date(D(2026, 12, 21)), "12월 21일 (월)")
        self.assertEqual(periods.show_date(D(2026, 12, 21), weekday=False), "12월 21일")
        for bad in ("hourly-2026-12-21", "daily-2026-12", "../daily-2026-12-21"):
            with self.assertRaises(ValueError):
                periods.parse_id(bad)

    def test_daily(self):
        d = periods.parse_id("daily-2026-12-16")
        self.assertEqual((d.kind, d.send_date, d.start, d.end), ("daily", *[D(2026, 12, 16)] * 3))
        self.assertEqual((d.id, d.mail_name, d.short_label), ("daily-2026-12-16", "일일 새 논문", "12월 16일"))
        cfg = sample_config()
        self.assertNotIn("daily", {p.kind for p in periods.recent(D(2026, 12, 21), cfg, back=6, ahead=1)})   # 정기 메일만


if __name__ == "__main__":
    unittest.main()
