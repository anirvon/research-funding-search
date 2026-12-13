"""Check stage dates, change detection, NSF page dates, review links, and source-change text."""
from datetime import date, datetime, timezone
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import funding_search
import nsf_catalog
import report_output
from review_state import curated_state, source_text, store_evidence
from text_tools import digest, text_changes

PAGE = """<html><head><script>{"currentQuery":{"utm_source":"%s"}}</script></head><body><main><h1>Example program</h1>
<div class="program-due-dates"><div class="program-due-dates__items">
<div class="program-due-dates__item program-due-dates__item-required">
<div class="program-due-dates__sub-type"> Letter of intent required </div>
<div class="program-due-dates__date">Due December 2, 2026</div></div>
<div class="program-due-dates__item program-due-dates__item--calendar">
<div class="program-due-dates__sub-type"> Full proposal </div>
<div class="program-due-dates__due-date-item"><div class="program-due-dates__year">2027</div>
<div class="program-due-dates__date-type"><span class="program-due-dates__date-type-date">August 15 2027
 - October 15, 2027 </span> - Window </div>
<div class="program-due-dates__recur-text">August 15 - October 15, Annually Thereafter</div></div></div>
</div><div class="program-due-dates__due-by-time-text"><p>Due by 5pm submitting organization's local time</p></div></div>
<div class="field field--name-field-fund-lim-on-props-per-org"><h3 class="field__label">Limited</h3></div>
<p>Program text with enough words.</p></main>
<footer><span class="field__inline--label label__inline">Last updated: </span><time datetime="2026-10-05">October 5</time></footer>
</body></html>"""

ANYTIME = """<main><h1>Core program</h1><div class="program-due-dates"><div class="program-due-dates__items">
<div class="program-due-dates__item program-due-dates__item--aa"><div class="program-due-dates__sub-type">
Full proposal accepted anytime</div></div></div></div></main>"""


def plain(markup):
    return re.sub(r"<[^>]+>", "", markup)


def facts(markup):
    return nsf_catalog.page_facts(BeautifulSoup(markup, "html.parser"), funding_search.clean_text(markup))


class PageDateTests(unittest.TestCase):
    def test_reads_stage_labels_windows_and_flags(self):
        result = facts(PAGE % "email")
        loi, window = result["due_dates"]
        self.assertEqual((loi["stage"], loi["start"], loi["required"]), ("Letter of intent required", "2026-12-02", True))
        self.assertEqual((window["kind"], window["start"], window["end"]), ("Window", "2027-08-15", "2027-10-15"))
        self.assertEqual(result["page_flags"], ["Organization types are limited"])
        self.assertEqual(result["page_updated"], "2026-10-05")
        self.assertIn("5pm", result["due_time"])

    def test_text_hash_ignores_tracking_scripts(self):
        self.assertEqual(facts(PAGE % "email")["content_sha256"], facts(PAGE % "govdelivery")["content_sha256"])

    def test_next_date_uses_stage_order_and_open_windows(self):
        dates = facts(PAGE % "x")["due_dates"]
        when, item = nsf_catalog.next_listed_date(dates, date(2026, 11, 8))
        self.assertEqual((when.isoformat(), item["stage"]), ("2026-12-02", "Letter of intent required"))
        when, item = nsf_catalog.next_listed_date(dates, date(2027, 9, 1))
        self.assertEqual(when.isoformat(), "2027-10-15")
        self.assertIn("Window: 2027-08-15 to 2027-10-15", nsf_catalog.describe_due(item))
        self.assertIsNone(nsf_catalog.next_listed_date(dates, date(2027, 11, 1)))

    def test_accepted_anytime_comes_only_from_page_text(self):
        row = {"due_dates": facts(ANYTIME)["due_dates"]}
        self.assertEqual(report_output.listed_date_cell(row, date(2026, 11, 8)), "Full proposal accepted anytime")
        self.assertEqual(report_output.listed_date_cell({"due_dates": []}, date(2026, 11, 8)), "No date on the program page")


