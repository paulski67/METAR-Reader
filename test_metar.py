"""Unit tests for METAR Reader. They never contact the weather service.

Run them all with: python -m unittest
"""
import json
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

import metar
from app import app

# A real report from Denver, trimmed to the fields the app uses.
KDEN = {
    "icaoId": "KDEN", "obsTime": 1797983580, "temp": -3.3, "dewp": -11.1, "wdir": 280, "wspd": 9,
    "visib": "10+", "altim": 1004.8, "name": "Denver Intl, CO, US", "cover": "BKN", "fltCat": "VFR",
    "rawOb": "METAR KDEN 222353Z 28009KT 10SM FEW040 BKN095 BKN200 M03/M11 A2967",
    "clouds": [{"cover": "FEW", "base": 4000}, {"cover": "BKN", "base": 9500}],
}


class ParseIds(unittest.TestCase):
    """Reading the airport codes a user types in."""

    def test_accepts_the_maximum(self):
        codes = [f"KA{i:02d}" for i in range(metar.MAX_STATIONS)]
        self.assertEqual(metar.parse_ids(" ".join(codes)), codes)

    def test_normalizes_and_dedupes(self):
        self.assertEqual(metar.parse_ids(" jfk, EGLL kjfk"), ["KJFK", "EGLL"])

    def test_rejects_bad_input(self):
        for text in ("", "K", "KJFK&x=1", "TOOLONG", " ".join(f"KA{i:02d}" for i in range(11))):
            with self.subTest(text), self.assertRaises(metar.InvalidStation):
                metar.parse_ids(text)


class Fetch(unittest.TestCase):
    """Talking to the weather service, with the network call replaced by a fake."""

    def setUp(self):
        metar._cache.clear()
        self.addCleanup(metar._cache.clear)

    def fake_response(self, body):
        """Make urlopen return body, and return the mock so calls can be checked."""
        patcher = mock.patch("urllib.request.urlopen", mock.mock_open(read_data=body))
        self.addCleanup(patcher.stop)
        return patcher.start()

    def test_requests_the_right_airports(self):
        urlopen = self.fake_response(json.dumps([KDEN]).encode())
        self.assertEqual(metar.fetch(["KDEN", "KJFK"]), [KDEN])
        query = parse_qs(urlsplit(urlopen.call_args.args[0]).query)
        self.assertEqual(query, {"ids": ["KDEN,KJFK"], "format": ["json"]})

    def test_empty_response_means_no_reports(self):
        self.fake_response(b"")
        self.assertEqual(metar.fetch(["ZZZZ"]), [])

    def test_repeat_lookups_are_cached_for_a_minute(self):
        urlopen = self.fake_response(b"[]")
        with mock.patch("metar.time.monotonic") as clock:
            for now, expected_calls in [(1000, 1), (1059, 1), (1061, 2)]:
                clock.return_value = now
                metar.fetch(["KDEN"])
                with self.subTest(now):
                    self.assertEqual(urlopen.call_count, expected_calls)


