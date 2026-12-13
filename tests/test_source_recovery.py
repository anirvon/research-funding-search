"""Keep the first network failure when a source uses the Windows fallback."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import funding_search


class SourceRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.source = {"id": "example", "url": "https://example.test/funding", "windows_fallback": True,
                       "min_chars": 20, "expected_text": "Funding"}
        self.error = "Request failed: https://example.test/funding: SSLError"

    def test_successful_fallback_keeps_first_error_and_saved_content(self):
        body = b"<main><h1>Funding opportunity</h1><p>Applications are accepted for scientific research.</p></main>"
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(funding_search, "request", side_effect=RuntimeError(self.error)):
                with patch.object(funding_search, "windows_download", return_value=body):
                    result = funding_search.watch_source(self.source, Path(folder))
            self.assertEqual(result["status"], "ok")
            self.assertEqual(result["transport"], "Windows HTTPS fallback")
            self.assertEqual(result["initial_transport"], "Python requests")
            self.assertEqual(result["initial_error"], self.error)
            self.assertEqual((Path(folder) / result["saved_path"]).read_bytes(), body)
            self.assertIn("sha256", result)

    def test_failed_fallback_keeps_both_errors(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(funding_search, "request", side_effect=RuntimeError(self.error)):
                with patch.object(funding_search, "windows_download", side_effect=RuntimeError("Windows download failed")):
                    result = funding_search.watch_source(self.source, Path(folder))
            self.assertEqual(result["status"], "needs_manual_check")
            self.assertEqual(result["initial_error"], self.error)
            self.assertEqual(result["error"], "Windows download failed")
            self.assertNotIn("sha256", result)


if __name__ == "__main__":
    unittest.main()
