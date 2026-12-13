"""Check search settings with local fixtures. No source needs a network connection."""
from contextlib import redirect_stderr, redirect_stdout
import io
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from bs4 import BeautifulSoup

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "scripts"))
import funding_search as search


class SearchConfigTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.settings = search.read_json(PROJECT / "search_config/examples/physics.json")
        self.source = {"id": "agency", "url": "https://example.org/notice"}
        self.settings["sources"] = [self.source]
        group = {"name": "Ocean", "weight": 4, "terms": ["ocean"], "keywords": ["bathymetry"]}
        self.settings["profile"] = {"term_groups": [group], "agency_prefixes": ["NSF", "DOE"], "scoring": {"title_multiplier": 2}}
        self.settings["queries"] = [{"agencies": "NSF"}]
        self.settings["grants"].update(max_details=3, rows=7, max_pages=2)
        self.settings["report"].update(lead_score=7, deadline_days=21)
        search.save_json(self.root / "search_config/search.json", self.settings)
        search.save_json(self.root / "data/opportunities.json", [])

    def grants(self, endpoint, payload, raw_path):
        if endpoint == "fetchOpportunity":
            return {"synopsis": {"synopsisDesc": "A research notice."}}
        self.assertEqual(endpoint, "search2")
        rows = [{"id": "1", "agencyCode": "NSF", "title": "General research"}]
        if payload.get("keyword"):
            rows = [{"id": "2", "agencyCode": "DOE", "title": "Other research"},
                    {"id": "3", "agencyCode": "DOE-SC", "title": "Bathymetry methods"},
                    {"id": "4", "agencyCode": "NASA", "title": "Bathymetry outside the selected agencies"}]
        return {"oppHits": rows, "hitCount": len(rows)}

    def catalog(self, root, run_dir, *args, **kwargs):
        rows = [{"title": f"Program {n}", "url": f"https://www.nsf.gov/funding/opportunities/p{n}", "score": n,
                 "status": "ok", "due_dates": []} for n in (6, 7)]
        search.save_json(run_dir / "nsf/catalog.json", rows)
        return {"status": "public sources checked", "errors": []}

    def launch(self, *args):
        with patch.object(sys, "argv", ["funding_search.py", *args]), redirect_stdout(io.StringIO()):
            return search.main()

    def check_leads(self, path):
        leads = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser").select_one("#leads").get_text()
        self.assertIn("Fields in this search: Ocean", leads)
        self.assertIn("Dates in the next 21 days", path.read_text(encoding="utf-8"))
        self.assertIn("Program 7", leads)
        self.assertNotIn("Program 6", leads)

    def test_local_and_title_terms_do_not_start_new_queries(self):
        profile = self.settings["profile"]
        profile["term_groups"][0]["title_terms"] = ["survey"]
        profile["scoring"].update(min_body_hits=2, title_multiplier=3)
        profile["penalties"] = [{"name": "Travel", "weight": -3, "title_terms": ["travel"]}]
        self.assertEqual(search.search_queries(self.settings), [{"agencies": "NSF"}, {"keyword": "bathymetry"}])
        self.assertEqual(search.relevance("Ocean survey", profile)[0], 0)
        self.assertEqual(search.relevance("Ocean and bathymetry", profile)[0], 4)
        self.assertEqual(search.relevance("Ocean and bathymetry", profile, "Survey travel")[0], 9)

    def test_custom_review_limit_applies_to_both_dates(self):
        record = {"verified_on": "2026-10-01", "review": {"eligibility": {"checked": "2026-10-01"}}}
        as_of = search.date(2026, 10, 15)
        self.assertFalse(search.curated_state(record, as_of, review_days=14)["needs_new_review"])
        short = search.curated_state(record, as_of, review_days=10)
        self.assertTrue(short["needs_new_review"])
        self.assertEqual(len(short["review_reasons"]), 2)
        self.assertTrue(all("10 days" in reason for reason in short["review_reasons"]))

    def test_explicit_config_takes_precedence_over_invalid_local_file(self):
        (self.root / "search_config/search.local.json").write_text("{", encoding="utf-8")
        with patch.object(search, "ROOT", self.root), patch.object(search.requests, "request") as network, redirect_stderr(io.StringIO()):
            self.assertEqual(self.launch("--check-config"), 1)
            self.assertEqual(self.launch("--config", str(self.root / "search_config/search.json"), "--check-config"), 0)
            self.assertFalse((self.root / "data/runs").exists())
            network.assert_not_called()

    def test_local_file_controls_queries_and_checks_names(self):
        path = self.root / "search_config/search.local.json"
        self.settings["profile"]["term_groups"][0]["keywords"] = ["wave energy"]
        search.save_json(path, self.settings)
        with patch.object(search, "ROOT", self.root), patch.object(sys, "argv", ["funding_search.py", "--check-config", "--no-watch"]):
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(search.main(), 0)
            self.assertIn("wave energy", output.getvalue())
            self.assertIn("Monitored sources: skipped", output.getvalue())
            self.settings["profile"]["scoring"]["focus_groups"] = ["Unknown field"]
            search.save_json(path, self.settings)
            with redirect_stderr(io.StringIO()) as error:
                self.assertEqual(search.main(), 1)
            self.assertIn("Unknown field", error.getvalue())
            self.assertFalse((self.root / "data/runs").exists())

    def test_filtered_nsf_query_does_not_claim_full_coverage(self):
        self.settings["queries"] = [{"agencies": "NSF", "keyword": "ocean"}]
        self.settings["sources"] = []
        search.save_json(self.root / "search_config/search.json", self.settings)
        with (patch.object(search, "ROOT", self.root), patch.object(search, "api_data", side_effect=self.grants),
              patch.object(search, "collect_nsf_catalog", side_effect=self.catalog)):
            self.assertEqual(self.launch(), 0)
            run = self.root / search.read_json(self.root / "data/latest.json")["run_path"]
            self.assertEqual(search.read_json(run / "metadata.json")["nsf_status"], "incomplete")

    def test_nsf_details_do_not_use_the_limit_for_other_notices(self):
        self.settings["profile"]["term_groups"][0].update(terms=["reefs"], keywords=["corals"])
        self.settings["sources"] = []
        search.save_json(self.root / "search_config/search.json", self.settings)
        with (patch.object(search, "ROOT", self.root), patch.object(search, "api_data", side_effect=self.grants) as api,
              patch.object(search, "collect_nsf_catalog", side_effect=self.catalog)):
            self.assertEqual(self.launch("--max-details", "1"), 0)
            details = [call.args[1]["opportunityId"] for call in api.call_args_list if call.args[0] == "fetchOpportunity"]
            self.assertCountEqual(details, [1, 2])

    def test_search_and_replay_use_the_saved_settings(self):
        with (patch.object(search, "ROOT", self.root), patch.object(search, "api_data", side_effect=self.grants) as api,
              patch.object(search, "collect_nsf_catalog", side_effect=self.catalog) as catalog,
              patch.object(search, "watch_source", return_value=dict(self.source, status="ok", sha256="abc")) as watch,
              patch.object(search.requests, "request", side_effect=AssertionError("Unexpected network request")) as network):
            self.assertEqual(self.launch("--max-details", "1"), 0)
            live = self.root / search.read_json(self.root / "data/latest.json")["run_path"]
            saved = search.read_json(live / "search_config.json")
            self.assertEqual(saved["grants"]["max_details"], 1)
            queries = [call.args[1] for call in api.call_args_list if call.args[0] == "search2"]
            common = {"rows": 7, "startRecordNum": 0, "oppStatuses": "posted|forecasted"}
            self.assertCountEqual(queries, [dict(common, agencies="NSF"), dict(common, keyword="bathymetry")])
            details = [call.args[1]["opportunityId"] for call in api.call_args_list if call.args[0] == "fetchOpportunity"]
            self.assertCountEqual(details, [1, 3])
            scores = {row["id"]: row["score"] for row in search.read_json(live / "candidates.json")}
            self.assertEqual(scores, {"1": 0, "2": 0, "3": 8})
            self.check_leads(self.root / "FUNDING_REPORT.html")

            self.settings["report"]["lead_score"] = 20
            search.save_json(self.root / "search_config/search.json", self.settings)
            api.reset_mock()
            self.assertEqual(self.launch("--offline-from", str(live)), 2)
            replay, = [path for path in live.parent.iterdir() if path.is_dir() and path != live]
            self.assertEqual(search.read_json(replay / "search_config.json"), saved)
            self.check_leads(replay / "report.html")
            watch.assert_called_once()
            self.assertEqual(watch.call_args.args[0]["id"], self.source["id"])
            catalog.assert_called_once()
            api.assert_not_called()
            network.assert_not_called()


if __name__ == "__main__":
    unittest.main()