class Describe(unittest.TestCase):
    """Decoding individual parts of a report."""

    def test_wind(self):
        for record, expected in [
            ({"wspd": 0, "wdir": 0}, "Calm"),
            ({"wspd": 4, "wdir": "VRB"}, "Variable at 4 kt"),
            ({"wspd": 18, "wdir": 40, "wgst": 27}, "From 040° at 18 kt, gusting 27 kt"),
            ({}, None),
        ]:
            with self.subTest(record):
                self.assertEqual(metar.describe_wind(record), expected)

    def test_weather(self):
        for code, expected in [
            ("-RA BR", "Light rain, mist"),
            ("+TSRA", "Thunderstorm with heavy rain"),
            ("-SHRASN", "Light rain and snow showers"),
            ("VCSH", "Showers in the vicinity"),
            ("FZFG", "Freezing fog"),
            ("+FC", "Tornado or waterspout"),
            ("XXYY", "Xxyy"),  # unknown codes are shown, not dropped
            (None, None),
        ]:
            with self.subTest(code):
                self.assertEqual(metar.describe_weather(code), expected)

    def test_clouds(self):
        self.assertEqual(metar.describe_clouds({"cover": "CLR", "clouds": []}), ["No clouds reported"])
        self.assertEqual(metar.describe_clouds(KDEN), ["Few clouds at 4,000 ft", "Broken clouds at 9,500 ft"])

    def test_obscured_sky(self):
        record = {"cover": "OVX", "vertVis": 2, "clouds": [{"cover": "OVX", "base": 200}]}
        self.assertEqual(metar.describe_clouds(record), ["Sky obscured, vertical visibility 200 ft"])

    def test_summary(self):
        s = metar.summarize(KDEN)
        self.assertEqual(s["altimeter"], "29.67 inHg (1005 hPa)")
        self.assertEqual(s["temperature"], "26 °F (-3.3 °C)")

    def test_summary_survives_missing_fields(self):
        self.assertIsNone(metar.summarize({"icaoId": "KXYZ"})["wind"])


class Friendly(unittest.TestCase):
    """The plain-English sentence at the top of each report, and its colors."""

    def test_wind_direction_is_where_it_comes_from(self):
        for degrees, expected in [
            (10, "north"), (45, "northeast"), (90, "east"), (135, "southeast"), (180, "south"),
            (225, "southwest"), (270, "west"), (315, "northwest"), (360, "north"),
        ]:
            with self.subTest(degrees):
                self.assertEqual(metar.friendly_wind({"wspd": 10, "wdir": degrees}),
                                 f"wind 12 mph from the {expected}")

    def test_unusual_wind(self):
        for record, expected in [
            ({"wspd": 0, "wdir": 0}, "calm wind"),
            ({"wspd": 3, "wdir": "VRB"}, "wind 3 mph from changing directions"),
            ({"wspd": 10}, "wind 12 mph"),
            ({}, None),
        ]:
            with self.subTest(record):
                self.assertEqual(metar.friendly_wind(record), expected)

    def test_sky(self):
        for cover, expected in [("CLR", "Clear."), ("FEW", "Mostly clear."), ("SCT", "Partly cloudy."),
                                ("BKN", "Mostly cloudy."), ("OVC", "Cloudy.")]:
            with self.subTest(cover):
                self.assertEqual(metar.friendly_summary({"cover": cover}), expected)

    def test_one_degree_is_singular(self):
        self.assertEqual(metar.friendly_summary({"temp": -17.2}), "1 degree.")

    def test_empty_report(self):
        self.assertEqual(metar.friendly_summary({}), "No weather details in this report.")

    def test_every_theme_has_an_icon_and_colors(self):
        static = Path(metar.__file__).parent / "static"
        script = (static / "app.js").read_text(encoding="utf-8")
        styles = (static / "style.css").read_text(encoding="utf-8")
        for name in ("clear-day", "clear-night", "partly-day", "partly-night", "cloudy",
                     "rain", "snow", "storm", "fog", "dust"):
            with self.subTest(name):
                self.assertRegex(script, rf'\b{name}"?: "')
                self.assertIn(f".{name} {{", styles)

    def test_clear_day(self):
        record = {"cover": "CLR", "temp": 26, "wdir": 180, "wspd": 4, "visib": "10+",
                  "lat": 45.5, "lon": -122.9, "obsTime": 1782244800}  # 2026-06-23 20:00 UTC
        self.assertEqual(metar.friendly_summary(record),
                         "Clear day, 79 degrees, wind 5 mph from the south.")

    def test_weather_and_low_visibility(self):
        record = {"cover": "OVC", "wxString": "-RA BR", "temp": 8, "wdir": 350, "wspd": 10,
                  "wgst": 20, "visib": 0.5}
        self.assertEqual(metar.friendly_summary(record), "Light rain, mist, 46 degrees, wind 12 mph "
                         "from the north, gusting to 23 mph, visibility 1/2 mile.")

    def test_theme(self):
        night = {"lat": 51.5, "lon": 0, "obsTime": 1782259200}  # 2026-06-24 00:00 UTC
        for record, expected in [
            ({"cover": "CLR"}, "clear-day"),
            ({"cover": "CLR", **night}, "clear-night"),
            ({"cover": "SCT", **night}, "partly-night"),
            ({"cover": "OVC"}, "cloudy"),
            ({"cover": "OVC", "wxString": "+TSRA BR"}, "storm"),
            ({"cover": "OVC", "wxString": "-SHSN"}, "snow"),
            ({"cover": "OVC", "wxString": "VCSH"}, "rain"),
            ({"cover": "OVX", "wxString": "FZFG"}, "fog"),
            ({"cover": "OVX"}, "fog"),
            ({"cover": "CLR", "wxString": "BLDU"}, "dust"),
            ({}, "cloudy"),
        ]:
            with self.subTest(record):
                self.assertEqual(metar.theme(record), expected)

    def test_day_or_night(self):
        noon_utc = 1782216000  # 2026-06-23 12:00 UTC
        self.assertTrue(metar.is_daytime(51.5, 0, noon_utc))
        self.assertFalse(metar.is_daytime(51.5, 0, noon_utc + 12 * 3600))
        self.assertFalse(metar.is_daytime(-36.8, 174.8, noon_utc))

    def test_visibility(self):
        for value, expected in [("10+", "10 miles or more"), (0.13, "1/8 mile"), (1, "1 mile"),
                                (2.5, "2.5 miles"), (0, "less than 1/8 mile"), (None, None)]:
            with self.subTest(value):
                self.assertEqual(metar.friendly_visibility(value), expected)


