"""Apply date and source checks without renewing a manual review."""
from datetime import datetime
import json
from pathlib import Path
import shutil

from text_tools import digest

REVIEW_LIMIT_DAYS = 35


def parse_date(value):
    if not value:
        return None
    for pattern in ("%m/%d/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(str(value), pattern).date()
        except ValueError:
            pass
    return None


def date_state(value, status, as_of):
    closing = parse_date(value)
    if status == "forecasted":
        return "forecast_only"
    if status in ("closed", "archived"):
        return status
    if closing is None:
        return "date_unknown"
    if closing < as_of:
        return "past_date_check_amendment"
    if (closing - as_of).days > 1826:
        return "possible_placeholder_date"
    if closing == as_of:
        return "due_today_check_time"
    return "future_date_check_earlier_stages"


def first_stage_optional(row):
    """Only a reviewed status can make the first stage optional. A blank or later date never does."""
    return "optional" in str(row.get("status", ""))


def stage_dates(row):
    """Return each dated submission stage of a reviewed record, with its stage label."""
    stages = []
    if row.get("deadline"):
        stages.append({"label": row.get("deadline_label") or "Listed date; confirm the stage", "date": row["deadline"],
                       "time": row.get("deadline_time", ""), "first": True})
    if row.get("full_deadline") and row["full_deadline"] != row.get("deadline"):
        stages.append({"label": "Full proposal deadline", "date": row["full_deadline"], "time": "", "first": False})
    return stages


def days_text(value, as_of):
    due = parse_date(value)
    if not due:
        return ""
    days = (due - as_of).days
    if days == 0:
        return "today"
    if days == 1:
        return "tomorrow"
    return f"in {days} days" if days > 0 else f"passed {-days} days ago"


def curated_state(row, as_of, source_checks=None, review_days=REVIEW_LIMIT_DAYS):
    result = dict(row)
    checked = parse_date(row.get("verified_on"))
    result["review_age_days"] = (as_of - checked).days if checked else None
    result["needs_new_review"] = not checked or (as_of - checked).days > review_days
    reasons = []
    if not checked:
        reasons.append("The manual review has no valid date")
    elif result["needs_new_review"]:
        reasons.append(f"The manual review is {result['review_age_days']} days old; the limit is {review_days} days")
    if row.get("deadline"):
        state = date_state(row["deadline"], row.get("status"), as_of)
        if state == "past_date_check_amendment" and row.get("full_deadline") and first_stage_optional(row):
            later = date_state(row["full_deadline"], row.get("status"), as_of)
            if later != "past_date_check_amendment":
                state = later
                result["stage_note"] = ("The optional first-stage date has passed. "
                                        "The reviewed full-proposal date remains: " + row["full_deadline"] + ".")
        result["date_state"] = state
    else:
        result["date_state"] = "read_status_and_conditions"
    upcoming = [stage for stage in stage_dates(row) if parse_date(stage["date"]) and parse_date(stage["date"]) >= as_of]
    if upcoming:
        result["next_date"], result["next_date_label"] = upcoming[0]["date"], upcoming[0]["label"]
    eligibility = row.get("review", {}).get("eligibility", {})
    eligibility_date = parse_date(eligibility.get("checked"))
    alerts = []
    if eligibility and (not eligibility_date or (as_of - eligibility_date).days > review_days):
        alerts.append(f"The applicant-category review is more than {review_days} days old or has no valid date")

    changed_sources = []
    if source_checks is not None:
        checks = {item["id"]: item for item in source_checks}
        science = row.get("review", {}).get("science", {})
        evidence = {**science.get("source_evidence", {}), **row.get("source_evidence", {}), **eligibility.get("source_evidence", {})}
        for source_id, expected in evidence.items():
            actual = checks.get(source_id)
            if not actual or actual.get("status") != "ok":
                alerts.append("Reviewed source could not be checked: " + source_id)
            elif actual.get("sha256") != expected:
                alerts.append("Source changed since the manual review: " + source_id)
                changed_sources.append({"id": source_id, "reviewed": expected, "current": actual.get("sha256"),
                                        "url": actual.get("url", "")})
    result["review_alerts"] = alerts
    result["changed_sources"] = changed_sources
    result["review_reasons"] = reasons + alerts
    if alerts:
        result["needs_new_review"] = True
    return result


def merge_manual_source_checks(run_checks, manual_checks, run_started):
    """Use later manual checks for a saved run, without hiding failures in a newer run."""
    merged = {item["id"]: item for item in run_checks}
    try:
        started = datetime.fromisoformat(run_started)
    except (TypeError, ValueError):
        return list(merged.values())
    for item in manual_checks:
        try:
            checked = datetime.fromisoformat(item["checked_utc"])
            existing = merged.get(item["id"], {}).get("checked_utc")
            existing_time = datetime.fromisoformat(existing) if existing else started
            use_manual = checked > max(started, existing_time)
        except (KeyError, TypeError, ValueError):
            continue
        if use_manual:
            merged[item["id"]] = item
    return list(merged.values())


def _read(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def reviewed_hashes(root):
    """Return {source_id: {sha256}} for every hash that a manual review cites."""
    found = {}

    def add(evidence):
        for source_id, sha in (evidence or {}).items():
            found.setdefault(source_id, set()).add(sha)

    for row in _read(root / "data/opportunities.json", []):
        add(row.get("source_evidence"))
    for review in _read(root / "data/opportunity_reviews.json", {}).values():
        add(review.get("science", {}).get("source_evidence"))
        add(review.get("eligibility", {}).get("source_evidence"))
    return found


def _candidate_texts(root, source_id, sha):
    yield root / "data/evidence" / source_id / (sha + ".txt")
    yield from sorted((root / "data/runs").glob("*/sources/" + source_id + ".txt"), reverse=True)
    yield from sorted(root.glob("research/**/sources/" + source_id + ".txt"))


def source_text(root, source_id, sha):
    """Find the saved readable text whose hash is sha. Return None when no saved copy matches."""
    for path in _candidate_texts(Path(root), source_id, sha):
        if path.exists():
            text = path.read_text(encoding="utf-8", errors="replace").rstrip("\n")
            if digest(text) == sha:
                return text
    return None


def store_evidence(root):
    """Keep a copy of each source text that a manual review cites, so a later change can be shown as text."""
    root = Path(root)
    stored = 0
    for source_id, hashes in reviewed_hashes(root).items():
        for sha in hashes:
            target = root / "data/evidence" / source_id / (sha + ".txt")
            if target.exists():
                continue
            for path in _candidate_texts(root, source_id, sha):
                if path == target or not path.exists():
                    continue
                if digest(path.read_text(encoding="utf-8", errors="replace").rstrip("\n")) == sha:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(path, target)
                    stored += 1
                    break
    return stored
