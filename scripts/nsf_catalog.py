"""Collect NSF's public funding catalog without a browser session."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from pathlib import Path
import hashlib
import json
import re
import time
from urllib.parse import urlsplit, urljoin
import xml.etree.ElementTree as ET
from bs4 import BeautifulSoup
from text_tools import clean_text as readable_text, shorten

FEEDS = {
    "new_funding": "https://www.nsf.gov/rss/rss_www_funding.xml",
    "upcoming_dates": "https://www.nsf.gov/rss/rss_www_funding_upcoming.xml",
}
SITEMAP = "https://www.nsf.gov/sitemap.xml"
MONTH_DATE = re.compile(r"([A-Z][a-z]+)\.?\s+(\d{1,2}),?\s+(\d{4})")
# Program-page flags. They tell the reader to check the solicitation. They are not eligibility findings.
PAGE_FLAGS = (("field-fund-lim-on-props-per-org", "Organization types are limited"),
              ("field-fund-lim-on-props-per-pi", "PI types are limited"),
              ("field-funding-addtnl-elig-info", "Additional eligibility information"))


def listed_dates(text):
    """Return ISO dates written as 'Month D, YYYY' or 'Month D YYYY'."""
    found = []
    for month, day, year in MONTH_DATE.findall(text or ""):
        for pattern in ("%B %d %Y", "%b %d %Y"):
            try:
                found.append(datetime.strptime(f"{month} {day} {year}", pattern).date().isoformat())
                break
            except ValueError:
                pass
    return found


def node_text(node):
    return re.sub(r"\s+", " ", node.get_text(" ", strip=True)).strip() if node else ""


def page_facts(soup, text):
    """Read the dates and flags that NSF shows on a program page. Only explicit page text is used."""
    dates = []
    block = soup.select_one(".program-due-dates")
    for item in block.select(".program-due-dates__item") if block else []:
        stage = node_text(item.select_one(".program-due-dates__sub-type")) or "Listed date"
        classes = " ".join(item.get("class", []))
        base = {"stage": stage, "required": "required" in stage.lower() or "item-required" in classes,
                "anytime": "accepted anytime" in stage.lower()}
        entries = item.select(".program-due-dates__due-date-item")
        for entry in entries:
            when = node_text(entry.select_one(".program-due-dates__date-type-date"))
            kind = node_text(entry.select_one(".program-due-dates__date-type"))
            kind = kind.replace(when, "", 1).strip(" -") or "Date"
            found = listed_dates(when)
            dates.append(dict(base, kind=kind, start=found[0] if found else None, end=found[-1] if len(found) > 1 else None,
                              recurrence=node_text(entry.select_one(".program-due-dates__recur-text")), text=when))
        if not entries:
            when = node_text(item.select_one(".program-due-dates__date"))
            found = listed_dates(when)
            dates.append(dict(base, kind="Due date" if found else ("Accepted anytime" if base["anytime"] else "No date shown"),
                              start=found[0] if found else None, end=None, recurrence="", text=when))
    updated = None
    for label in soup.select(".field__inline--label"):
        if "last updated" in node_text(label).lower():
            stamp = label.find_next("time")
            updated = stamp.get("datetime") if stamp else None
    award = node_text(soup.select_one(".field--name-field-funding-anti-funding-desc .field__item"))
    return {"due_dates": dates, "due_time": node_text(soup.select_one(".program-due-dates__due-by-time-text")),
            "page_flags": [label for field, label in PAGE_FLAGS if soup.select_one(".field--name-" + field)],
            "award_info": shorten(award, 300), "page_updated": updated,
            "content_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()}


def next_listed_date(due_dates, as_of):
    """Return (sort date, item) for the next listed date, or None. An open window sorts by its end date."""
    upcoming = []
    for item in due_dates or []:
        start = date.fromisoformat(item["start"]) if item.get("start") else None
        end = date.fromisoformat(item["end"]) if item.get("end") else start
        if end and end >= as_of:
            upcoming.append((start if start and start >= as_of else end, item))
    return min(upcoming, key=lambda pair: pair[0]) if upcoming else None


def describe_due(item):
    """Label a listed NSF date by its submission stage."""
    if item.get("anytime") and not item.get("start"):
        return item.get("stage", "Accepted anytime")
    if item.get("end") and item.get("end") != item.get("start"):
        when = f"{item['start']} to {item['end']}"
    else:
        when = item.get("start") or item.get("text") or "no date shown"
    return f"{item.get('stage', 'Listed date')} — {item.get('kind', 'Date')}: {when}"


def catalog_with_facts(run_dir):
    """Return catalog rows with page facts. Older runs get a derived file; their original records do not change."""
    path = Path(run_dir) / "nsf/catalog.json"
    rows = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    missing = [row for row in rows if row.get("status") == "ok" and "due_dates" not in row]
    if not missing:
        return rows
    derived_path = Path(run_dir) / "nsf/page_facts.json"
    derived = json.loads(derived_path.read_text(encoding="utf-8")) if derived_path.exists() else {}
    changed = False
    for row in missing:
        if row["url"] not in derived:
            snapshot = Path(run_dir) / row["saved_html"] if row.get("saved_html") else None
            if snapshot and snapshot.exists():
                body = snapshot.read_bytes()
                derived[row["url"]] = page_facts(BeautifulSoup(body, "html.parser"),
                                                 readable_text(body.decode("utf-8", errors="replace")))
            else:
                derived[row["url"]] = {}
            changed = True
        row.update(derived[row["url"]])
    if changed:
        derived_path.write_text(json.dumps(derived, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return rows


def parse_sitemap(body):
    tree = ET.fromstring(body)
    if tree.tag.rsplit("}", 1)[-1] == "sitemapindex":
        return "index", [e.text for e in tree.findall("{*}sitemap/{*}loc")]
    if tree.tag.rsplit("}", 1)[-1] != "urlset":
        raise ValueError("Expected an NSF sitemap index or URL list")
    return "urls", [{"url": e.findtext("{*}loc"), "lastmod": e.findtext("{*}lastmod")} for e in tree.findall("{*}url")]


def parse_feed(body):
    tree = ET.fromstring(body)
    if tree.tag != "rss":
        raise ValueError("Expected an NSF RSS feed")
    entries = [{"title": e.findtext("title", ""), "url": e.findtext("link", ""),
                "published": e.findtext("pubDate", ""), "description": e.findtext("description", "")}
               for e in tree.findall("./channel/item")]
    if not entries:
        raise ValueError("NSF feed returned no items; check coverage")
    return entries


def program_key(url):
    parsed = urlsplit(url or "")
    if parsed.hostname == "www.nsf.gov" and parsed.path.startswith("/funding/opportunities/"):
        return "https://www.nsf.gov/" + "/".join(parsed.path.strip("/").split("/")[:3])
    return url.rstrip("/")


def program_url(url):
    parsed = urlsplit(url or "")
    return parsed.hostname == "www.nsf.gov" and bool(re.fullmatch(r"/funding/opportunities/[^/]+/?", parsed.path))


def catalog_target(url, funding_urls, baseline_urls=()):
    """Use a real document URL when the sitemap has no program landing page."""
    key = program_key(url)
    return key if key in funding_urls or key in baseline_urls else url.rstrip("/")


def retry_failed_pages(catalog, fetch_page, seeds, pause=time.sleep):
    """Retry failed pages once at a slower rate. Keep the first failure in the retry record."""
    results, attempts = list(catalog), []
    for index, row in enumerate(catalog):
        if row.get("status") == "ok":
            continue
        pause(0.5)
        updated = fetch_page((row["url"], seeds.get(row["url"], {})))
        attempts.append({"url": row["url"], "initial_error": row.get("error"), "retry_status": updated["status"],
                         "retry_error": updated.get("error"), "checked_utc": datetime.now(timezone.utc).isoformat()})
        results[index] = updated
    return results, attempts


def collect_nsf_catalog(root, run_dir, previous_dir, request, clean_text, relevance, profile):
    folder = run_dir / "nsf"
    folder.mkdir(exist_ok=True)
    snapshots = folder / "pages"
    snapshots.mkdir(exist_ok=True)
    now = datetime.now(timezone.utc)
    errors, notes, feed_rows, sitemap_rows = [], [], [], []
    checks = []

    def save(path, data):
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    def download(url, path):
        response = request(url)
        path.write_bytes(response.content)
        if response.status_code != 200 or not response.content:
            raise ValueError(f"HTTP {response.status_code}; no usable public document at {url}")
        return response.content

    pending, visited = [SITEMAP], set()
    while pending:
        url = pending.pop(0)
        if url in visited:
            continue
        if len(visited) >= 100:
            errors.append("NSF sitemap exceeded the page limit")
            break
        if urlsplit(url).hostname != "www.nsf.gov":
            errors.append("NSF sitemap pointed outside www.nsf.gov")
            continue
        visited.add(url)
        try:
            kind, entries = parse_sitemap(download(url, folder / f"sitemap_{len(visited):02d}.xml"))
            if kind == "index":
                pending.extend(entries)
            else:
                sitemap_rows.extend(entries)
        except Exception as error:
            errors.append("NSF sitemap: " + str(error))
    if not sitemap_rows:
        errors.append("NSF sitemap returned no URLs")
    funding_urls = {r["url"].rstrip("/"): r for r in sitemap_rows if "/funding/opportunities/" in (r.get("url") or "")}
    seeds = {url: row for url, row in funding_urls.items() if program_url(url)}
    sitemap_program_count = len(seeds)
    prior_urls_path = previous_dir / "nsf/funding_urls.json"
    if prior_urls_path.exists():
        prior_urls = {row["url"]: row for row in json.loads(prior_urls_path.read_text())}
        for url, row in funding_urls.items():
            if url not in prior_urls or row.get("lastmod") != prior_urls[url].get("lastmod"):
                key = catalog_target(url, funding_urls)
                if program_url(program_key(key)):
                    seed = seeds.setdefault(key, dict(funding_urls.get(key, {"url": key, "lastmod": None})))
                    seed["force_refresh"] = True
    if not seeds:
        errors.append("NSF sitemap returned no program or Dear Colleague Letter pages")
    save(folder / "funding_urls.json", list(funding_urls.values()))
    for name, url in FEEDS.items():
        try:
            rows = parse_feed(download(url, folder / f"{name}.xml"))
            checks.append({"source": name, "status": "ok", "count": len(rows), "url": url})
            for row in rows:
                row["feed"] = name
                row["description"] = clean_text(row["description"])
                feed_rows.append(row)
                key = catalog_target(row["url"], funding_urls)
                if program_url(program_key(key)):
                    seeds.setdefault(key, dict(funding_urls.get(key, {"url": key, "lastmod": None})))
        except Exception as error:
            errors.append("NSF feed " + name + ": " + str(error))
            checks.append({"source": name, "status": "failed", "url": url})
    save(folder / "feed_items.json", feed_rows)
    baseline_path = root / "search_config/nsf_browser_baseline.json"
    baseline = json.loads(baseline_path.read_text()) if baseline_path.exists() else {"rows": []}
    baseline_rows = {program_key(row["URL"]): row for row in baseline.get("rows", [])}
    for url in baseline_rows:
        seeds.setdefault(url, {"url": url, "lastmod": None})
    old_file = previous_dir / "nsf/catalog.json"
    previous = json.loads(old_file.read_text()) if old_file.exists() else []
    documents_by_program = {}
    for url in funding_urls:
        documents_by_program.setdefault(program_key(url), []).append(url)
    for row in previous:
        key = catalog_target(row["url"], funding_urls, baseline_rows)
        # Older runs can contain a parent URL inferred from an archived document.
        if row.get("error") and key not in funding_urls and key not in baseline_rows and key in documents_by_program:
            for document in documents_by_program[key]:
                seeds.setdefault(document, dict(funding_urls[document]))
            continue
        seeds.setdefault(key, dict(funding_urls.get(key, {"url": key, "lastmod": None})))

    def fetch_page(item):
        url, source = item
        key = hashlib.sha256(url.encode()).hexdigest()
        body, transport, checked_utc = None, "live", now.isoformat()
        try:
            if body is None:
                response = request(url)
                if response.status_code != 200 or not response.content:
                    raise ValueError(f"HTTP {response.status_code}; public page was not available")
                if not program_url(program_key(response.url)):
                    raise ValueError("The opportunity redirected outside the NSF funding catalog")
                body = response.content
            soup = BeautifulSoup(body, "html.parser")
            heading = soup.find("h1")
            text = clean_text(body.decode("utf-8", errors="replace"))
            if not heading or len(text) < 40 or re.search(r"confirm you are human|verify.*not a robot|human verification|access denied", text[:800], re.I):
                raise ValueError("The page is empty, blocked, or has no opportunity heading")
            title = clean_text(str(heading))
            page_headers = " ".join(h.get_text(" ", strip=True) for h in soup.find_all(["h1", "h2", "h3"]))
            status = "listed_current_on_" + baseline.get("observed_on", "unknown") if url in baseline_rows else "needs_eligibility_review"
            if re.search(r"archived funding opportunity|no longer receiving proposals", page_headers, re.I):
                status = "archived_or_not_accepting"
            description = soup.find("meta", attrs={"name": "description"})
            description = description.get("content", "") if description else text[:450]
            links = sorted({urljoin(url, a["href"]) for a in soup.find_all("a", href=True) if "/solicitation" in a["href"]})
            score, terms = relevance(text, profile, title)
            row = {"url": url, "title": title, "description": description, "page_status": status, "status": "ok",
                   "kind": "Dear Colleague Letter" if "/dcl-" in url else ("Program" if program_url(url) else "Funding document"),
                   "score": score, "matched_terms": terms,
                   "lastmod": source.get("lastmod"), "checked_utc": checked_utc, "transport": transport,
                   "sha256": hashlib.sha256(body).hexdigest(), "solicitation_links": links,
                   "listed_in_browser_baseline": url in baseline_rows,
                   **page_facts(soup, text)}
            snapshot = snapshots / (key + ".html")
            snapshot.write_bytes(body)
            row["saved_html"] = str(snapshot.relative_to(run_dir))
            return row
        except Exception as error:
            return {"url": url, "title": baseline_rows.get(url, {}).get("Title", "Title not fetched"),
                    "status": "needs_review", "error": str(error), "score": 0, "page_status": "unknown",
                    "kind": "Dear Colleague Letter" if "/dcl-" in url else ("Program" if program_url(url) else "Funding document"),
                    "listed_in_browser_baseline": url in baseline_rows}
    print(f"NSF catalog: checking {len(seeds)} program, letter, and document pages.", flush=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        catalog = list(pool.map(fetch_page, sorted(seeds.items())))
    first_failures = [r for r in catalog if r["status"] != "ok"]
    retries = []
    if first_failures:
        save(folder / "initial_failed_pages.json", first_failures)
        print(f"NSF catalog: retrying {len(first_failures)} failed pages at a slower rate.", flush=True)
        catalog, retries = retry_failed_pages(catalog, fetch_page, seeds)
        save(folder / "retry_attempts.json", retries)
    failed = [r for r in catalog if r["status"] != "ok"]
    if failed:
        errors.append(f"NSF catalog: {len(failed)} pages could not be read. See the NSF catalog report.")
    missing_baseline = sorted(set(baseline_rows) - {r["url"] for r in catalog if r["status"] == "ok"})
    old_urls_path = previous_dir / "nsf/funding_urls.json"
    old_urls = json.loads(old_urls_path.read_text()) if old_urls_path.exists() else []
    old_map = {r["url"].rstrip("/"): r for r in old_urls}
    if old_map and len(funding_urls) < len(old_map) * 0.8:
        errors.append("NSF sitemap has more than 20% fewer funding URLs than the previous run. Check its coverage.")
    changed_urls = [r for u, r in funding_urls.items() if u not in old_map or r.get("lastmod") != old_map[u].get("lastmod")]
    save(folder / "catalog.json", catalog)
    save(folder / "changed_urls.json", changed_urls)
    summary = {
        "status": "incomplete" if errors else "public sources checked", "sitemap_documents": len(visited),
        "sitemap_funding_urls": len(funding_urls), "sitemap_program_pages": sitemap_program_count,
        "catalog_pages": len(catalog), "pages_read": len(catalog) - len(failed), "pages_failed": len(failed),
        "recovery": {"attempted": len(retries), "recovered": sum(r["retry_status"] == "ok" for r in retries)},
        "cached_pages": sum(r.get("transport", "").startswith("cache") for r in catalog),
        "fetch_policy": "live requests for all catalog pages; no cached response reuse",
        "browser_baseline_date": baseline.get("observed_on"), "browser_baseline_count": len(baseline_rows),
        "baseline_pages_not_read": missing_baseline, "feeds": checks, "errors": errors,
        "new_or_changed_document_urls": len(changed_urls), "first_document_baseline": not bool(old_urls),
        "limits": [
            "A sitemap is not a promise that NSF lists every opportunity there.",
            "The browser export was checked once. The script does not repeat a CAPTCHA or use browser cookies.",
            "All catalog pages are retained. Topic scores and archived labels do not establish applicant eligibility.",
            "A changed sitemap date can reflect a page update. Read the current solicitation before applying.",
        ],
    }
    save(folder / "coverage.json", summary)
    return summary
