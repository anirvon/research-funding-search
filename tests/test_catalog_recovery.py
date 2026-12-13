"""Check recovery from temporary source failures without hiding lasting failures."""
import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from nsf_catalog import retry_failed_pages


class CatalogRecoveryTests(unittest.TestCase):
    def test_retry_keeps_good_pages_and_records_initial_failure(self):
        rows = [{"url": "good", "status": "ok"}, {"url": "retry", "status": "needs_review", "error": "HTTP 403"}]
        calls, delays = [], []
        def fetch(item):
            calls.append(item[0])
            return {"url": item[0], "status": "ok", "transport": "live"}
        result, attempts = retry_failed_pages(rows, fetch, {}, delays.append)
        self.assertEqual(calls, ["retry"])
        self.assertEqual(delays, [0.5])
        self.assertEqual(result[1]["status"], "ok")
        self.assertEqual(attempts[0]["initial_error"], "HTTP 403")
        self.assertEqual(rows[1]["status"], "needs_review")

    def test_lasting_failure_remains_visible(self):
        rows = [{"url": "bad", "status": "needs_review", "error": "timeout"}]
        def fetch(item):
            return {"url": item[0], "status": "needs_review", "error": "HTTP 403"}
        result, attempts = retry_failed_pages(rows, fetch, {}, [].append)
        self.assertEqual(result[0]["status"], "needs_review")
        self.assertEqual(attempts[0]["retry_error"], "HTTP 403")


if __name__ == "__main__":
    unittest.main()
