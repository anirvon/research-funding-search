"""Protect applicant findings from unsupported approval and stale source evidence."""
from datetime import date
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from eligibility_output import category_label, eligibility_badge
from review_state import curated_state, merge_manual_source_checks


class EligibilityTests(unittest.TestCase):
    def fixture(self):
        eligibility = {
            "checked": "2026-11-07",
            "rules": [{"source_id": "rules", "url": "https://agency.gov/rules", "section": "III", "finding": "Companies allowed"}],
            "source_evidence": {"rules": "reviewed"},
            "organization": {"status": "allowed", "label": "Yes — company type allowed"},
            "llc": {"status": "restricted", "label": "Yes — ownership rules apply"},
        }
        return {"id": "example", "verified_on": "2026-11-07", "review": {"eligibility": eligibility}}

    def test_company_type_does_not_erase_remaining_company_conditions(self):
        row = self.fixture()
        self.assertIn("company type allowed", category_label(row, "organization"))
        self.assertIn("ownership rules apply", category_label(row, "llc"))
        self.assertIn("specific company rules apply", eligibility_badge(row))
        self.assertNotIn("Confirmed for this team", eligibility_badge(row))

    def test_positive_label_needs_a_saved_source_finding(self):
        row = self.fixture()
        row["review"]["eligibility"].pop("rules")
        self.assertEqual(category_label(row, "llc"), "Applicant category not reviewed")
        self.assertEqual(eligibility_badge(row), "Applicant category not reviewed")

    def test_eligibility_source_change_requires_review_even_if_science_review_is_recent(self):
        row = self.fixture()
        state = curated_state(row, date(2026, 11, 7), [{"id": "rules", "status": "ok", "sha256": "changed"}])
        self.assertTrue(state["needs_new_review"])
        self.assertIn("Prior finding; needs review", category_label(state, "organization"))
        self.assertIn("Prior eligibility findings", eligibility_badge(state))

    def test_old_eligibility_review_is_not_renewed_by_a_recent_science_review(self):
        row = self.fixture()
        row["review"]["eligibility"]["checked"] = "2026-09-01"
        state = curated_state(row, date(2026, 11, 7), [{"id": "rules", "status": "ok", "sha256": "reviewed"}])
        self.assertTrue(state["needs_new_review"])
        self.assertEqual(state["review"]["eligibility"]["checked"], "2026-09-01")

    def test_new_run_failure_or_missing_source_is_not_hidden_by_old_manual_check(self):
        manual = [{"id": "rules", "status": "ok", "sha256": "reviewed", "checked_utc": "2026-11-07T16:00:00+00:00"}]
        failed = [{"id": "rules", "status": "needs_manual_check", "checked_utc": "2026-12-07T16:00:00+00:00"}]
        start = "2026-12-07T15:00:00+00:00"
        self.assertEqual(merge_manual_source_checks(failed, manual, start), failed)
        self.assertEqual(merge_manual_source_checks([], manual, start), [])

    def test_later_manual_check_can_complete_an_older_report(self):
        manual = [{"id": "rules", "status": "ok", "sha256": "reviewed", "checked_utc": "2026-11-07T16:00:00+00:00"}]
        self.assertEqual(merge_manual_source_checks([], manual, "2026-11-07T15:00:00+00:00"), manual)
        self.assertEqual(merge_manual_source_checks([], manual, None), [])


if __name__ == "__main__":
    unittest.main()
