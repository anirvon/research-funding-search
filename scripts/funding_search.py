#!/usr/bin/env python3
"""Search public funding notices and keep dated local records. No account or API key is required."""

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
import functools
import io
import zipfile
import xml.etree.ElementTree as ET
import html
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from zoneinfo import ZoneInfo

import requests
from nsf_catalog import collect_nsf_catalog
from search_config import read_settings, search_queries, settings_path
from review_state import date_state, curated_state, store_evidence
from report_output import new_run_directory, publish_run, rebuild_reports, local_time
from text_tools import changed_fields, clean_text, digest, sorted_records

ROOT = Path(__file__).resolve().parents[1]
API = "https://api.grants.gov/v1/api/"
HST = ZoneInfo("Pacific/Honolulu")


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def read_json(path, fallback=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else fallback


def request(url, payload=None):
    last_error = None
    for attempt in range(3):
        try:
            response = requests.request("POST" if payload is not None else "GET", url, json=payload,
                                        headers={"User-Agent": "FundingResearch/1.0 (public opportunity review)"}, timeout=(10, 30))
            response.raise_for_status()
            return response
        except requests.RequestException as error:
            last_error = error
            if attempt < 2:
                time.sleep(attempt + 1)
    status = getattr(getattr(last_error, "response", None), "status_code", None)
    detail = f"HTTP {status}" if status is not None else type(last_error).__name__
    raise RuntimeError(f"Request failed: {url}: {detail}")


def api_data(endpoint, payload, raw_path):
    result = request(API + endpoint, payload).json()
    result.pop("token", None)
    save_json(raw_path, result)
    if result.get("errorcode") != 0 or not isinstance(result.get("data"), dict):
        raise ValueError(f"Invalid API result for {endpoint}")
    return result["data"]


def collect_search(query, fetch, max_pages=30, rows=100, statuses="posted|forecasted"):
    """Read all pages. Treat repeated or missing pages as incomplete coverage."""
    hits = {}
    offset = 0
    for page in range(max_pages):
        payload = {"rows": rows, "startRecordNum": offset, "oppStatuses": statuses}
        payload.update(query)
        data = fetch(payload, page)
        if not isinstance(data.get("oppHits"), list) or "hitCount" not in data:
            raise ValueError("Search result is missing oppHits or hitCount")
        batch = data["oppHits"]
        total = int(data["hitCount"])
        before = len(hits)
        for row in batch:
            hits[str(row["id"])] = row
        if total == 0:
            return []
        if not batch or len(hits) == before:
            raise ValueError(f"Pagination stopped before all {total} results were read")
        offset += len(batch)
        if offset >= total:
            if len(hits) < total:
                raise ValueError("Duplicate records made search coverage incomplete")
            return list(hits.values())
    raise ValueError(f"Search exceeded the {max_pages}-page limit. Narrow the query.")


@functools.lru_cache(maxsize=None)
def term_pattern(term):
    return re.compile(r"(?<!\w)" + re.escape(term.lower()) + r"(?!\w)")


def term_hits(text, terms):
    return {term: len(term_pattern(term).findall(text)) for term in terms if term_pattern(term).search(text)}


def relevance(text, profile, title=""):
    """Score topic overlap to order records for review. A score is not a fit or eligibility finding.

    The rules are in the "scoring" and "penalties" entries of the search profile. Without them, one match gives the group weight.
    """
    rules = profile.get("scoring", {})
    body = clean_text(text)
    for marker in rules.get("score_until", []):
        index = body.find(marker)
        if index > 200:
            body = body[:index]
    lower, title_lower = body.lower(), clean_text(title).lower()
    for phrase in rules.get("ignore_phrases", []):
        lower, title_lower = lower.replace(phrase.lower(), " "), title_lower.replace(phrase.lower(), " ")
    min_hits, multiplier, focus = rules.get("min_body_hits", 1), rules.get("title_multiplier", 1), set(rules.get("focus_groups", []))
    score, matched, focus_hits, title_groups = 0, [], 0, set()
    for group in profile["term_groups"]:
        terms = group.get("terms", []) + group.get("keywords", [])
        body_found = term_hits(lower, terms)
        title_found = term_hits(title_lower, terms + group.get("title_terms", []))
        count = sum(body_found.values())
        if group.get("name") in focus:
            focus_hits += count
        if title_found:
            score += group["weight"] * multiplier
            title_groups.add(group.get("name"))
        elif count >= min_hits:
            score += group["weight"]
        else:
            continue
        matched.extend(term for term in list(title_found) + list(body_found) if term not in matched)
    for penalty in profile.get("penalties", []):
        in_title = term_hits(title_lower, penalty.get("title_terms", []))
        if title_groups & set(penalty.get("title_exempt_groups", [])):
            in_title = {}
        body_found = term_hits(lower, penalty.get("body_terms", []))
        count = sum(body_found.values())
        # Body words alone apply a penalty only when they outnumber the focus words. A passing mention does not.
        in_body = bool(body_found) and count >= penalty.get("min_body_hits", 1) and count > focus_hits
        if in_title or in_body:
            score += penalty["weight"]
            words = list(in_title) + [term for term in sorted(body_found, key=body_found.get, reverse=True) if term not in in_title]
            matched.append(penalty["name"].lower() + ": " + ", ".join(words[:4]))
    return score, matched


def detail_fields(detail):
    synopsis = detail.get("synopsis") or detail.get("forecast") or {}
    attachments = []
    for folder in detail.get("synopsisAttachmentFolders", []):
        for item in folder.get("synopsisAttachments", []):
            attachments.append({"id": item.get("id"), "name": item.get("fileName"), "updated": item.get("lastUpdatedDate")})
    return {
        "description": clean_text(synopsis.get("synopsisDesc") or synopsis.get("forecastDesc")),
        "applicant_types": sorted_records(synopsis.get("applicantTypes")),
        "eligibility_text": clean_text(synopsis.get("applicantEligibilityDesc")),
        "award_ceiling": synopsis.get("awardCeiling"),
        "award_floor": synopsis.get("awardFloor"),
        "cost_sharing": synopsis.get("costSharing"),
        "deadline_text": synopsis.get("responseDateDesc", ""),
        "source_deadline": synopsis.get("responseDate", ""),
        "announcement_url": synopsis.get("fundingDescLinkUrl", ""),
        "contact": synopsis.get("agencyContactEmail", ""),
        "updated": synopsis.get("lastUpdatedDate", ""),
        "attachments": sorted_records(attachments),
    }


def classify(row, detail, profile, as_of):
    fields = detail_fields(detail) if detail else {}
    title = html.unescape(row.get("title") or detail.get("opportunityTitle", ""))
    content = title + " " + fields.get("description", "") + " " + fields.get("eligibility_text", "")
    score, matched = relevance(fields.get("description", "") + " " + fields.get("eligibility_text", ""), profile, title)
    flags = ["Applicant eligibility and page limits need manual review."]
    if any(term.startswith("hardware build:") for term in matched):
        flags.append("Hardware-build terms found. Check whether the work needs a hardware prototype.")
    if re.search(r"young (faculty|investigator)|university research|graduate fellowship|early career|EPSCoR", title, re.I):
        flags.append("Check appointment or institution limits.")
    if re.search(r"SBIR|STTR", content, re.I):
        flags.append("Check company ownership, PI employment, work location, and research-partner rules.")
    if re.search(r"citizen|clearance|export.control|foreign", content, re.I):
        flags.append("Read citizenship, foreign participation, and data-access clauses.")
    if re.search(r"letter of intent|pre.application|step.1|white.paper|abstract", content, re.I):
        flags.append("Check the earlier submission stage and its deadline.")
    if not detail:
        flags.append("Full API details were not fetched.")
    return {
        "id": str(row["id"]), "number": row.get("number", detail.get("opportunityNumber", "")), "title": title,
        "agency": row.get("agencyCode", detail.get("owningAgencyCode", "")), "portal_status": row.get("oppStatus", "unknown"),
        "open_date": row.get("openDate", ""), "close_date": row.get("closeDate", ""),
        "date_state": date_state(row.get("closeDate"), row.get("oppStatus"), as_of),
        "score": score, "matched_terms": matched, "flags": flags,
        "url": "https://www.grants.gov/search-results-detail/" + str(row["id"]), **fields,
    }


def windows_download(url, path):
    """Use the Windows HTTPS client when WSL cannot connect to a public source."""
    if not shutil.which("powershell.exe") or not shutil.which("wslpath"):
        raise RuntimeError("Windows download fallback is unavailable")
    windows_path = subprocess.check_output(["wslpath", "-w", str(path)], text=True, timeout=5).strip()
    payload = base64.b64encode(json.dumps({"url": url, "path": windows_path}).encode("utf-8")).decode("ascii")
    command = (
        "$taskData = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('" + payload + "')) | ConvertFrom-Json; "
        "$ProgressPreference = 'SilentlyContinue'; $ErrorActionPreference = 'Stop'; "
        "Invoke-WebRequest -UseBasicParsing -Uri $taskData.url -OutFile $taskData.path -TimeoutSec 25"
    )
    encoded = base64.b64encode(command.encode("utf-16le")).decode("ascii")
    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
                   check=True, timeout=35, capture_output=True)
    return path.read_bytes()


