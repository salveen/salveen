import datetime
import unittest
from xml.etree import ElementTree

import cards

SVG = "{http://www.w3.org/2000/svg}"
SITE = {"key": "gamodi", "domain": "gamodi.ge", "kicker": "Marketplace · Georgia", "layout": "left"}
NOW = datetime.datetime(2026, 12, 20, 18, 17, tzinfo=datetime.timezone.utc)


def series_with(values_by_offset, since=datetime.date(2026, 12, 5)):
    ledger = {}
    for offset, visits in values_by_offset.items():
        day = NOW.date() - datetime.timedelta(days=offset)
        ledger[day.isoformat()] = {"gamodi": {"visits": visits, "page_views": visits}}
    return cards.daily_series(ledger, "gamodi", NOW.date(), 30, since)


def texts(svg):
    root = ElementTree.fromstring(svg)
    found = []
    for node in root.iter(SVG + "text"):
        found.append(node.text)
    return root, found


class FormatTest(unittest.TestCase):
    def test_numbers(self):
        cases = [(0, "0"), (999, "999"), (1234, "1,234"), (99999, "99,999"), (123456, "123k"), (1500000, "1.5M")]
        for value, expected in cases:
            self.assertEqual(cards.format_number(value), expected, value)


class SeriesTest(unittest.TestCase):
    def test_thirty_days_oldest_first_and_counted_from_since(self):
        series = series_with({0: 5, 3: 2})
        self.assertEqual(len(series), 30)
        self.assertEqual(series[-1]["day"], NOW.date())
        self.assertEqual(series[-1]["visits"], 5)
        self.assertEqual(series[-4]["visits"], 2)
        self.assertFalse(series[0]["counted"])
        self.assertTrue(series[-16]["counted"])


class CardTest(unittest.TestCase):
    def test_both_themes_are_valid_svg_with_number_label_and_logo(self):
        series = series_with({0: 4, 1: 6})
        for theme in cards.THEMES:
            root, found = texts(cards.render_card(SITE, {"visits": 1234, "page_views": 1500}, series, theme, NOW))
            self.assertEqual(root.get("width"), "420")
            self.assertIn("1,234", found)
            self.assertIn("VISITS · LAST 30 DAYS", found)
            self.assertIn("gamodi.ge", found)
            self.assertIn("MARKETPLACE · GEORGIA", found)
            self.assertIn("+4 today", found)
            self.assertIn("updated 20 Dec, 18:17 UTC", found)
            image = root.find(SVG + "image")
            self.assertTrue(image.get("href").startswith("data:image/svg+xml;base64,"))

    def test_one_bar_per_day_with_visits(self):
        svg = cards.render_card(SITE, {"visits": 10, "page_views": 10}, series_with({0: 4, 1: 6}), "dark", NOW)
        self.assertEqual(svg.count('class="bar"'), 2)

    def test_no_today_pill_without_visits_today(self):
        _, found = texts(cards.render_card(SITE, {"visits": 0, "page_views": 0}, series_with({}), "light", NOW))
        self.assertNotIn("+0 today", found)
        self.assertIn("0", found)

    def test_tag_pill_only_when_configured(self):
        tagged = dict(SITE, tag="Demo")
        _, found = texts(cards.render_card(tagged, {"visits": 1, "page_views": 1}, series_with({}), "light", NOW))
        self.assertIn("DEMO", found)
        _, plain = texts(cards.render_card(SITE, {"visits": 1, "page_views": 1}, series_with({}), "light", NOW))
        self.assertNotIn("DEMO", plain)

    def test_tag_pill_starts_after_the_kicker(self):
        tagged = dict(SITE, tag="Demo")
        root, _ = texts(cards.render_card(tagged, {"visits": 1, "page_views": 1}, series_with({}), "dark", NOW))
        kicker_x = 24.5 + 48
        pill = [node for node in root.iter(SVG + "rect") if node.get("height") == "17"][0]
        self.assertGreater(float(pill.get("x")), kicker_x + cards.mono_width("MARKETPLACE · GEORGIA"))

    def test_domain_text_is_escaped(self):
        site = dict(SITE, domain="a<b>.ge")
        svg = cards.render_card(site, {"visits": 1, "page_views": 1}, series_with({}), "light", NOW)
        ElementTree.fromstring(svg)
        self.assertIn("a&lt;b&gt;.ge", svg)


if __name__ == "__main__":
    unittest.main()