class StageDateTests(unittest.TestCase):
    row = {"id": "loi", "title": "Example", "status": "open_short_loi_optional", "verified_on": "2026-11-07",
           "deadline": "2026-11-17", "deadline_label": "Optional letter of intent", "full_deadline": "2027-02-09"}

    def test_passed_optional_letter_keeps_full_proposal_route(self):
        state = curated_state(self.row, date(2026, 11, 20))
        self.assertEqual(state["date_state"], "future_date_check_earlier_stages")
        self.assertEqual(state["next_date"], "2027-02-09")
        self.assertIn("optional first-stage date has passed", state["stage_note"])
        self.assertEqual([r["id"] for r in report_output.recommendation_groups([state])["ranked"]], ["loi"])

    def test_passed_required_first_stage_is_not_treated_as_open(self):
        state = curated_state(dict(self.row, status="open_abstract_required"), date(2026, 11, 20))
        self.assertEqual(state["date_state"], "past_date_check_amendment")
        self.assertFalse(report_output.recommendation_groups([state])["ranked"])

    def test_stale_review_states_its_age(self):
        state = curated_state(self.row, date(2026, 12, 20))
        self.assertIn("43 days old", state["review_reasons"][0])
        html = plain(report_output.review_due_table([state], date(2026, 12, 20)))
        self.assertIn("43 days old", html)
        self.assertIn("2027-02-09 (in 51 days)", html)

    def test_dates_table_includes_full_proposal_stage(self):
        state = curated_state(self.row, date(2027, 1, 1))
        html = plain(report_output.near_dates({"ranked": [], "support": [], "recheck": [state]}, date(2027, 1, 1)))
        self.assertIn("Full proposal deadline", html)
        self.assertIn("2027-02-09 (in 39 days)", html)


