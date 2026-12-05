import datetime
import unittest
from xml.etree import ElementTree

import visitors

SITES = [
    {"key": "salveendutt", "domain": "salveendutt.com", "kicker": "Personal website", "layout": "wide"},
    {"key": "gamodi", "domain": "gamodi.ge", "kicker": "Marketplace · Georgia", "layout": "left"},
]
CONFIG = {"since": "2026-12-05", "window_days": 30, "sites": SITES}


def group(host, visits, views):
    return {"dimensions": {"requestHost": host}, "sum": {"visits": visits}, "count": views}


def day(text):
    return datetime.date.fromisoformat(text)


class TotalsTest(unittest.TestCase):
    def test_hosts_map_to_their_site_only(self):
        groups = [
            group("www.salveendutt.com", 70, 90),
            group("salveendutt.com", 5, 6),
            group("api.gamodi.ge", 3, 3),
            group("notsalveendutt.com", 100, 100),
            group("tasteofindia.ge", 40, 50),
        ]
        totals = visitors.totals_by_site(groups, SITES)
        self.assertEqual(totals["salveendutt"], {"visits": 75, "page_views": 96})
        self.assertEqual(totals["gamodi"], {"visits": 3, "page_views": 3})


class RefreshWindowTest(unittest.TestCase):
    def test_refreshes_last_week_but_not_before_since(self):
        self.assertEqual(visitors.days_to_refresh(day("2026-12-06"), day("2026-12-05")), [day("2026-12-05"), day("2026-12-06")])
        days = visitors.days_to_refresh(day("2027-01-20"), day("2026-12-05"))
        self.assertEqual(days[0], day("2027-01-13"))
        self.assertEqual(days[-1], day("2027-01-20"))
        self.assertEqual(len(days), 8)

    def test_query_has_one_field_per_day_and_today_ends_now(self):
        now = datetime.datetime(2026, 12, 6, 9, 30, tzinfo=datetime.timezone.utc)
        query = visitors.build_query([day("2026-12-05"), day("2026-12-06")], now)
        self.assertIn('d20261205: rumPageloadEventsAdaptiveGroups', query)
        self.assertIn('datetime_geq: "2026-12-05T00:00:00Z", datetime_lt: "2026-12-06T00:00:00Z"', query)
        self.assertIn('datetime_geq: "2026-12-06T00:00:00Z", datetime_lt: "2026-12-06T09:30:00Z"', query)


class LedgerTest(unittest.TestCase):
    def test_keeps_every_day_and_overwrites_fresh_days(self):
        old = {"salveendutt": {"visits": 99, "page_views": 99}, "gamodi": {"visits": 0, "page_views": 0}}
        frozen = {"salveendutt": {"visits": 7, "page_views": 9}, "gamodi": {"visits": 1, "page_views": 1}}
        stale = {"salveendutt": {"visits": 1, "page_views": 1}, "gamodi": {"visits": 0, "page_views": 0}}
        ledger = {"2026-11-01": old, "2026-12-10": frozen, "2026-12-20": stale}
        fresh = {"2026-12-20": [group("www.salveendutt.com", 5, 6)]}
        result = visitors.update_ledger(ledger, fresh, SITES)
        self.assertEqual(list(result), ["2026-11-01", "2026-12-10", "2026-12-20"])
        self.assertEqual(result["2026-11-01"]["salveendutt"]["visits"], 99)
        self.assertEqual(result["2026-12-20"]["salveendutt"], {"visits": 5, "page_views": 6})

    def test_sampled_data_never_replaces_a_stored_exact_day(self):
        exact = {"salveendutt": {"visits": 4, "page_views": 4}, "gamodi": {"visits": 0, "page_views": 0}}
        sampled = [dict(group("www.salveendutt.com", 10, 10), avg={"sampleInterval": 10})]
        result = visitors.update_ledger({"2026-12-05": exact}, {"2026-12-05": sampled, "2026-12-06": sampled}, SITES)
        self.assertEqual(result["2026-12-05"]["salveendutt"]["visits"], 4)
        self.assertEqual(result["2026-12-06"]["salveendutt"]["visits"], 10)

    def test_exact_data_refreshes_a_stored_day(self):
        stored = {"salveendutt": {"visits": 4, "page_views": 4}}
        fresh = [dict(group("www.salveendutt.com", 6, 7), avg={"sampleInterval": 1})]
        result = visitors.update_ledger({"2026-12-05": stored}, {"2026-12-05": fresh}, SITES)
        self.assertEqual(result["2026-12-05"]["salveendutt"], {"visits": 6, "page_views": 7})

    def test_window_totals_count_only_the_last_window_days(self):
        ledger = {
            "2026-11-25": {"salveendutt": {"visits": 99, "page_views": 99}},
            "2026-11-26": {"salveendutt": {"visits": 7, "page_views": 9}, "gamodi": {"visits": 1, "page_views": 1}},
            "2026-12-25": {"salveendutt": {"visits": 5, "page_views": 6}},
        }
        totals = visitors.window_totals(ledger, SITES, day("2026-12-25"), 30)
        self.assertEqual(totals["salveendutt"], {"visits": 12, "page_views": 15})
        self.assertEqual(totals["gamodi"], {"visits": 1, "page_views": 1})

    def test_site_added_later_counts_from_zero(self):
        ledger = {"2026-12-10": {"salveendutt": {"visits": 3, "page_views": 3}}}
        totals = visitors.window_totals(ledger, SITES, day("2026-12-10"), 30)
        self.assertEqual(totals["gamodi"], {"visits": 0, "page_views": 0})


class OutputTest(unittest.TestCase):
    def test_outputs_light_and_dark_card_per_site_stats_and_ledger(self):
        now = datetime.datetime(2027, 2, 1, 12, 0, tzinfo=datetime.timezone.utc)
        ledger = {"2027-02-01": {"salveendutt": {"visits": 1200, "page_views": 1500}, "gamodi": {"visits": 2, "page_views": 2}}}
        files = visitors.build_outputs(ledger, CONFIG, now)
        expected = ["daily.json", "gamodi-dark.svg", "gamodi-light.svg", "salveendutt-dark.svg", "salveendutt-light.svg", "stats.json"]
        self.assertEqual(sorted(files), expected)
        self.assertIn(">1,200</text>", files["salveendutt-light.svg"])
        self.assertEqual(files["stats.json"]["sites"]["salveendutt"]["page_views"], 1500)


if __name__ == "__main__":
    unittest.main()
