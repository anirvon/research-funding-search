"""Shared text and record helpers. The search, the NSF catalog, and the report use the same rules."""
import difflib
import hashlib
import html
import json
import re

from bs4 import BeautifulSoup


def clean_text(value):
    raw = str(value or "")
    if "<" not in raw:
        return re.sub(r"\s+", " ", html.unescape(raw)).strip()
    soup = BeautifulSoup(raw, "html.parser")
    for node in soup(["script", "style", "nav", "header", "footer", "noscript"]):
        node.decompose()
    main = soup.find("main") or soup.find("article") or soup
    return re.sub(r"\s+", " ", html.unescape(main.get_text(" ", strip=True))).strip()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


CALCULATED_FIELDS = {"date_state", "score", "matched_terms", "flags"}


def sorted_records(items):
    """Grants.gov returns some lists in a random order. Sort them so that order alone is not a change."""
    return sorted(items or [], key=lambda item: json.dumps(item, sort_keys=True, ensure_ascii=False))


def source_record(row):
    """Return the agency facts of a notice, without calculated fields and without list-order differences."""
    record = {key: value for key, value in row.items() if key not in CALCULATED_FIELDS}
    for key in ("applicant_types", "attachments"):
        if isinstance(record.get(key), list):
            record[key] = sorted_records(record[key])
    return record


def changed_fields(row, old):
    new_record, old_record = source_record(row), source_record(old)
    # A field fetched in only one run cannot establish that the agency changed it.
    return sorted(key for key in new_record.keys() & old_record.keys() if new_record[key] != old_record[key])


def shorten(text, limit=280):
    text = str(text or "").strip()
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + " ..."


def text_changes(old, new, limit=4):
    """Return the changed passages between two source texts, at sentence level."""
    def sentences(text):
        return [part for part in re.split(r"(?<=[.!?;:])\s+", text or "") if part]

    before, after = sentences(old), sentences(new)
    matcher = difflib.SequenceMatcher(None, before, after, autojunk=False)
    changes = [{"removed": shorten(" ".join(before[i1:i2])), "added": shorten(" ".join(after[j1:j2]))}
               for op, i1, i2, j1, j2 in matcher.get_opcodes() if op != "equal"]
    return changes[:limit], len(changes)
