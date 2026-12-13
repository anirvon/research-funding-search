"""Check the catalog repair and the link between source changes and reviewed ranks."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import funding_search
import nsf_catalog
import report_output
from review_state import curated_state


class AuditTests(unittest.TestCase):
    def collect_fixture(self, folder, child_under_current=False, unchanged=False, fail_current=False):
        root = Path(folder)
        run = root / "run"
        old = root / "old"
        run.mkdir()
        (old / "nsf").mkdir(parents=True)
        root_url = "https://www.nsf.gov/funding/opportunities/current-program"
        missing_parent = "https://www.nsf.gov/funding/opportunities/old-program"
        child = (root_url if child_under_current else missing_parent) + "/123/nsf08-001"
        current = [{"url": root_url, "lastmod": "2026-11-01"}, {"url": child, "lastmod": "2026-11-07"}]
        if unchanged:
            current = [dict(row, lastmod="2026-11-01") for row in current]
        prior = [dict(row, lastmod="2026-11-01") for row in current]
        (old / "nsf/funding_urls.json").write_text(json.dumps(prior))
        (old / "nsf/catalog.json").write_text(json.dumps([{"url": missing_parent, "error": "HTTP 404"}] if not child_under_current else []))
        cache = root / "data/nsf_cache"
        cache.mkdir(parents=True)
        key = hashlib.sha256(root_url.encode()).hexdigest()
        (cache / (key + ".html")).write_text("<h1>Old cached title</h1><p>This old body has enough words to pass the content check.</p>")
        cached = {"lastmod": "2026-11-01", "checked_utc": datetime.now(timezone.utc).isoformat()}
        (cache / (key + ".json")).write_text(json.dumps(cached))
        sitemap = "<urlset>" + "".join("<url><loc>" + row["url"] + "</loc><lastmod>" + row["lastmod"] + "</lastmod></url>"
                                      for row in current) + "</urlset>"
        feed = "<rss><channel><item><title>Current program</title><link>" + root_url + "</link></item></channel></rss>"
        pages = {nsf_catalog.SITEMAP: sitemap, root_url: "<h1>Fresh title</h1><p>This current opportunity has enough text to be parsed.</p>",
                 child: "<h1>Old program</h1><h2>Archived funding opportunity</h2><p>This historic document remains readable.</p>"}
        pages.update({url: feed for url in nsf_catalog.FEEDS.values()})
        requested = []

        def request(url):
            requested.append(url)
            if fail_current and url == root_url:
                raise RuntimeError("HTTP 503")
            self.assertIn(url, pages, "The collector requested a fabricated parent URL")
            return SimpleNamespace(content=pages[url].encode(), status_code=200, url=url)

        result = nsf_catalog.collect_nsf_catalog(root, run, old, request, funding_search.clean_text,
                                                funding_search.relevance, {"term_groups": []})
        return result, json.loads((run / "nsf/catalog.json").read_text()), requested, root_url, child

    def test_archived_document_does_not_become_missing_parent(self):
        with TemporaryDirectory() as folder:
            coverage, rows, requested, root_url, child = self.collect_fixture(folder)
            self.assertEqual(coverage["pages_failed"], 0)
            self.assertIn(child, {row["url"] for row in rows})
            old = next(row for row in rows if row["url"] == child)
            self.assertEqual(old["page_status"], "archived_or_not_accepting")
            self.assertEqual(old["kind"], "Funding document")

    def test_changed_document_forces_fresh_current_program(self):
        with TemporaryDirectory() as folder:
            coverage, rows, requested, root_url, child = self.collect_fixture(folder, child_under_current=True)
            self.assertIn(root_url, requested)
            self.assertEqual(next(row["title"] for row in rows if row["url"] == root_url), "Fresh title")

    def test_unchanged_sitemap_still_fetches_page_live(self):
        with TemporaryDirectory() as folder:
            coverage, rows, requested, root_url, child = self.collect_fixture(folder, child_under_current=True, unchanged=True)
            self.assertIn(root_url, requested)
            self.assertEqual(coverage["cached_pages"], 0)
            row = next(row for row in rows if row["url"] == root_url)
            self.assertEqual(row["title"], "Fresh title")
            self.assertEqual(row["transport"], "live")
            snapshot = Path(folder) / "run" / row["saved_html"]
            self.assertIn("Fresh title", snapshot.read_text())
            self.assertNotIn("cache_html", row)
            cache = Path(folder) / "data/nsf_cache"
            self.assertEqual(len(list(cache.iterdir())), 2)
            self.assertIn("Old cached title", next(cache.glob("*.html")).read_text())

    def test_failed_live_request_does_not_fall_back_to_cached_page(self):
        with TemporaryDirectory() as folder:
            coverage, rows, requested, root_url, child = self.collect_fixture(
                folder, child_under_current=True, unchanged=True, fail_current=True)
            self.assertIn(root_url, requested)
            self.assertEqual(coverage["pages_failed"], 1)
            self.assertIn("503", next(row for row in rows if row["url"] == root_url)["error"])
            self.assertEqual(coverage["cached_pages"], 0)

    def test_source_changes_remove_a_recent_manual_recommendation(self):
        today = datetime.now().date()
        row = {"id": "test", "title": "NSF test", "status": "open_conditional",
               "verified_on": today.isoformat(), "source_evidence": {"notice": "old"}}
        for checks in [[], [{"id": "notice", "status": "ok", "sha256": "new"}]]:
            state = curated_state(row, today, checks)
            self.assertTrue(state["needs_new_review"])
            self.assertTrue(state["review_alerts"])
            self.assertFalse(report_output.recommendation_groups([state])["ranked"])
        state = curated_state(row, today, [{"id": "notice", "status": "ok", "sha256": "old"}])
        self.assertFalse(state["needs_new_review"])

    def test_latest_report_uses_corrected_facts_and_keeps_archive_snapshot(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            run = root / "run"
            run.mkdir()
            (root / "data").mkdir()
            today = datetime.now(report_output.HST).date().isoformat()
            row = {"id": "test", "url": "https://www.nsf.gov/funding/opportunities/test", "title": "NSF test",
                   "status": "open_conditional", "verified_on": today, "budget": "Old budget"}
            (run / "metadata.json").write_text(json.dumps({"as_of": today}))
            (run / "shortlist.json").write_text(json.dumps([row]))
            (root / "data/opportunities.json").write_text(json.dumps([dict(row, budget="Corrected budget")]))
            current = root / "FUNDING_REPORT.html"
            archive = run / "report.html"
            report_output.render_report(run, current, root, current_review=True)
            report_output.render_report(run, archive, root)
            self.assertIn("Corrected budget", current.read_text())
            self.assertIn("Old budget", archive.read_text())
            self.assertNotIn("Corrected budget", archive.read_text())


if __name__ == "__main__":
    unittest.main()
