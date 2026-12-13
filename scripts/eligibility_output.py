"""Show applicant categories separately from company and PI conditions."""
from html import escape

STATUSES = {"allowed", "restricted", "program_dependent", "not_allowed", "unreviewed"}


def link(url, label):
    new_tab = ' target="_blank" rel="noopener"' if str(url).startswith(("http://", "https://")) else ""
    return '<a href="' + escape(str(url), quote=True) + '"' + new_tab + ">" + escape(label) + "</a>"


def assessment(row):
    value = row.get("review", {}).get("eligibility", {})
    if not value.get("checked") or not value.get("rules"):
        return {}
    return value


def category_label(row, applicant):
    value = assessment(row).get(applicant, {})
    if value.get("status") not in STATUSES or not value.get("label"):
        return "Applicant category not reviewed"
    prefix = "Prior finding; needs review: " if row.get("needs_new_review") else ""
    return prefix + value["label"]


def eligibility_badge(row):
    value = assessment(row)
    statuses = {value.get(key, {}).get("status") for key in ("organization", "llc")}
    if row.get("needs_new_review"):
        return "Prior eligibility findings need a new review"
    if statuses == {"allowed"}:
        return "Company applicants allowed — see PI and entry conditions"
    if statuses <= {"allowed", "restricted"}:
        return "Company applicants allowed — specific company rules apply"
    if "not_allowed" in statuses:
        return "An applicant route is excluded — read the separate findings"
    if "program_dependent" in statuses:
        return "Applicant eligibility depends on the receiving program"
    return "Applicant category not reviewed"


def eligibility_brief(row):
    body = "<p><strong>Organization:</strong> " + escape(category_label(row, "organization")) + "</p>"
    body += "<p><strong>U.S. LLC:</strong> " + escape(category_label(row, "llc")) + "</p>"
    return body


def eligibility_detail(row, table, include_rules=True):
    review = row.get("review", {})
    value = assessment(row)
    rows = []
    for key, name in (("organization", "Organization"), ("llc", "U.S. LLC")):
        route = value.get(key, {})
        remaining = route.get("remaining") or review.get(key) or "No category finding is saved. Read the notice's applicant and PI rules."
        detail = "<strong>" + escape(category_label(row, key)) + "</strong><p>" + escape(remaining) + "</p>"
        rows.append([escape(name), detail])
    body = table(["Applicant", "Permission and specific company conditions"], rows).replace("<table>", '<table class="eligibility-table">', 1)
    if not value:
        return body
    body += "<p><strong>PI and personnel conditions:</strong> " + escape(value.get("pi_conditions", "Read the notice.")) + "</p>"
    if include_rules:
        body += "<p><strong>Applicant rules checked:</strong> " + escape(value["checked"]) + ".</p><ul>"
        for rule in value["rules"]:
            body += "<li>" + escape(rule["finding"]) + " " + link(rule["url"], rule["section"]) + "</li>"
        body += "</ul>"
    return body


def applicant_context(profile, table):
    body = '<section class="card" id="applicant-checks"><h2>What the eligibility findings mean</h2>'
    body += "<p><strong>Yes means the announcement allows this applicant type.</strong> "
    body += "Company facts, PI employment, project fit, and entry stages are separate checks. "
    body += "An unfinished registration does not change which organization types the notice allows.</p>"
    if profile:
        body += "<p>Company facts reviewed: " + escape(profile.get("checked", "Not recorded")) + ".</p>"
        rows = []
        for key in ("organization", "llc"):
            item = profile.get(key, {})
            sources = " ".join(link(url, "Company source " + str(i)) for i, url in enumerate(item.get("sources", []), 1))
            known = escape(item.get("known", "")) + "<p class='muted'>" + escape(item.get("basis", "")) + " " + sources + "</p>"
            rows.append([escape(item.get("name", key)), known, escape(item.get("remaining", ""))])
        body += table(["Applicant", "Known facts and evidence", "Remaining company facts"], rows)
        body += "<p><strong>People:</strong> " + escape(profile.get("pi", "")) + "</p>"
    else:
        body += "<p>Use the findings saved on each card. Current company facts are not added to archived reports.</p>"
    body += "<p><strong>Data access:</strong> Check that the applicant has permission to use the data and resources for this project.</p></section>"
    return body