class ChangeTests(unittest.TestCase):
    def test_details_first_fetched_are_not_an_agency_change(self):
        old = {"id": "1", "title": "Ocean research", "close_date": "01/10/2027"}
        new = dict(old, description="Coastal habitats", score=5)
        self.assertEqual(funding_search.changed_records([new], [old])["changed"], [])
        self.assertEqual(funding_search.changed_records([old], [new])["changed"], [])
        new["close_date"] = "01/15/2027"
        self.assertEqual(funding_search.changed_records([new], [old])["changed"], ["1"])

    def test_applicant_type_order_is_not_a_change(self):
        old = {"id": "1", "title": "A", "applicant_types": [{"id": "22"}, {"id": "00"}]}
        new = {"id": "1", "title": "A", "applicant_types": [{"id": "00"}, {"id": "22"}], "score": 9}
        self.assertEqual(funding_search.changed_records([new], [old])["changed"], [])
        self.assertEqual(funding_search.changed_records([dict(new, title="B")], [old])["changed"], ["1"])

    def make_run(self, root, name, stamp, catalog, candidates=()):
        run = root / "data/runs" / name
        (run / "nsf").mkdir(parents=True)
        (run / "metadata.json").write_text(json.dumps({"mode": "live public-source search", "created_utc": stamp, "as_of": "2026-11-08"}))
        (run / "nsf/catalog.json").write_text(json.dumps(catalog))
        (run / "candidates.json").write_text(json.dumps(list(candidates)))
        return run

    def test_changes_section_reports_new_pages_dates_and_notices(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            base = {"status": "ok", "score": 12, "content_sha256": "a", "kind": "Program"}
            due = [{"stage": "Full proposal", "kind": "Deadline date", "start": "2027-03-04", "end": None}]
            old_catalog = [dict(base, url="https://www.nsf.gov/funding/opportunities/x", title="X", due_dates=due)]
            new_due = [dict(due[0], start="2027-04-01")]
            new_catalog = [dict(old_catalog[0], due_dates=new_due, content_sha256="b"),
                           dict(base, url="https://www.nsf.gov/funding/opportunities/y", title="Y", due_dates=[])]
            notice = {"id": "5", "number": "N-1", "title": "Notice", "agency": "NSF", "url": "https://www.grants.gov/x/5",
                      "applicant_types": [{"id": "22"}, {"id": "00"}]}
            self.make_run(root, "old", "2026-11-01T00:00:00+00:00", old_catalog, [notice])
            run = self.make_run(root, "new", "2026-11-08T00:00:00+00:00", new_catalog,
                                [dict(notice, applicant_types=[{"id": "00"}, {"id": "22"}])])
            meta = json.loads((run / "metadata.json").read_text())
            changes = report_output.run_changes(root, run, meta)
            self.assertEqual(changes["previous"].name, "old")
            funding_search.save_json(run / "search_config.json", {"queries": [{"keyword": "water"}]})
            funding_search.save_json(changes["previous"] / "search_config.json", {"queries": [{"keyword": "reefs"}]})
            self.assertTrue(report_output.run_changes(root, run, meta)["settings_changed"])
            self.assertEqual([r["title"] for r in changes["new_pages"]], ["Y"])
            self.assertEqual(len(changes["date_changed"]), 1)
            self.assertEqual(changes["grants_changed"], [])
            links = report_output.ReviewLinks({"ranked": []}, {}, [])
            html = report_output.changes_section(changes, links, date(2026, 11, 8))
            self.assertIn("Before: Full proposal — Deadline date: 2027-03-04", html)
            self.assertIn('href="#change-new-nsf-catalog-pages"', html)
            self.assertIn('id="change-new-nsf-catalog-pages"', html)
            self.assertIn("No change: ", html)
            leads = report_output.leads_section(new_catalog, links, changes, date(2026, 11, 8))
            self.assertLess(leads.index(">X<"), leads.index(">Y<"), "A changed lead with a date sorts before an undated one")
            self.assertIn("New in this search", leads)
            self.assertIn("Listed dates changed", leads)
            quiet = report_output.leads_section([dict(new_catalog[1], score=3)], links, None, date(2026, 11, 8))
            self.assertIn("No unreviewed NSF page meets these conditions", quiet)

    def test_review_links_mark_reviewed_and_screened_records(self):
        reviewed = {"id": "p", "url": "https://www.nsf.gov/funding/opportunities/p-program/nsf26-506/solicitation", "grants_id": 7}
        screened = [{"url": "https://www.grants.gov/search-results-detail/9", "finding": "Not a short route.", "checked": "2026-11-07"}]
        links = report_output.ReviewLinks({"ranked": [reviewed]}, {"p": 1}, screened)
        self.assertEqual(links.for_url("https://www.nsf.gov/funding/opportunities/p-program"), ("Reviewed: rank #1", "#p"))
        self.assertEqual(links.for_grants(7)[1], "#p")
        self.assertIn("Screened 2026-11-07", links.for_grants("9")[0])
        self.assertIsNone(links.for_url("https://www.nsf.gov/funding/opportunities/other"))


PROFILE = json.loads((Path(__file__).resolve().parents[1] / "search_config/examples/physics.json").read_text(encoding="utf-8"))["profile"]


class FocusScoringTests(unittest.TestCase):
    def score(self, text, title=""):
        return funding_search.relevance(text, PROFILE, title)

    def test_directorate_and_eager_boilerplate_do_not_score(self):
        text = ("Directorate for Mathematical and Physical Sciences. Early-concept Grants for Exploratory Research (EAGER). "
                "Proposals that are better fits to the Small Business Innovation Research (SBIR) or Small Business Technology "
                "Transfer (STTR) programs should go there.")
        self.assertEqual(self.score(text)[0], 0)

    def test_one_passing_mention_is_not_a_topic_match(self):
        self.assertEqual(self.score("Synthesis of molecules. Projects may use machine learning.")[0], 0)
        self.assertEqual(self.score("Machine learning models. Machine learning for synthesis.")[0], 5)

    def test_title_match_counts_double(self):
        self.assertEqual(self.score("A program.", "Gravitational Physics")[0], 10)

    def test_text_after_program_contacts_does_not_score(self):
        text = "Synopsis. " + "A study of molecules. " * 12 + "Program contacts. Related programs: Plasma Physics, Nuclear Physics."
        self.assertEqual(self.score(text)[0], 0)

    def test_hardware_title_penalty_and_software_exemption(self):
        score, terms = self.score("Astronomy software. Astronomy datasets.", "Astronomical Sciences Technology and Instrumentation")
        self.assertEqual(score, 10 + 5 - 8)
        self.assertTrue(any(term.startswith("hardware build: instrumentation") for term in terms))
        self.assertEqual(self.score("Software. Software tools.", "Software and Hardware Foundations")[0], 10)

    def test_hardware_body_penalty_needs_more_hardware_than_focus_words(self):
        text = "We build a prototype device. Fabrication of the prototype. Sensor hardware."
        self.assertEqual(self.score(text)[0], -8)
        focused = "Physics data analysis. Physics software. Data analysis of physics. A detector prototype and hardware exist."
        self.assertGreater(self.score(focused)[0], 0)
        self.assertFalse(any(term.startswith("hardware") for term in self.score(focused)[1]))

    def test_training_programs_are_penalized(self):
        self.assertEqual(self.score("Astronomy. Astronomy.", "Astronomy Research Experiences for Undergraduates Sites")[0], 10 - 6)

    def test_old_profile_format_still_scores_one_match(self):
        self.assertEqual(funding_search.relevance("New sbir opportunity", {"term_groups": [{"weight": 2, "terms": ["SBIR"]}]})[0], 2)

    def test_hardware_call_leaves_the_ranked_list(self):
        row = {"id": "inst", "title": "NSF instrument call", "status": "open_conditional", "verified_on": "2026-11-07",
               "ranking_note": {"group": "hardware"}}
        groups = report_output.recommendation_groups([curated_state(row, date(2026, 11, 8))])
        self.assertEqual([r["id"] for r in groups["hardware"]], ["inst"])
        self.assertFalse(groups["ranked"])


ROOT = Path(__file__).resolve().parents[1]


class TeamFitTests(unittest.TestCase):
    def state(self, identifier, title, priority, rating):
        row = {"id": identifier, "title": title, "priority": priority, "status": "open_conditional", "verified_on": "2026-11-07",
               "url": "https://example.org/" + identifier, "team_fit": {"rating": rating, "summary": "S.", "gaps": ["G."]}}
        return curated_state(row, date(2026, 11, 8))

    def test_team_fit_orders_calls_but_nsf_stays_first(self):
        rows = [self.state("a", "NSF A", 1, "good"), self.state("b", "NSF B", 2, "strong"),
                self.state("c", "DOE C", 3, "strong"), self.state("d", "NASA D", 0, "partial")]
        ranked = [r["id"] for r in report_output.recommendation_groups(rows)["ranked"]]
        self.assertEqual(ranked, ["b", "a", "c", "d"])

    def test_weak_team_fit_moves_to_watch(self):
        groups = report_output.recommendation_groups([self.state("w", "AFOSR W", 1, "weak")])
        self.assertEqual([r["id"] for r in groups["watch"]], ["w"])
        self.assertFalse(groups["ranked"])

    def test_team_fit_is_shown_with_member_names_and_gaps(self):
        team = {"members": [{"id": "alex", "name": "Alex Example", "skills": ["AI"], "public_sources": [], "unconfirmed": []}]}
        row = {"id": "x", "title": "X", "url": "https://example.org/x",
               "team_fit": {"rating": "strong", "summary": "Fits.", "covered": {"alex": "PI work."},
                            "gaps": ["Customers."], "team_conditions": ["Work in the U.S."], "checked": "2026-11-08"}}
        card = report_output.opportunity_card(row, 1, date(2026, 11, 8), team)
        for text in ("Team fit", "Strong.", "Alex Example", "PI work.", "Customers.", "Work in the U.S."):
            self.assertIn(text, card)
        self.assertIn("Main gap:", report_output.team_fit_line(row))

    def test_archived_report_ignores_current_team_fit(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            run = root / "run"
            (root / "data").mkdir()
            run.mkdir()
            row = {"id": "t", "url": "https://www.nsf.gov/funding/opportunities/t", "title": "NSF T", "status": "open_conditional",
                   "verified_on": datetime.now(report_output.HST).date().isoformat()}
            (run / "metadata.json").write_text(json.dumps({"as_of": row["verified_on"]}))
            (run / "shortlist.json").write_text(json.dumps([row]))
            (root / "data/opportunities.json").write_text(json.dumps([row]))
            (root / "data/team_fit.json").write_text(json.dumps({"checked": "2026-11-08", "fit": {"t": {"rating": "weak", "summary": "W."}}}))
            current, archive = root / "FUNDING_REPORT.html", run / "report.html"
            report_output.render_report(run, current, root, current_review=True)
            report_output.render_report(run, archive, root)
            self.assertIn("<h4>Team fit</h4>", current.read_text())
            self.assertIn("<strong>Weak.</strong>", current.read_text())
            self.assertIn("Watch items and weak matches", current.read_text())
            self.assertNotIn("Team fit", archive.read_text())
            self.assertIn('class="rank">#1', archive.read_text())

    def test_member_who_is_not_counted_is_not_mentioned(self):
        team = {"members": [{"id": "alex", "name": "Alex Example"},
                            {"id": "casey", "name": "Casey Sample", "plan_status": "not_counted", "plan_note": "Unavailable for this project."}]}
        row = {"id": "x", "title": "X", "url": "https://example.org/x",
               "team_fit": {"rating": "strong", "summary": "Fits.", "covered": {"alex": "PI.", "casey": "Readout."},
                            "checked": "2026-11-08"}}
        card = report_output.opportunity_card(row, 1, date(2026, 11, 8), team)
        self.assertIn("Alex Example", card)
        self.assertNotIn("Casey", card)
        self.assertNotIn("Readout.", card)
        counted = {"members": [dict(member, plan_status="counted") for member in team["members"]]}
        self.assertIn("Casey Sample", report_output.opportunity_card(row, 1, date(2026, 11, 8), counted))

    def test_every_reviewed_call_has_a_valid_team_fit(self):
        rows = json.loads((ROOT / "data/opportunities.json").read_text(encoding="utf-8"))
        review = json.loads((ROOT / "data/team_fit.json").read_text(encoding="utf-8"))
        members = json.loads((ROOT / "search_config/team.json").read_text(encoding="utf-8"))["members"]
        team = {m["id"] for m in members}
        hidden = [m["name"].split()[0] for m in members if m.get("plan_status") == "not_counted"]
        for row in rows:
            fit = review["fit"].get(row["id"])
            self.assertIsNotNone(fit, row["id"])
            self.assertIn(fit["rating"], report_output.FIT_ORDER, row["id"])
            self.assertLessEqual(set(fit.get("covered", {})), team, row["id"])
            shown = json.dumps({key: value for key, value in fit.items() if key != "covered"})
            for name in hidden:
                self.assertNotIn(name, shown, row["id"] + " names a member who is not counted")


class StandaloneReportTests(unittest.TestCase):
    def test_web_links_open_in_new_tab_and_anchors_do_not(self):
        self.assertIn('target="_blank" rel="noopener"', report_output.link("https://www.nsf.gov/x", "NSF"))
        self.assertNotIn("target=", report_output.link("#top", "Top"))

    def test_back_links_reach_the_top(self):
        self.assertIn('href="#top"', report_output.back_to_ranked_list())
        self.assertIn('href="#recommendations"', report_output.back_to_ranked_list())
        html = report_output.page("T", "<p>x</p>")
        self.assertIn('<main id="top">', html)
        self.assertIn('class="to-top" href="#top"', html)

    def test_project_files_are_marked_and_degrade_without_the_marker(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            run = root / "data/runs/r"
            (run / "nsf").mkdir(parents=True)
            (run / "metadata.json").write_text(json.dumps({"mode": "offline replay"}))
            report_output.publish_run(root, run)
            self.assertIn("fundingReportProjectFiles = true", (root / report_output.LOCAL_MARKER).read_text())
            html = (run / "report.html").read_text()
            self.assertIn('<script src="../../../reports/report_files.js"></script>', html)
            self.assertIn('class="local-file" href="../../../reports/index.html"', html)
            self.assertIn("if (!window.fundingReportProjectFiles)", html)
            self.assertIn("standalone-note", html)
            index = (root / "reports/index.html").read_text()
            self.assertNotIn("FUNDING_REPORT.html", index)
            self.assertNotIn("funding_review.md", index)

            with patch.object(funding_search, "ROOT", root), patch.object(sys, "argv", ["funding_search.py", "--rebuild-reports"]):
                with patch("builtins.print") as output:
                    self.assertEqual(funding_search.main(), 0)
                output.assert_any_call("Open " + str(root / "reports/index.html"))

    def test_first_report_uses_only_verified_source_text(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "data/runs/r/sources/sea.txt"
            path.parent.mkdir(parents=True)
            text = "Program details. Applications close January 15, 2027. Other news."
            path.write_text(text)
            source = {"id": "sea", "url": "https://example.org/sea", "label": "Marine & coastal", "highlight": "Applications close"}
            check = dict(source, sha256=digest(text), status="ok")
            html = report_output.source_highlights(root, [check], [source])
            self.assertIn("Marine &amp; coastal", html)
            self.assertIn("Applications close January 15, 2027.", html)
            self.assertNotIn("Other news", html)
            path.write_text("Applications close tomorrow.")
            self.assertNotIn("Applications close", report_output.source_highlights(root, [check], [source]))

    def test_score_column_follows_the_heading(self):
        for labels, values in [(["Score", "Notice"], ["10", "Study"]), (["Notice", "Topic score"], ["Study", "0 (Title only)"])]:
            html = BeautifulSoup(report_output.table(labels, [values]), "html.parser")
            self.assertEqual(html.select_one("td.score").get_text(), values[labels.index(html.select_one("th.score").get_text())])

    def test_same_date_and_title_keep_both_sources(self):
        stage = {"stage": "Full proposal", "start": "2027-01-20"}
        page = {"title": "Ocean science", "url": "https://example.org/program", "score": 12, "status": "ok", "due_dates": [stage]}
        notice = {"title": "Ocean science", "url": "https://example.org/grant", "portal_status": "posted", "close_date": "01/20/2027"}
        html = report_output.unreviewed_dates([page], [notice], date(2027, 1, 7), 45, {})
        result = BeautifulSoup(html, "html.parser")
        self.assertEqual(len(result.select("tbody tr")), 1)
        self.assertIn("20 Jan 2027", result.get_text())
        self.assertCountEqual([link["href"] for link in result.select("tbody a")], [page["url"], notice["url"]])

    def test_unreviewed_dates_show_window_stages_and_skip_forecasts(self):
        stage = {"stage": "Full proposal", "start": "2027-01-04", "end": "2027-01-29"}
        page = {"url": "https://example.org/window", "title": "Research program", "status": "ok", "score": 12, "due_dates": [stage]}
        notice = {"url": "https://example.org/call", "title": "Test call", "portal_status": "posted", "close_date": "01/06/2027", "score": 10}
        candidates = [notice, dict(notice, title="Future call", portal_status="forecasted")]
        html = report_output.unreviewed_dates([page], candidates, date(2026, 12, 13), 45, {})
        self.assertIn("Full proposal window opens", html)
        self.assertNotIn("window closes", html)
        self.assertIn("Test call", html)
        self.assertNotIn("Future call", html)
        html = report_output.unreviewed_dates([page], candidates, date(2027, 1, 15), 45, {})
        self.assertIn("Full proposal window closes", html)
        self.assertNotIn("window opens", html)
        self.assertNotIn("Test call", html)

    def test_first_report_shows_matches_and_title_only_limits(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            run = root / "data/runs/r"
            (run / "nsf").mkdir(parents=True)
            page = {"title": "Ocean cores", "url": "https://example.org/cores", "score": 8, "status": "ok", "matched_terms": ["coral reefs"]}
            notice = {"id": "1", "title": "Ocean program", "url": "https://example.org/sea", "agency": "NOAA", "score": 0}
            funding_search.save_json(run / "metadata.json", {"mode": "live public-source search"})
            funding_search.save_json(run / "search_config.json", {"report": {"lead_score": 10, "min_score": 8}})
            funding_search.save_json(run / "nsf/catalog.json", [page])
            funding_search.save_json(run / "candidates.json", [notice])
            funding_search.save_json(run / "source_checks.json", [{"id": "sea_grant", "url": "https://example.org/grants", "status": "ok"}])
            report_output.publish_run(root, run)
            html = BeautifulSoup((run / "report.html").read_text(), "html.parser")
            summary = html.select_one("#recommendations")
            self.assertIn("Search results", summary.get_text())
            self.assertIn("0 of 1", summary.get_text())
            self.assertIn("coral reefs", summary.get_text())
            self.assertIn("https://example.org/grants", [a["href"] for a in summary.select("a")])
            self.assertNotIn("Ocean cores", html.select_one("#leads").get_text())
            self.assertIn("coral reefs", html.select_one("#catalog").get_text())
            self.assertIn("Title only", html.select_one("#other-notices").get_text())
            self.assertIsNone(html.select_one("#other-recommendations"))

            notice.update(description="Research on coral reefs.", score=8, matched_terms=["coral reefs"])
            funding_search.save_json(run / "candidates.json", [notice])
            report_output.publish_run(root, run)
            html = BeautifulSoup((run / "report.html").read_text(), "html.parser")
            self.assertIn("Ocean program", html.select_one("#recommendations").get_text())
            self.assertNotIn("Title only", html.select_one("#other-notices").get_text())

    def test_nsf_catalog_links_to_its_own_search_report(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for mode in ("offline replay", "live public-source search"):
                with self.subTest(mode=mode):
                    run = root / "data/runs" / mode
                    (run / "nsf").mkdir(parents=True)
                    (run / "metadata.json").write_text(json.dumps({"mode": mode}))
                    (run / "nsf/catalog.json").write_text("[]")
                    (run / "nsf/changed_urls.json").write_text("[]")
                    report_output.publish_run(root, run, latest=mode == "live public-source search")
                    catalog = (run / "nsf/catalog.html").read_text()
                    self.assertIn('href="../report.html">Search report</a>', catalog)
                    self.assertNotIn("FUNDING_REPORT.html", catalog)


class SourceChangeTests(unittest.TestCase):
    def test_changed_passages_are_shown(self):
        passages, total = text_changes("Deadline is March 2. Budget is $300,000. Track 1 only.",
                                       "Deadline is April 6. Budget is $300,000. Track 1 only.")
        self.assertEqual(total, 1)
        self.assertEqual(passages[0], {"removed": "Deadline is March 2.", "added": "Deadline is April 6."})

    def test_evidence_store_keeps_reviewed_text_for_a_later_diff(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            old_text, new_text = "Applicants must be U.S. companies. Due March 2.", "Applicants must be U.S. companies. Due April 6."
            for name, text in (("a", old_text), ("b", new_text)):
                (root / "data/runs" / name / "sources").mkdir(parents=True)
                (root / "data/runs" / name / "sources/notice.txt").write_text(text + "\n", encoding="utf-8")
            (root / "data/opportunities.json").write_text(json.dumps([{"id": "x", "source_evidence": {"notice": digest(old_text)}}]))
            self.assertEqual(store_evidence(root), 1)
            (root / "data/runs/a/sources/notice.txt").unlink()
            self.assertEqual(source_text(root, "notice", digest(old_text)), old_text)
            row = {"id": "x", "title": "X", "status": "open_conditional", "verified_on": "2026-11-07",
                   "source_evidence": {"notice": digest(old_text)}}
            state = curated_state(row, date(2026, 11, 8), [{"id": "notice", "status": "ok", "sha256": digest(new_text), "url": "u"}])
            html = report_output.source_change_html(state, root)
            self.assertIn("Reviewed: Due March 2.", html)
            self.assertIn("Now: Due April 6.", html)


if __name__ == "__main__":
    unittest.main()
