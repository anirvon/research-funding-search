"""Check search coverage, date handling, and review status."""
import importlib.util
from datetime import date
from pathlib import Path
import unittest
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("funding_search", ROOT / "scripts/funding_search.py")
search = importlib.util.module_from_spec(spec)
spec.loader.exec_module(search)


class SearchTests(unittest.TestCase):
    def test_pagination_reads_second_page(self):
        def fetch(payload, page):
            start = payload["startRecordNum"]
            return {"hitCount": 101, "oppHits": [{"id": value} for value in range(start, min(start + 100, 101))]}
        rows = search.collect_search({}, fetch)
        self.assertEqual(len(rows), 101)
        self.assertEqual(rows[-1]["id"], 100)

    def test_repeated_page_is_not_success(self):
        def fetch(payload, page):
            return {"hitCount": 200, "oppHits": [{"id": value} for value in range(100)]}
        with self.assertRaises(ValueError):
            search.collect_search({}, fetch)

    def test_empty_page_before_total_is_not_success(self):
        def fetch(payload, page):
            return {"hitCount": 5, "oppHits": []}
        with self.assertRaises(ValueError):
            search.collect_search({}, fetch)

    def test_schema_error_is_not_no_results(self):
        def fetch(payload, page):
            return {"message": "maintenance"}
        with self.assertRaises(ValueError):
            search.collect_search({}, fetch)

    def test_forecast_is_never_open(self):
        self.assertEqual(search.date_state("12/01/2026", "forecasted", date(2026, 11, 5)), "forecast_only")

    def test_past_date_does_not_become_future(self):
        self.assertEqual(search.date_state("11/04/2026", "posted", date(2026, 11, 5)), "past_date_check_amendment")

    def test_due_today_needs_time(self):
        self.assertEqual(search.date_state("11/05/2026", "posted", date(2026, 11, 5)), "due_today_check_time")

    def test_blank_date_is_not_rolling(self):
        self.assertEqual(search.date_state("", "posted", date(2026, 11, 5)), "date_unknown")

    def test_placeholder_date_is_flagged(self):
        self.assertEqual(search.date_state("08/20/2076", "posted", date(2026, 11, 5)), "possible_placeholder_date")

    def test_stale_manual_review_is_not_renewed(self):
        result = search.curated_state({"verified_on": "2026-11-05", "deadline": None}, date(2026, 12, 20))
        self.assertTrue(result["needs_new_review"])
        self.assertEqual(result["verified_on"], "2026-11-05")

    def test_html_and_entities(self):
        self.assertEqual(search.clean_text("<main>Science &amp; data<script>bad</script></main>"), "Science & data")

    def test_keyword_case_does_not_hide_sbir(self):
        profile = {"term_groups": [{"weight": 2, "terms": ["SBIR"]}]}
        self.assertEqual(search.relevance("New sbir opportunity", profile)[0], 2)

    def test_date_aging_does_not_report_source_amendment(self):
        old = {"id": "x", "title": "Data", "date_state": "future_date_check_earlier_stages"}
        new = dict(old, date_state="past_date_check_amendment")
        self.assertEqual(search.changed_records([new], [old])["changed"], [])

    def test_changed_source_deadline_is_reported(self):
        old = {"id": "x", "close_date": "11/05/2026"}
        new = dict(old, close_date="12/05/2026")
        self.assertEqual(search.changed_records([new], [old])["changed"], ["x"])

    def test_missing_notice_is_not_returned_not_closed(self):
        diff = search.changed_records([], [{"id": "old"}])
        self.assertEqual(diff["not_returned"], ["old"])


if __name__ == "__main__":
    unittest.main()
