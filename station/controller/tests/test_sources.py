import time
import unittest
from unittest import mock

from inky_bird_frame import sources
from inky_bird_frame.birds import BirdSpecies
from inky_bird_frame.errors import DataSourceError
from inky_bird_frame.plate import measure

BIRD = BirdSpecies(taxon_id=1, common_name="Bewick's Wren", scientific_name="Avis test",
                   observation_count=1, source="x")
DOMAINS = ("audubon.org", "wikipedia.org", "animaldiversity.org")
WIKI = {"query": {"pages": [{"title": "Wren", "canonicalurl": "https://en.wikipedia.org/wiki/Wren",
                             "extract": "Avis test is 13 cm long."}]}}


class SourcesTests(unittest.TestCase):
    def fetch(self, get_bytes, domains=DOMAINS):
        with (mock.patch.object(sources, "get_json", return_value=WIKI),
              mock.patch.object(sources, "get_bytes", side_effect=get_bytes)):
            return sources.fetch_species_pages(BIRD, domains)

    def test_fetches_configured_sites_as_text(self):
        urls = []

        def get(url):
            urls.append(url)
            return b"<script>9 cm</script><p>Avis test: 5&ndash;6 in</p>"

        pages = self.fetch(get)
        self.assertEqual(urls, ["https://www.audubon.org/field-guide/bird/bewicks-wren",
                                "https://animaldiversity.org/accounts/Avis_test/"])
        self.assertEqual(pages[0].text, "Avis test: 5\u20136 in")
        self.assertEqual(len(pages), 3)

    def test_skips_missing_other_species_and_unlisted_sites(self):
        def get(url):
            if "audubon" in url:
                raise DataSourceError("HTTP 404")
            return b"<p>Some other bird</p>"

        self.assertEqual([p.title for p in self.fetch(get)], ["Wren - Wikipedia"])
        self.assertEqual(self.fetch(get, ("ebird.org",)), [])

    def test_trim_keeps_later_measurements(self):
        text = "word. " * 3000 + "Wingspan is 40 cm. " + "tail. " * 50
        self.assertIn("40 cm", sources.trim(text))
        self.assertLess(len(sources.trim(text)), len(text))

    def test_tidy_range(self):
        for raw, want in (("8.3 - 9.8 in (21 - 25 cm)", "8.3\u20139.8 in (21\u201325 cm)"),
                          ("1.4 to 1.6 m", "1.4\u20131.6 m"),
                          ("4 ft 6 in-5 ft 5 in (1.4-1.7 m)", "4 ft 6 in\u20135 ft 5 in (1.4\u20131.7 m)"),
                          ("about 85 g", "about 85 g"), ("up to 15 cm", "up to 15 cm"), ("5-1/2 in", "5-1/2 in"),
                          ("5-1/2 to 6-1/2 in (14-17 cm)", "5-1/2\u20136-1/2 in (14\u201317 cm)"),
                          ("males to 45 cm", "males to 45 cm")):
            self.assertEqual(measure.tidy_range(raw), want)

    def test_units_agree(self):
        for good in ("4 ft 6 in\u20135 ft 5 in (1.4\u20131.7 m)", "0.9\u20131.0 oz (25\u201328 g)",
                     "8.3\u20139.8 in (21\u201325 cm)", "15 lb\u201330 lb (6.8\u201313.6 kg)",
                     "2.3\u20133.9 oz (65\u2013110 g)", "28-56 oz (800-1,600 g)", "0.1-0.2 oz (2-6 g)",
                     "0.3 oz (10 g)", "1 kg (2 lb 3 oz)", "10 kg (22 lb 1 oz)",
                     "5 1/2-6 1/2 in (14-17 cm)", "6\u00bd in (16.5 cm)", "12 cm (1 oz)", "5-1/2 in (14 cm)", "5-1/2\u20136-1/2 in (14\u201317 cm)",
                     "13\u201317 cm (5+1\u20448\u20136+3\u20444 in)", "100 m (300 ft)", "5\u20116 in (13\u201115 cm)", "2.0\u20132.4 m (6.56\u20137.87 ft)", "10 cm"):
            self.assertTrue(measure.units_agree(good), good)
        for bad in ("6 ft 6 in\u20138 in (2\u20132.4 m)", "5\u20136 in (13\u201325 cm)",
                    "5-6 in (13-25 centimeters)", '5\u20136" (13\u201325 cm)', "24 ounces (3 kg)"):
            self.assertFalse(measure.units_agree(bad), bad)

    def test_drop_misprints(self):
        good = "Length: 4 ft 6 in-5 ft 5 in (1.4-1.7 m); weight: 15 lb-30 lb (6.8-13.6 kg)."
        self.assertEqual(measure.drop_misprints(good), good)
        self.assertEqual(measure.drop_misprints("wingspan: 6 ft 6 in-8 in (2-2.4 m); x"),
                         "wingspan: [misprinted measurement]; x")
        for text in ("from 185 to 304.8 cm (6 ft 2 in to 10 ft 2 in)", "in 1980 (after 5 years)",
                     "weighs 28-56 oz (800-1,600 g) or 1 kg (2 lb 3 oz)",
                     "15 cm (including 2 in tail)", "6 1/2 in (16.5 cm)"):
            self.assertEqual(measure.drop_misprints(text), text)

    def test_long_rows_of_numbers_do_not_hang(self):
        text = "eggs " + " ".join(map(str, range(4000))) + " x (3 cm) " + "1 " * 4000 + "(2 g)"
        started = time.monotonic()
        measure.drop_misprints(text)
        self.assertLess(time.monotonic() - started, 2)

    def test_readable(self):
        self.assertTrue(measure.readable("4 ft 6 in\u20135 ft 5 in (1.4\u20131.7 m)"))
        for text in ("about six inches", "5\u20136 hands", "7 and 8 cm"):
            self.assertFalse(measure.readable(text), text)
