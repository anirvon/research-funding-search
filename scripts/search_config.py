"""Read one complete set of search settings and prepare the Grants.gov queries."""

import json
import re


def settings_path(root, selected):
    if selected:
        return selected
    local = root / "search_config/search.local.json"
    return local if local.exists() else root / "search_config/search.json"


def search_queries(config):
    queries = list(config["queries"])
    for group in config["profile"]["term_groups"]:
        for term in group.get("keywords", []):
            if {"keyword": term} not in queries:
                queries.append({"keyword": term})
    return queries


def check_keys(settings, allowed, name):
    if not isinstance(settings, dict):
        raise ValueError(f"{name} must be a JSON object.")
    unknown = set(settings) - set(allowed.split())
    if unknown:
        raise ValueError(f"Unknown setting in {name}: " + ", ".join(sorted(unknown)))


def check_words(words, name):
    if not isinstance(words, list) or not all(isinstance(word, str) and word.strip() for word in words):
        raise ValueError(f"{name} must be a list of nonempty strings.")


def check_count(value, name, minimum=1):
    if type(value) is not int or value < minimum:
        raise ValueError(f"{name} must be an integer of at least {minimum}.")


def read_settings(path):
    config = json.loads(path.read_text(encoding="utf-8"))
    check_keys(config, "profile queries grants report watch_sources sources", "search file")
    profile = config["profile"]
    check_keys(profile, "name term_groups scoring penalties agency_prefixes", "profile")
    if "name" in profile:
        check_words([profile["name"]], "Profile name")
    rules = profile.get("scoring", {})
    check_keys(rules, "title_multiplier min_body_hits focus_groups score_until ignore_phrases note", "scoring")
    for key, value in (("term_groups", profile["term_groups"]), ("penalties", profile.get("penalties", [])),
                       ("queries", config["queries"]), ("sources", config["sources"])):
        if not isinstance(value, list):
            raise ValueError(f"{key} must be a list.")
    names = set()
    for group in profile["term_groups"]:
        check_keys(group, "name weight terms title_terms keywords", "term_groups")
        name = group["name"]
        if not isinstance(name, str) or not name.strip() or name in names:
            raise ValueError("Give each field a different name.")
        names.add(name)
        check_count(group["weight"], name + ".weight")
        for key in ("terms", "title_terms", "keywords"):
            check_words(group.get(key, []), name + "." + key)
        if not any(group.get(key) for key in ("terms", "title_terms", "keywords")):
            raise ValueError(f"Add at least one term or keyword to {name}.")
    if not names:
        raise ValueError("Add a field to profile.term_groups.")
    check_words(profile["agency_prefixes"], "agency_prefixes")
    for key in ("min_body_hits", "title_multiplier"):
        check_count(rules.get(key, 1), key)
    for key in ("ignore_phrases", "score_until", "focus_groups"):
        check_words(rules.get(key, []), key)
    referenced = set(rules.get("focus_groups", []))
    for penalty in profile.get("penalties", []):
        check_keys(penalty, "name weight note title_terms title_exempt_groups body_terms min_body_hits", "penalties")
        name = penalty["name"]
        if not isinstance(name, str) or not name.strip() or type(penalty["weight"]) is not int or penalty["weight"] >= 0:
            raise ValueError("Each penalty needs a name and a negative integer weight.")
        for key in ("title_terms", "body_terms", "title_exempt_groups"):
            check_words(penalty.get(key, []), name + "." + key)
        referenced.update(penalty.get("title_exempt_groups", []))
        check_count(penalty.get("min_body_hits", 1), name + ".min_body_hits")
    if referenced - names:
        raise ValueError("Unknown group in focus_groups or title_exempt_groups: " + ", ".join(sorted(referenced - names)))

    for query in config["queries"]:
        check_keys(query, "agencies keyword", "queries")
        if not query:
            raise ValueError("Use agencies, keyword or both in each query.")
        check_words(list(query.values()), "Query values")
    if not search_queries(config):
        raise ValueError("Add an agency query or a search keyword.")
    grants = config["grants"]
    check_keys(grants, "statuses rows max_pages max_details", "grants")
    if not isinstance(grants["statuses"], str) or not grants["statuses"].strip():
        raise ValueError("Set grants.statuses to a status string such as posted|forecasted.")
    for key in ("rows", "max_pages", "max_details"):
        check_count(grants[key], "grants." + key, 0 if key == "max_details" else 1)
    report = config["report"]
    check_keys(report, "visible_leads deadline_days review_days lead_score min_score", "report")
    for key in ("visible_leads", "deadline_days", "review_days"):
        check_count(report[key], "report." + key, 1 if key == "visible_leads" else 0)
    for key in ("min_score", "lead_score"):
        if type(report[key]) is not int:
            raise ValueError(f"report.{key} must be an integer.")

    if type(config["watch_sources"]) is not bool:
        raise ValueError("Set watch_sources to true or false.")
    identifiers = set()
    for source in config["sources"]:
        check_keys(source, "id url label highlight expected_text min_chars format windows_fallback", "sources")
        for key in ("label", "highlight"):
            if key in source:
                check_words([source[key]], "Source " + key)
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", source["id"]) or source["id"] in identifiers:
            raise ValueError("Use a unique source ID with letters, digits, underscores or hyphens.")
        identifiers.add(source["id"])
        if not isinstance(source["url"], str) or not source["url"].startswith(("https://", "http://")):
            raise ValueError("Check the URL for " + source["id"])
        if source.get("format") not in (None, "docx") or type(source.get("windows_fallback", False)) is not bool:
            raise ValueError("Check format and windows_fallback for " + source["id"])
        if "expected_text" in source:
            check_words([source["expected_text"]], source["id"] + ".expected_text")
        check_count(source.get("min_chars", 250), source["id"] + ".min_chars")
    return config
