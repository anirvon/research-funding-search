"""Check report paths and NSF catalog coverage safeguards."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import nsf_catalog
import report_output


class OutputTests(unittest.TestCase):
    def test_honolulu_date_rollover_and_collision(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            now = datetime(2026, 11, 6, 1, 0, tzinfo=timezone.utc)
            first = report_output.new_run_directory(root, now)
            second = report_output.new_run_directory(root, now)
            self.assertEqual(first.name, "261105_150000_HST")
            self.assertEqual(second.name, "261105_150000_HST_02")
            replay = report_output.new_run_directory(root, now, replay=True)
            self.assertIn("_replay", replay.name)

    def test_replay_cannot_replace_latest_live_report(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            run = root / "data/runs/test"
            run.mkdir(parents=True)
            (root / "reports").mkdir()
            latest = root / "FUNDING_REPORT.html"
            latest.write_text("Keep live report")
            (run / "metadata.json").write_text(json.dumps({"mode": "offline replay"}))
            self.assertFalse(report_output.publish_latest(root, run))
            self.assertEqual(latest.read_text(), "Keep live report")

    def test_html_source_keeps_table_cells_and_inline_text_readable(self):
        paragraph = '<p>See <a href="https://example.org">A &amp; B</a>.</p>'
        script = '<script>const row = "<tr><td>Test</td></tr>";</script>'
        table = report_output.table(["Program", "Score"], [["A", "12"], ["B", "10"]])
        html = report_output.page("Results", paragraph + table + script)
        self.assertIn(paragraph, html)
        self.assertIn(script, html)
        self.assertRegex(html, r'<tr>\n( +)<td>A</td>\n\1<td class="score">12</td>\n +</tr>\n +<tr>')
        self.assertTrue(html.endswith("</html>\n"))

    def test_report_escapes_untrusted_source_text(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            run = root / "data/runs/test"
            run.mkdir(parents=True)
            (run / "metadata.json").write_text(json.dumps({"mode": "offline replay", "errors": ["<script>alert(1)</script>"]}))
            target = run / "report.html"
            report_output.render_report(run, target, root)
            self.assertNotIn("<script>alert(1)</script>", target.read_text())
            self.assertIn("&lt;script&gt;", target.read_text())

    def test_unreviewed_route_is_not_confirmed(self):
        row = {"url": "https://www.nsf.gov/example", "title": "Example", "id": "example"}
        card = report_output.opportunity_card(row)
        self.assertIn("Applicant category not reviewed", card)
        self.assertNotIn("Confirmed for this team", card)
        self.assertIn("No category finding is saved", card)

    def test_stale_team_confirmation_is_flagged(self):
        row = {"url": "https://www.nsf.gov/example", "title": "Example", "id": "example",
               "needs_new_review": True, "review": {"confirmed_for_team": True}}
        self.assertIn("Prior eligibility findings need a new review", report_output.opportunity_card(row))
        self.assertIn("Applicant category not reviewed", report_output.opportunity_card(row))

    def test_nsf_export_alias_maps_to_program(self):
        url = "https://www.nsf.gov/funding/opportunities/example/nsf26-523"
        self.assertEqual(nsf_catalog.program_key(url), "https://www.nsf.gov/funding/opportunities/example")
        self.assertTrue(nsf_catalog.program_url(nsf_catalog.program_key(url)))

    def test_bad_feed_is_a_failure_not_zero_opportunities(self):
        with self.assertRaises(ValueError):
            nsf_catalog.parse_feed(b"<html><body>Human verification</body></html>")

    def test_sitemap_keeps_all_pages_and_modification_dates(self):
        data = b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://www.nsf.gov/a</loc><lastmod>2026-11-06</lastmod></url></urlset>'
        kind, rows = nsf_catalog.parse_sitemap(data)
        self.assertEqual(kind, "urls")
        self.assertEqual(rows, [{"url": "https://www.nsf.gov/a", "lastmod": "2026-11-06"}])


if __name__ == "__main__":
    unittest.main()