def watch_source(source, run_dir):
    result = {"id": source["id"], "url": source["url"], "checked_utc": datetime.now(timezone.utc).isoformat()}
    try:
        folder = run_dir / "sources"
        folder.mkdir(exist_ok=True)
        try:
            response = request(source["url"])
            body = response.content
            if response.status_code == 202 and not body:
                raise ValueError("HTTP 202 with an empty page. This source needs a browser check.")
            result["final_url"] = response.url
            result["http_status"] = response.status_code
            result["transport"] = "Python requests"
        except RuntimeError as error:
            if not source.get("windows_fallback", False):
                raise
            result["initial_error"] = str(error)
            result["initial_transport"] = "Python requests"
            body = windows_download(source["url"], folder / (source["id"] + ".download"))
            result["transport"] = "Windows HTTPS fallback"
            result["http_status"] = None
        if body.startswith(b"%PDF"):
            path = folder / (source["id"] + ".pdf")
            path.write_bytes(body)
            if not shutil.which("pdftotext"):
                raise RuntimeError("PDF saved, but pdftotext is not installed")
            text_path = path.with_suffix(".txt")
            subprocess.run(["pdftotext", "-layout", str(path), str(text_path)], check=True, timeout=30, capture_output=True)
            text = re.sub(r"\s+", " ", text_path.read_text(encoding="utf-8", errors="replace")).strip()
        elif body.startswith(b"PK") and source.get("format") == "docx":
            path = folder / (source["id"] + ".docx")
            path.write_bytes(body)
            with zipfile.ZipFile(io.BytesIO(body)) as archive:
                document = ET.fromstring(archive.read("word/document.xml"))
            pieces = [element.text or "" for element in document.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t")]
            text = re.sub(r"\s+", " ", " ".join(pieces)).strip()
        else:
            path = folder / (source["id"] + ".html")
            path.write_bytes(body)
            text = clean_text(body.decode("utf-8", errors="replace"))
        if len(text) < source.get("min_chars", 250):
            raise ValueError("Page has too little readable text. Check it in a browser.")
        if re.search(r"verify you are human|just a moment\.\.\.|access denied|request rejected", text[:1000], re.I):
            raise ValueError("The source returned a blocked page.")
        expected = source.get("expected_text")
        if expected and expected.lower() not in text.lower():
            raise ValueError("Expected page text is absent. Check for a changed page or access block.")
        (folder / (source["id"] + ".txt")).write_text(text + "\n", encoding="utf-8")
        result.update(status="ok", sha256=digest(text), saved_path=str(path.relative_to(run_dir)))
    except Exception as error:
        result.update(status="needs_manual_check", error=str(error))
    return result


def changed_records(records, previous):
    old = {row["id"]: row for row in previous}
    new = [row["id"] for row in records if row["id"] not in old]
    changed = [row["id"] for row in records if row["id"] in old and changed_fields(row, old[row["id"]])]
    missing = sorted(set(old) - {row["id"] for row in records})
    return {"new": new, "changed": changed, "not_returned": missing}


def markdown_cell(value):
    return str(value or "").replace("|", "/").replace("\n", " ")


def write_report(run_dir, metadata, candidates, shortlist, watches, changes, min_score=1):
    lines = [
        "# Funding search refresh", "",
        f"Run started: {local_time(metadata)}. Run: {metadata['run_id']}.", "",
        f"Mode: **{metadata['mode']}**. Coverage: **{metadata['coverage']}**.", "",
        "This file is a search result, not an eligibility decision. Read the full notice and its amendments before applying.",
        "A future closing date does not prove that an earlier required step is still open. A short pitch is not a short full proposal.", "",
        f"Searches: {metadata['search_ok']}/{metadata['search_total']} complete. Notices retained: {len(candidates)}.",
        f"New notices: {len(changes['new'])}. Changed notices: {len(changes['changed'])}. Not returned: {len(changes['not_returned'])}.",
        "A notice not returned by a search is not automatically closed.",
        "Changes in search scope or the number of detailed records can also change these counts.", "", "## Reviewed shortlist", "",
        "These entries keep their original manual review date. A successful download does not renew the eligibility review.", "",
        "| Priority | Opportunity | Short stage | Follow-up stage | Next date | Manual status | Review date |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in sorted(shortlist, key=lambda r: (not r["title"].startswith("NSF"), r["priority"])):
        status = row["status"] + ("; REVIEW DUE" if row["needs_new_review"] else "")
        if row.get("date_state") == "past_date_check_amendment":
            status += "; DATE HAS PASSED"
        values = [row["priority"], f"[{row['title']}]({row['url']})", row["short_stage"], row.get("full_stage", "Verify in notice"),
                  row.get("deadline") or "See conditions", status, row["verified_on"]]
        lines.append("| " + " | ".join(markdown_cell(value) for value in values) + " |")
    lines.extend(["", "## Source checks", "", "| Source | Result | Change |", "|---|---|---|"])
    for row in watches:
        lines.append(f"| [{row['id']}]({row['url']}) | {markdown_cell(row.get('error') or row['status'])} | {row.get('change', 'unknown')} |")
    lines.extend(["", "## Checks that need attention", ""])
    lines.extend(["- " + error for error in metadata["errors"]] or ["None."])
    lines.extend(["", "## Candidates for manual review", "",
                  "The score measures topic overlap. It does not measure eligibility or the probability of an award.", "",
                  "| Score | Notice | Agency | Portal date | Date check |", "|---|---|---|---|---|"])
    ranked = sorted(candidates, key=lambda row: (-row["score"], row["title"]))
    for row in ranked:
        if row["score"] < min_score and not row["agency"].startswith("NSF"):
            continue
        values = [row["score"], f"[{row['number']}: {row['title']}]({row['url']})", row["agency"], row["close_date"], row["date_state"]]
        lines.append("| " + " | ".join(markdown_cell(value) for value in values) + " |")
    lines.extend(["", "All results and eligibility flags are in candidates.json. The complete search responses are in raw/.",
                  "Read search_config/manual_searches.md for contract portals, state notices, and review steps not covered by the API.", ""])
    (run_dir / "report.md").write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, help="Use this search file instead of search_config/search.local.json or search_config/search.json.")
    parser.add_argument("--check-config", action="store_true", help="Check the search settings and list the queries without contacting any sources.")
    parser.add_argument("--max-details", type=int, help="Override the ranked detail limit. All NSF and curated IDs are also checked.")
    parser.add_argument("--no-watch", action="store_true", help="Skip static source checks and mark coverage incomplete.")
    parser.add_argument("--offline-from", type=Path, help="Rebuild a report from a saved run. This does not verify current information.")
    parser.add_argument("--as-of", type=date.fromisoformat, help="Override the Hawaii calendar date for review or testing.")
    parser.add_argument("--rebuild-reports", action="store_true", help="Refresh readable reports from saved data without a search.")
    args = parser.parse_args()
    if (args.offline_from or args.rebuild_reports) and (args.config or args.check_config or args.no_watch or args.max_details is not None):
        print("Use search settings for a new search. A replay or rebuild uses the saved settings.", file=sys.stderr)
        return 1
    if args.rebuild_reports:
        if args.offline_from:
            parser.error("--rebuild-reports and --offline-from cannot be combined")
        store_evidence(ROOT)
        rebuild_reports(ROOT)
        print("Open " + str(ROOT / "reports/index.html"))
        return 0
    if args.offline_from:
        config = read_json(args.offline_from / "search_config.json", {})
    else:
        path = settings_path(ROOT, args.config)
        try:
            config = read_settings(path)
        except (OSError, ValueError, KeyError, TypeError) as error:
            print(f"Check {path}: {error}", file=sys.stderr)
            return 1
        if args.max_details is not None:
            if args.max_details < 0:
                print("--max-details must be zero or greater", file=sys.stderr)
                return 1
            config["grants"]["max_details"] = args.max_details
        if args.no_watch:
            config["watch_sources"] = False

    profile = config.get("profile", {})
    queries = search_queries(config) if config else []
    sources = config.get("sources", [])
    grants = config.get("grants", {})
    report = config.get("report", {})
    if args.check_config:
        print(f"Settings: {path}")
        for group in profile["term_groups"]:
            print(f"Field: {group['name']} (weight {group['weight']})")
        print(f"Grants.gov queries: {len(queries)}. Ranked detail limit: {grants['max_details']}.")
        for query in queries:
            print(" ", query)
        print("Agency prefixes:", ", ".join(profile["agency_prefixes"]) or "all returned agencies")
        print("Monitored sources:", len(sources) if config["watch_sources"] else "skipped")
        print("NSF lead score:", report["lead_score"])
        print("Settings checked. No search was run.")
        return 0
    curated = read_json(ROOT / "data/opportunities.json")
    reviews = read_json(ROOT / "data/opportunity_reviews.json", {})
    curated = [dict(row, review=reviews.get(row["id"], {})) for row in curated]
    now = datetime.now(timezone.utc)
    as_of = args.as_of or now.astimezone(HST).date()
    run_dir = new_run_directory(ROOT, now, replay=bool(args.offline_from))
    run_id = run_dir.name
    save_json(run_dir / "search_config.json", config)
    previous_index = read_json(ROOT / "data/latest.json", {})
    previous_dir = ROOT / previous_index.get("run_path", "data/nonexistent")
    previous_candidates = read_json(previous_dir / "candidates.json", [])
    previous_watches = {row["id"]: row for row in read_json(previous_dir / "source_checks.json", [])}
    errors = []
    search_ok = 0
    search_total = len(queries)
    nsf_coverage = {}
    nsf_api_search_ok = False
    nsf_details_complete = False
    if args.offline_from:
        old_dir = args.offline_from.resolve()
        candidates = read_json(old_dir / "candidates.json")
        watches = read_json(old_dir / "source_checks.json", [])
        if candidates is None:
            parser.error("--offline-from must point to a saved run with candidates.json")
        if (old_dir / "nsf").exists():
            shutil.copytree(old_dir / "nsf", run_dir / "nsf")
        nsf_coverage = read_json(old_dir / "nsf/coverage.json", {})
        original = read_json(old_dir / "metadata.json", {})
        search_ok = original.get("search_ok", 0)
        search_total = original.get("search_total", search_total)
        nsf_api_search_ok = original.get("nsf_api_search_ok", False)
        nsf_details_complete = original.get("nsf_details_complete", False)
        errors.append("Offline replay. No source was checked again.")
        for row in candidates:
            row["date_state"] = date_state(row.get("close_date"), row.get("portal_status"), as_of)
    else:
        raw_dir = run_dir / "raw"
        raw_dir.mkdir()
        hits = {}
        for index, query in enumerate(queries):
            print(f"Search {index + 1}/{len(queries)}: {query}", flush=True)
            try:
                def fetch(payload, page):
                    return api_data("search2", payload, raw_dir / f"search_{index:02d}_{page:03d}.json")
                found = collect_search(query, fetch, grants["max_pages"], grants["rows"], grants["statuses"])
                hits.update({str(row["id"]): row for row in found})
                search_ok += 1
                if query == {"agencies": "NSF"}:
                    nsf_api_search_ok = bool(found) and {"posted", "forecasted"}.issubset(grants["statuses"].split("|"))
                    if not found:
                        errors.append("NSF Grants.gov search unexpectedly returned zero notices. Check coverage.")
            except Exception as error:
                errors.append(f"Search {query}: {error}")
        save_json(run_dir / "search_hits.json", list(hits.values()))
        prefixes = tuple(profile["agency_prefixes"])
        scoped_hits = [row for row in hits.values() if not prefixes or row.get("agencyCode", "").startswith(prefixes)]
        detail_ids = {str(row["grants_id"]) for row in curated if row.get("grants_id")}
        detail_ids.update(str(row["id"]) for row in scoped_hits if row.get("agencyCode", "").startswith("NSF"))
        remaining = [row for row in scoped_hits if str(row["id"]) not in detail_ids]
        ranked = sorted(remaining, key=lambda row: -relevance("", profile, row.get("title", ""))[0])
        detail_ids.update(str(row["id"]) for row in ranked[:grants["max_details"]])
        details = {}

        def fetch_detail(identifier):
            try:
                data = api_data("fetchOpportunity", {"opportunityId": int(identifier)}, raw_dir / f"detail_{identifier}.json")
                return identifier, data, None
            except Exception as error:
                return identifier, {}, f"Detail {identifier}: {error}"

        with ThreadPoolExecutor(max_workers=4) as pool:
            for identifier, detail, error in pool.map(fetch_detail, sorted(detail_ids)):
                if error:
                    errors.append(error)
                else:
                    details[identifier] = detail
        candidates = [classify(row, details.get(str(row["id"]), {}), profile, as_of) for row in scoped_hits]
        nsf_ids = {str(row["id"]) for row in hits.values() if row.get("agencyCode", "").startswith("NSF")}
        nsf_details_complete = bool(nsf_ids) and nsf_ids.issubset(details) and (not prefixes or "NSF".startswith(prefixes))
        print("Checking the NSF catalog, new funding feed, and due-date feed.", flush=True)
        try:
            nsf_coverage = collect_nsf_catalog(ROOT, run_dir, previous_dir, request, clean_text, relevance, profile)
            errors.extend(nsf_coverage["errors"])
        except Exception as error:
            nsf_coverage = {"status": "incomplete", "error": str(error)}
            errors.append("NSF catalog check failed: " + str(error))
            save_json(run_dir / "nsf_failure.json", nsf_coverage)
        watches = []
        if not config["watch_sources"]:
            errors.append("Static source checks were skipped.")
        else:
            print(f"Checking {len(sources)} primary sources.", flush=True)

            def check(source):
                return watch_source(source, run_dir)

            with ThreadPoolExecutor(max_workers=4) as pool:
                watches = list(pool.map(check, sources))
            for row in watches:
                if row["status"] != "ok":
                    errors.append("Source " + row["id"] + ": " + row.get("error", "unknown error"))
                before = previous_watches.get(row["id"], {})
                old_hash = before.get("sha256") or before.get("last_good_sha256")
                if row["status"] == "ok":
                    row["change"] = "baseline" if not old_hash else ("changed" if old_hash != row["sha256"] else "unchanged")
                    row["last_good_sha256"] = row["sha256"]
                else:
                    row["change"] = "unknown"
                    row["last_good_sha256"] = old_hash
    shortlist = [curated_state(row, as_of, watches, report.get("review_days", 35)) for row in curated]
    changes = changed_records(candidates, previous_candidates)
    metadata = {
        "run_id": run_id, "created_utc": now.isoformat(), "created_local": now.astimezone(HST).isoformat(),
        "as_of": as_of.isoformat(), "timezone": "Pacific/Honolulu", "previous_run": previous_index.get("run_path"),
        "nsf_status": nsf_coverage.get("status", "not_checked") if nsf_api_search_ok and nsf_details_complete else "incomplete",
        "nsf_api_search_ok": nsf_api_search_ok, "nsf_details_complete": nsf_details_complete,
        "mode": "offline replay" if args.offline_from else "live public-source search",
        "search_ok": search_ok, "search_total": search_total,
        "coverage": "partial" if errors else "configured sources checked",
        "errors": errors, "limits": ["SAM.gov contract search and linked document review need a manual check.",
                                    "Topic scores do not prove eligibility. Static page checks do not renew manual review dates."],
    }
    save_json(run_dir / "metadata.json", metadata)
    save_json(run_dir / "candidates.json", candidates)
    save_json(run_dir / "shortlist.json", shortlist)
    save_json(run_dir / "source_checks.json", watches)
    save_json(run_dir / "changes.json", changes)
    write_report(run_dir, metadata, candidates, shortlist, watches, changes, report.get("min_score", 1))
    if not args.offline_from:
        store_evidence(ROOT)
        temporary = ROOT / "data/latest.json.tmp"
        save_json(temporary, {"run_path": str(run_dir.relative_to(ROOT)), "report_path": "FUNDING_REPORT.html",
                              "as_of": as_of.isoformat(), "coverage": metadata["coverage"]})
        temporary.replace(ROOT / "data/latest.json")
    publish_run(ROOT, run_dir, latest=not bool(args.offline_from))
    report_path = run_dir / "report.html" if args.offline_from else ROOT / "FUNDING_REPORT.html"
    display = str(report_path).replace("/mnt/c/", "C:/")
    print(f"OPEN THIS REPORT: {display}", flush=True)
    print(f"Run started: {local_time(metadata)}", flush=True)
    print(f"Archive: {run_dir.name}", flush=True)
    print(f"Coverage: {metadata['coverage']}. Checks that need attention: {len(errors)}.", flush=True)
    for error in errors:
        print("  - " + error, flush=True)
    return 2 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