class Routes(unittest.TestCase):
    """The Flask pages and their error responses."""

    def setUp(self):
        self.client = app.test_client()

    def test_page(self):
        self.assertIn(b"METAR Reader", self.client.get("/").data)

    def test_report(self):
        with mock.patch.object(metar, "fetch", return_value=[KDEN]):
            response = self.client.get("/api/metar?ids=den")
        self.assertEqual(response.json["reports"][0]["id"], "KDEN")

    def test_airport_without_a_report(self):
        with mock.patch.object(metar, "fetch", return_value=[]):
            response = self.client.get("/api/metar?ids=ZZZZ")
        self.assertEqual((response.status_code, response.json), (200, {"reports": [], "missing": ["ZZZZ"]}))

    def test_no_airport_given(self):
        response = self.client.get("/api/metar")
        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.json)

    def test_unreadable_reply_from_weather_service(self):
        metar._cache.clear()
        with mock.patch("urllib.request.urlopen", mock.mock_open(read_data=b"<html>")), \
                self.assertLogs(app.logger):
            self.assertEqual(self.client.get("/api/metar?ids=KHIO").status_code, 502)

    def test_errors(self):
        self.assertEqual(self.client.get("/api/metar?ids=x").status_code, 400)
        with mock.patch.object(metar, "fetch", side_effect=OSError("down")), self.assertLogs(app.logger):
            self.assertEqual(self.client.get("/api/metar?ids=KHIO").status_code, 502)


class Lookup(unittest.TestCase):
    """Matching the reports that come back to the airports asked for."""

    def test_keeps_order_and_lists_missing(self):
        with mock.patch.object(metar, "fetch", return_value=[KDEN, {**KDEN, "icaoId": "KJFK"}]):
            result = metar.lookup("KJFK ZZZZ KDEN")
        self.assertEqual([r["id"] for r in result["reports"]], ["KJFK", "KDEN"])
        self.assertEqual(result["missing"], ["ZZZZ"])


if __name__ == "__main__":
    unittest.main()
