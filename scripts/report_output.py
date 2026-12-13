"""Write local HTML reports with no external assets or services."""
from datetime import date, datetime
from html import escape
import json
import os
from pathlib import Path
import re
from zoneinfo import ZoneInfo
from review_state import curated_state, parse_date, merge_manual_source_checks, stage_dates, days_text, source_text
from eligibility_output import eligibility_brief, eligibility_detail
from nsf_catalog import catalog_with_facts, describe_due, next_listed_date, program_key
from text_tools import changed_fields, shorten, text_changes

HST = ZoneInfo("Pacific/Honolulu")
LEAD_SCORE = 10
VISIBLE_LIST = 12


def read(path, default=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def local_time(metadata):
    stamp = metadata.get("created_utc")
    return datetime.fromisoformat(stamp).astimezone(HST).strftime("%d %b %Y · %H:%M HST") if stamp else "Time unavailable"


def new_run_directory(root, now, replay=False):
    name = now.astimezone(HST).strftime("%y%m%d_%H%M%S_HST") + ("_replay" if replay else "")
    parent = root / "data/runs"
    parent.mkdir(parents=True, exist_ok=True)
    suffix = 0
    while True:
        folder = parent / (name if not suffix else f"{name}_{suffix + 1:02d}")
        try:
            folder.mkdir()
            return folder
        except FileExistsError:
            suffix += 1


LOCAL_MARKER = "reports/report_files.js"


def link(url, label):
    """A web link opens in a new tab, so a report that was opened from an email stays open."""
    url = str(url)
    new_tab = ' target="_blank" rel="noopener"' if url.startswith(("http://", "https://")) else ""
    return '<a href="' + escape(url, quote=True) + '"' + new_tab + ">" + escape(str(label)) + "</a>"


def file_link(target, destination, label):
    """Link to a file in the project folder. A copy outside the folder shows the label as plain text."""
    href = Path(os.path.relpath(target, destination.parent)).as_posix()
    return '<a class="local-file" href="' + escape(href, quote=True) + '">' + escape(str(label)) + "</a>"


def write_local_marker(root):
    """Write the small script that tells a report it is inside the project folder. An emailed copy cannot load it."""
    path = root / LOCAL_MARKER
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("// Present only in the project folder. Reports load it to keep links to project files active.\n"
                    "window.fundingReportProjectFiles = true;\n", encoding="utf-8")


def local_marker_script(root, destination):
    return '<script src="' + escape(Path(os.path.relpath(root / LOCAL_MARKER, destination.parent)).as_posix(), quote=True) + '"></script>'


def table(headers, rows, searchable=False):
    attribute = ' id="catalog"' if searchable else ""
    columns = [' class="score"' if h in ("Score", "Topic score") else "" for h in headers]
    head = "".join(f'<th scope="col"{style}>' + escape(h) + "</th>" for h, style in zip(headers, columns))
    body = "".join("<tr>" + "".join(f"<td{columns[i]}>{cell}</td>" for i, cell in enumerate(row)) + "</tr>" for row in rows)
    return '<div class="scroll"><table' + attribute + "><thead><tr>" + head + "</tr></thead><tbody>" + body + "</tbody></table></div>"


def readable_html(document):
    """Indent the generated HTML. Keep inline text, scripts and styles intact."""
    blocks = "html|head|body|main|header|nav|section|article|div|details|ul|ol|dl|table|thead|tbody|tr"
    tags = re.compile(r"<(?P<unit>script|style|pre|textarea|title|h[1-6]|p|li|dt|dd|th|td|summary)\b[^>]*>.*?</(?P=unit)>"
                      rf"|<meta\b[^>]*>|<(?P<close>/?)(?P<block>{blocks})\b[^>]*>", re.S)
    lines = []
    depth = start = 0
    for tag in tags.finditer(document):
        text = document[start:tag.start()].strip()
        if text:
            lines.append("  " * depth + text)
        if tag["close"]:
            depth -= 1
        lines.append("  " * depth + tag[0])
        if tag["block"] and not tag["close"]:
            depth += 1
        start = tag.end()
    return "\n".join(lines) + "\n"


def page(title, body):
    document = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>""" + escape(title) + """</title><style>
body{font:16px/1.6 system-ui,-apple-system,Segoe UI,sans-serif;color:#20262d;background:#fff;margin:0}
main{max-width:1180px;margin:0 auto;padding:36px 32px 64px}h1{font-size:30px;margin:0 0 4px;font-weight:650}
h2{font-size:24px;margin:48px 0 16px;font-weight:650;letter-spacing:-.02em}
h3{font-size:20px;font-weight:650}h4{font-size:15px;font-weight:650}p{margin:0 0 12px}
a{color:#23577c;text-underline-offset:3px}a:hover{color:#123c5a}.muted,small{color:#5b6470}
.lead{color:#505a65}.run-line{font-size:14px;color:#505a65}.eyebrow{font-size:12px;letter-spacing:.06em;color:#65717c}
nav{display:flex;gap:10px 22px;flex-wrap:wrap;border-bottom:1px solid #d7dce1;padding:16px 0;margin:10px 0 28px;font-size:14px}
.card{margin:28px 0}.overview h2{margin-top:20px}.overview h3{font-size:17px;margin:26px 0 10px}
.scroll{overflow:auto}table{width:100%;border-collapse:collapse;font-size:14px;line-height:1.55}
th,td{text-align:left;vertical-align:top;padding:14px 12px;border-bottom:1px solid #dce1e5}
th{background:#f4f5f6;font-size:12px;font-weight:650;color:#4c5660}td p{margin:8px 0 0}
.ranked th:first-child,.ranked td:first-child{width:30px;padding-left:6px}
.ranked td:nth-child(2){width:40%}.ranked td:nth-child(3){width:25%}.ranked td:nth-child(4){width:29%}
.review-due td:first-child{width:28%}.review-due td:nth-child(2){width:44%}
.to-top{position:fixed;right:16px;bottom:16px;font-size:13px;background:#fff;border:1px solid #a9b3bd;border-radius:3px;
padding:6px 10px;text-decoration:none}.to-top[hidden]{display:none}.local-missing{color:#5b6470}
.overview .scope-title{font-size:16px;font-weight:650}.overview .why{color:#5b6470;font-size:13px}
.rank{white-space:nowrap;font-variant-numeric:tabular-nums;font-weight:650;color:#3d4852}
.opportunity{margin:36px 0 56px;padding:0;border-top:2px solid #6c7780;background:#fff}
.opportunity h3{margin:18px 0 4px;font-size:22px;line-height:1.4}.opportunity h3 a{color:#20262d;text-decoration:none}
.opportunity h3 a:hover{text-decoration:underline}.opportunity h3 .rank{font-size:18px;margin-right:10px}
.opportunity .fit{color:#59636d;font-size:14px;max-width:95ch;margin:0 0 22px}
.rank-label{font-size:12px;color:#67727c;margin:12px 0 0}.reading-row{display:grid;grid-template-columns:160px minmax(0,1fr);
gap:28px;border-top:1px solid #e2e6e9;padding:19px 0}.reading-row>h4{margin:1px 0;color:#43505c}
.reading-row p:last-child{margin-bottom:0}.reading-content{min-width:0}.research-text{max-width:90ch}
.research-text p{margin-bottom:12px}.field-label{font-weight:650}.key-values{margin:0}
.key-values>div{display:grid;grid-template-columns:140px minmax(0,1fr);gap:20px;margin-bottom:10px}
.key-values dt{font-size:14px;color:#5a6570}.key-values dd{margin:0}.eligibility-table th{background:none}
.eligibility-table th,.eligibility-table td{padding:8px 12px 12px 0}.eligibility-table td:first-child{width:130px;font-weight:650}
.eligibility-table td:nth-child(2){width:auto}.eligibility-table+ p{margin-top:14px}
.conditions{margin:12px 0;padding-left:20px}.conditions li{margin:6px 0}.source-list{padding-left:20px;margin:0 0 10px}
.source-list li{margin:8px 0}.sources-content{font-size:13px;color:#56616b}.sources-content p{margin-bottom:9px}
.review-dates{font-size:12px;color:#6b7480}.status,.warning{border-left:3px solid #a36626;background:#fff9f1;padding:10px 14px}
.status{font-size:14px;margin:12px 0}.warning h2{font-size:18px;margin:0 0 6px}.warning ul{margin:0}
.back{font-size:13px;text-align:right;margin-top:10px}.section-intro{color:#5b6470;font-size:14px}
summary{cursor:pointer;padding:12px 0;border-bottom:1px solid #d7dce1;font-weight:600;font-size:14px}
details{margin:12px 0}input{font:inherit;padding:9px;width:min(620px,90%);border:1px solid #aeb7bf;margin:8px 0}
.records-controls{display:flex;gap:10px;flex-wrap:wrap;margin:16px 0}.records-controls[hidden]{display:none}
button{font:inherit;font-size:14px;cursor:pointer;background:#fff;border:1px solid #a9b3bd;border-radius:3px;padding:7px 12px}
button:hover{background:#f4f5f6}a:focus-visible,button:focus-visible,summary:focus-visible{outline:2px solid #23577c;outline-offset:3px}
section,article,details{scroll-margin-top:20px}code{overflow-wrap:anywhere}.new-results{font-size:14px}
.days{color:#5b6470;font-size:13px;white-space:nowrap}.note{color:#5b6470;font-size:13px}.date{white-space:nowrap}
.diff{margin:8px 0 4px;padding-left:20px;font-size:14px}.diff li{margin:8px 0}.diff .before{color:#7d3a12}
.diff .after{color:#1f5e2e}.counts{max-width:560px}.counts td:last-child{text-align:right;width:90px;font-variant-numeric:tabular-nums}
.change-list{padding-left:20px}.change-list li{margin:6px 0}
@media(max-width:760px){main{padding:22px 16px 44px}h1{font-size:26px}.reading-row{grid-template-columns:1fr;gap:10px}
.reading-row>h4{font-size:13px;text-transform:uppercase;letter-spacing:.04em}.opportunity h3{font-size:20px}
.key-values>div{grid-template-columns:115px minmax(0,1fr);gap:14px}
.overview .scroll{overflow:visible}.overview table,.overview tbody,.overview tr,.overview td{display:block;width:auto}
.overview thead{display:none}.overview tr{padding:18px 0;border-bottom:1px solid #bdc5cc}
.overview td{border:0;padding:5px 0;width:auto!important}.ranked td:nth-child(3)::before{content:"Submission";display:block;font-weight:650}
.ranked td:nth-child(4)::before{content:"Applicant and first check";display:block;font-weight:650}
.review-due td:nth-child(2)::before{content:"Why";display:block;font-weight:650}
.review-due td:nth-child(3)::before{content:"Next reviewed date";display:block;font-weight:650}
.review-due td:nth-child(4)::before{content:"Last review";display:block;font-weight:650}
.eligibility-table,.eligibility-table tbody,.eligibility-table tr,.eligibility-table td{display:block;width:auto!important}
.eligibility-table thead{display:none}.eligibility-table tr{padding:8px 0;border-bottom:1px solid #dce1e5}
.eligibility-table td{border:0;padding:3px 0}
.stack .scroll{overflow:visible}.stack table,.stack tbody,.stack tr,.stack td{display:block;width:auto}.stack thead{display:none}
.stack tr{padding:12px 0;border-bottom:1px solid #dce1e5}.stack td{border:0;padding:2px 0}}
:root{--ink:#162f3b;--accent:#00675f;--muted:#53646c;--line:#d7dfde;--serif:Georgia,"Times New Roman","Liberation Serif",serif}
body{background:#f5f5f1;color:var(--ink);font:16px/1.55 "Segoe UI",system-ui,sans-serif}
main{max-width:1112px;padding:40px 52px 64px;background:#fff;border-top:5px solid var(--ink)}
h1,h2,.results h3{font-family:var(--serif);font-weight:normal;letter-spacing:-.025em;line-height:1.12}
h1{font-size:42px}h2,.results h3{font-size:29px;margin:36px 0 12px}
a{color:var(--accent);text-decoration-thickness:1px;text-underline-offset:3px}
a:hover{color:#0e3e4c;text-decoration:underline}a:focus-visible,summary:focus-visible,button:focus-visible{outline-color:#b87a21}
.mast{margin:-40px -52px 0;padding:28px 52px 32px;background:var(--ink);color:white;border-bottom:3px solid #c59c5b}
.mast .line{display:flex;align-items:center;justify-content:space-between;gap:12px;font-size:13px;color:#d0dde0}
.mast .label{font-weight:650;color:#ecd09b;font-size:12px;letter-spacing:.15em;text-transform:uppercase}
.mast h1{font-size:clamp(34px,4vw,51px);margin:21px 0 0;overflow-wrap:anywhere}
.mast .scope{display:flex;flex-wrap:wrap;gap:6px 24px;font-size:15px;color:#d6e1e4;margin:17px 0 0}
.scope strong{color:white;font-weight:650;margin-right:2px}
nav{gap:9px 26px;margin:0 0 30px;padding:17px 0;font-size:14px;border-bottom:1px solid var(--line)}
nav a{font-weight:600;color:#304d56;text-decoration:none}nav a:first-child{color:var(--accent)}
.results{margin:0}.results>h2:first-child{margin-top:0}
.results .note,.section-intro,.note{color:var(--muted);font-size:14px}
.results p.note{margin:8px 0 16px}
.totals{display:flex;flex-wrap:wrap;gap:8px 20px;margin:8px 0 18px}
.totals a{font-size:14px}.totals strong{margin-right:4px}
.highlights{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(275px,100%),1fr));gap:0;margin:18px 0 32px;
background:#f3f7f6;border-top:2px solid #227469}
.highlights article{padding:19px 22px;overflow-wrap:anywhere}
.highlights article+article{border-left:1px solid #d4e0dd}
.highlights a{display:inline-block;font-weight:650;font-size:16px;line-height:1.35}
.highlights p{line-height:1.55;margin:7px 0 0;font-size:15px;color:#314953}
.scroll{margin:16px 0 18px}
table{font-size:14px;line-height:1.5}
th{padding:11px 14px;background:#f1f4f3;border-top:1px solid #adbfbe;letter-spacing:.045em;text-transform:uppercase;font-size:11px;color:#40555a}
td{padding:16px 14px}tbody tr:hover{background:#f7faf9}
.results td{vertical-align:top;font-size:14px}.results td:first-child{width:55%}
.results td:first-child>a,#dates td:nth-child(2)>a{font-weight:600;font-size:16px;text-decoration:none;color:#124f5b;line-height:1.4}
.results td:first-child>a:hover,#dates td:nth-child(2)>a:hover{text-decoration:underline}
.results td .note{display:inline-block;line-height:1.45;margin-top:4px;font-size:13px}
.results td:last-child{min-width:115px}
th.score,td.score{min-width:6rem;white-space:nowrap;overflow-wrap:normal;text-align:center;font-variant-numeric:tabular-nums}
.results td.score{color:#075d56;font-weight:650}
.results th:nth-child(2){min-width:6rem}
.results th:last-child{min-width:7.5rem;white-space:nowrap}
.results td:last-child,#dates .date{font-variant-numeric:tabular-nums}
#dates .date{font-weight:600}#dates .days{display:block;font-size:13px}
section+.card:not(.warning),#search-records{border-top:1px solid var(--line);padding-top:4px}
section,summary,td{overflow-wrap:anywhere}th{overflow-wrap:normal}
#catalog{min-width:1000px}#catalog th:nth-child(2){min-width:165px}
#catalog th:nth-child(3){min-width:175px}#catalog th:last-child{min-width:115px}
#search-records .scroll table:not(#catalog),#nsf-list table{min-width:750px}
@media(min-width:761px) and (max-width:950px){
.highlights{display:block}.highlights article{display:grid;grid-template-columns:1fr 1.8fr;gap:24px}
.highlights article+article{border-left:0;border-top:1px solid var(--line)}.highlights p{margin:0}
}
summary{color:#214e57}.back{margin:0 0 10px}.card .back{font-size:12px}
#coverage p{font-size:14px;max-width:88ch}#coverage .back{max-width:none}
@media(max-width:760px){
main{padding:24px 19px 40px}.mast{margin:-24px -19px 0;padding:18px 19px 24px}
.mast .line{font-size:12px;flex-wrap:wrap;gap:4px 10px}.mast .label{font-size:11px}.mast h1{margin-top:17px}
.mast .scope{font-size:13px;gap:5px 12px;margin-top:14px}
nav{gap:8px 18px;font-size:13px;margin-bottom:23px}
h2,.results h3{font-size:25px}
.highlights{display:block;margin:13px 0 25px}.highlights article{padding:15px 17px}
.highlights article+article{border-left:none;border-top:1px solid var(--line)}
.results table,.results tbody,.results tr,.results td{display:block;width:auto!important}
.results thead{display:none}.results tr{padding:14px 0;border-top:1px solid var(--line)}
.results td{padding:2px 0;border:none}.results td:nth-child(2)::before{content:"Source · "}
.results td.score{text-align:left}.results td.score::before{content:"Score · "}.results td:nth-child(4)::before{content:"Listed date · "}
.results td:first-child{margin-bottom:5px}#dates .days{display:inline}
}
@media print{#catalog,#search-records .scroll table:not(#catalog),#nsf-list table{min-width:0}
.mast{color:var(--ink);background:white;margin:0;padding:0 0 14px}
.mast .line,.mast .label,.mast .scope,.scope strong{color:var(--ink)}tr,.highlights article{break-inside:avoid}}
@media print{main{max-width:none;padding:0}nav,.records-controls,.back,.to-top{display:none}
.opportunity h3,.reading-row>h4{break-after:avoid}.scroll{overflow:visible}.reading-row{grid-template-columns:130px minmax(0,1fr);gap:20px}}
</style></head><body><main id="top">""" + body + """</main><a class="to-top" href="#top" aria-label="Back to top">&uarr; Top</a>
<script>
(function() {
    const link = document.querySelector(".to-top");
    function update() { link.hidden = window.scrollY < 400; }
    window.addEventListener("scroll", update, {passive: true});
    update();
})();
</script></body></html>"""
    return readable_html(document)


def with_days(value, as_of):
    """Show a date with the number of days that remain."""
    if not value or as_of is None:
        return value or ""
    extra = days_text(value, as_of)
    return value + (" (" + extra + ")" if extra else "")


def date_html(value, as_of):
    """Show a date that does not wrap, with the days that remain."""
    if not value:
        return ""
    extra = days_text(value, as_of) if as_of else ""
    return '<span class="date">' + escape(value) + "</span>" + (' <span class="days">(' + escape(extra) + ")</span>" if extra else "")


def listed_date_cell(row, as_of):
    """Show the next date that the NSF program page lists, labeled by its stage."""
    dates = row.get("due_dates")
    if dates is None:
        return "Not read in this run"
    found = next_listed_date(dates, as_of)
    if found:
        when, item = found
        return escape(describe_due(item)) + ' <span class="days">(' + escape(days_text(when.isoformat(), as_of)) + ")</span>"
    anytime = [item for item in dates if item.get("anytime")]
    if anytime:
        return escape(anytime[0]["stage"])
    if dates:
        return "Listed dates have passed. Check for a new solicitation."
    if row.get("kind") == "Dear Colleague Letter":
        return "No date block on this page. Read the letter."
    solicitations = row.get("solicitation_links") or []
    if solicitations:
        number = re.search(r"nsf(\d{2})-?(\d{3})", solicitations[0], re.I)
        label = f"NSF {number.group(1)}-{number.group(2)}" if number else "the solicitation"
        return "See " + link(solicitations[0], label) + " for dates."
    return "No date on the program page"


def matched_terms_html(row):
    terms = row.get("matched_terms", [])
    return '<br><span class="note">Terms: ' + escape(", ".join(dict.fromkeys(terms))) + "</span>" if terms else ""


def render_nsf(run_dir, destination, root):
    records = catalog_with_facts(run_dir)
    coverage = read(run_dir / "nsf/coverage.json", {})
    meta = read(run_dir / "metadata.json", {})
    as_of = parse_date(meta.get("as_of")) or datetime.now(HST).date()
    body = "<h1>NSF catalog</h1><p>" + escape(local_time(meta)) + "</p>"
    body += "<p>All collected pages are shown. Scores measure topic overlap, not eligibility. Read the current notice before applying.</p>"
    body += "<p>" + file_link(run_dir / "report.html", destination, "Search report") + " | "
    body += file_link(run_dir / "nsf/catalog.json", destination, "Complete catalog data") + " | "
    body += file_link(run_dir / "nsf/changed_urls.json", destination, "New or changed NSF document URLs") + "</p>"
    body += '<label for="filter">Find a word in the catalog:</label><br><input id="filter" placeholder="Enter a term">'
    rows = []
    for row in sorted(records, key=lambda r: (-r.get("score", 0), r.get("title", ""))):
        check = row.get("error") or row.get("transport", "") + "; checked " + row.get("checked_utc", "")
        rows.append([escape(str(row.get("score", 0))), link(row["url"], row["title"]), escape(row.get("kind", "")),
                     escape(row.get("description", "")) + matched_terms_html(row), listed_date_cell(row, as_of), escape(row.get("page_status", "")),
                     escape(check)])
    headers = ["Score", "Opportunity", "Type", "Description", "Next date on NSF page", "Page status", "Source check"]
    body += table(headers, rows, searchable=True)
    body += "<h2>Coverage limits</h2><ul>" + "".join("<li>" + escape(x) + "</li>" for x in coverage.get("limits", [])) + "</ul>"
    body += """<script>
document.getElementById("filter").addEventListener("input", function() {
const query = this.value.toLowerCase();
document.querySelectorAll("#catalog tbody tr").forEach(function(row) {
row.hidden = !row.textContent.toLowerCase().includes(query);
});
});
</script>"""
    destination.write_text(page("NSF catalog", body), encoding="utf-8")



def brief(text, limit=75):
    words = str(text or "").split()
    return " ".join(words[:limit]) + (" ..." if len(words) > limit else "")



FIT_ORDER = {"strong": 3, "good": 2, "partial": 1, "weak": 0, "not_applicable": 0}
FIT_LABELS = {"strong": "Strong", "good": "Good", "partial": "Partial", "weak": "Weak", "not_applicable": "Not a research-skill call"}


def team_fit_rank(row):
    """Order calls by team fit. A record without a team-fit review keeps its saved priority order."""
    return FIT_ORDER.get(row.get("team_fit", {}).get("rating"), 0)


def is_general_proposal_type(row):
    return row.get("ranking_note", {}).get("group") == "mechanisms" or "/policies/pappg/" in row.get("url", "")


def recommendation_groups(rows):
    """Keep research recommendations separate from support, watch, and uncertain entries."""
    groups = {"ranked": [], "mechanisms": [], "hardware": [], "support": [], "watch": [], "recheck": []}
    reviewed_research_statuses = {
        "open_conditional", "program_officer_concurrence_required", "pitch_route_open_conditional",
        "announced_phase1", "open_topic_dates_apply", "open_abstract_required", "open_until_replaced",
        "open_short_stage_required", "open_program_specific", "open_short_loi_optional",
    }
    for row in rows:
        status = row.get("status", "")
        date_state = row.get("date_state", "")
        if is_general_proposal_type(row):
            group = "mechanisms"
        elif row.get("ranking_note", {}).get("group") == "hardware":
            # The user's focus excludes calls that need the team to build hardware. This does not change notice facts.
            group = "hardware"
        elif row.get("needs_new_review") or date_state in {"past_date_check_amendment", "possible_placeholder_date"}:
            group = "recheck"
        elif status in {"closed", "archived"} or date_state in {"closed", "archived"}:
            group = "watch"
        elif row.get("ranking_note", {}).get("group") == "support":
            group = "support"
        elif row.get("team_fit", {}).get("rating") == "weak":
            # The core expertise is outside the team's stated skills. The notice facts do not change.
            group = "watch"
        elif status.startswith("watch_") or status == "conditional_low_fit" or row.get("excluded_partner_required") is True:
            group = "watch"
        elif status in reviewed_research_statuses:
            group = "ranked"
        else:
            group = "recheck"
        groups[group].append(row)
    for rows_in_group in groups.values():
        rows_in_group.sort(key=lambda row: (not row.get("title", "").startswith("NSF"), -team_fit_rank(row),
                                            row.get("priority", 99), row.get("id", "")))
    return groups


def ranking_reason(row):
    return row.get("ranking_note", {}).get("why") or row.get("review", {}).get("summary") or row.get("idea") or "Read the research scope below."


def first_check(row):
    if row.get("review_reasons"):
        return "; ".join(row["review_reasons"]) + ". Check the current notice before you plan an application."
    if row.get("review_alerts"):
        return "; ".join(row["review_alerts"])
    if row.get("needs_new_review"):
        return "The saved manual review needs an update. Check the current notice before you plan an application."
    if row.get("date_state") == "past_date_check_amendment":
        return "The listed date has passed. Check amendments and any earlier entry stage before you plan an application."
    if row.get("date_state") == "possible_placeholder_date":
        return "The listed date may be a placeholder. Confirm the application window."
    if row.get("status") in {"closed", "archived"} or row.get("date_state") in {"closed", "archived"}:
        return "The saved record is closed or archived. Check for a new notice."
    if row.get("excluded_partner_required") is True:
        return "The call requires a partner that the project excludes."
    return row.get("ranking_note", {}).get("check_first") or "; ".join(row.get("gates", [])) or "Check the current notice and applicant rules."


def science_summary(row):
    return row.get("review", {}).get("summary") or row.get("idea") or "Read the notice for the scientific objective."


def stage_date_lines(row, as_of):
    """Show each reviewed date with its submission stage and the days that remain."""
    text = "<p><strong>" + escape(row.get("deadline_label", "Listed date")) + ":</strong> "
    text += (date_html(row.get("deadline"), as_of) or "Discuss with the program") + "</p>"
    if row.get("full_deadline") and row["full_deadline"] != row.get("deadline"):
        text += "<p><strong>Full proposal:</strong> " + date_html(row["full_deadline"], as_of) + "</p>"
    if row.get("stage_note"):
        text += '<p class="note">' + escape(row["stage_note"]) + "</p>"
    return text


def team_fit_line(row):
    fit = row.get("team_fit")
    if not fit:
        return ""
    text = '<p class="why"><strong>Team fit: ' + escape(FIT_LABELS.get(fit.get("rating"), "Not assessed")) + ".</strong> "
    text += escape(fit.get("summary", ""))
    if fit.get("gaps"):
        text += " <strong>Main gap:</strong> " + escape(fit["gaps"][0])
    return text + "</p>"


def team_fit_detail(row, team):
    """Show which member covers each needed skill, the gaps, and the team facts that the call depends on."""
    fit = row.get("team_fit")
    if not fit:
        return ""
    members = {member["id"]: member for member in team.get("members", [])}
    content = "<p><strong>" + escape(FIT_LABELS.get(fit.get("rating"), "Not assessed")) + ".</strong> " + escape(fit.get("summary", "")) + "</p>"
    # A member who cannot be counted in the funded team is not shown. search_config/team.json keeps the reason.
    counted = [(members.get(key, {}).get("name", key), value) for key, value in fit.get("covered", {}).items()
               if members.get(key, {}).get("plan_status") != "not_counted"]
    if counted:
        content += fact_list(counted)
    if fit.get("gaps"):
        content += "<p><strong>Gaps:</strong></p><ul class='conditions'>" + "".join("<li>" + escape(g) + "</li>" for g in fit["gaps"]) + "</ul>"
    if fit.get("team_conditions"):
        content += "<p><strong>Team facts to confirm for this call:</strong></p><ul class='conditions'>"
        content += "".join("<li>" + escape(c) + "</li>" for c in fit["team_conditions"]) + "</ul>"
    content += '<p class="review-dates">Team-fit review: ' + escape(fit.get("checked", "Not recorded"))
    content += ". Team skills are user statements. Public-source checks are in search_config/team.json.</p>"
    return reading_row("Team fit", content)


def ranked_table(rows, ranks, as_of=None):
    result = []
    for row in rows:
        title = '<span class="scope-title">' + link("#" + row["id"], row["title"]) + "</span>"
        scope = title + '<p class="science-summary">' + escape(science_summary(row)) + "</p>"
        scope += '<p class="why"><strong>Why this rank:</strong> ' + escape(ranking_reason(row)) + "</p>"
        scope += team_fit_line(row)
        submission = "<strong>First:</strong> " + escape(row.get("short_stage", "Check the notice"))
        submission += "<p><strong>Later:</strong> " + escape(row.get("full_stage", "Check the notice")) + "</p>"
        submission += stage_date_lines(row, as_of)
        result.append(['<span class="rank">#' + str(ranks[row["id"]]) + "</span>", scope, submission,
                       eligibility_brief(row) + "<p><strong>Check first:</strong> " + escape(first_check(row)) + "</p>"])
    headers = ["Rank", "Scientific goal, expected work, and expertise", "Submission stages and deadlines", "Applicant and first check"]
    return table(headers, result).replace("<table>", '<table class="ranked">', 1)


def review_due_table(rows, as_of):
    """List reviewed calls that cannot be ranked until a new review. They keep no rank number."""
    if not rows:
        return ""
    body = '<h3 id="review-due">Reviewed calls that need a new review or confirmation</h3>'
    body += "<p class='section-intro'>These calls have no rank. A new manual review of the current notice can return a call to the ranked list.</p>"
    result = []
    for row in rows:
        reasons = list(row.get("review_reasons") or [])
        if row.get("date_state") == "past_date_check_amendment":
            reasons.append("The listed date has passed. Check amendments and any later cycle")
        elif row.get("date_state") == "possible_placeholder_date":
            reasons.append("The listed date may be a placeholder")
        if not reasons:
            reasons.append(first_check(row))
        when = "No future reviewed date"
        if row.get("next_date"):
            when = date_html(row["next_date"], as_of) + "<br>" + escape(row.get("next_date_label", ""))
        result.append([link("#" + row["id"], row["title"]), '<ul class="conditions">' + "".join(
            "<li>" + escape(reason) + "</li>" for reason in reasons) + "</ul>", when,
            date_html(row.get("verified_on"), None) or "Not recorded"])
    headers = ["Call", "Why a new review is necessary", "Next reviewed date", "Last review"]
    return body + table(headers, result).replace("<table>", '<table class="review-due">', 1)


def recommendation_overview(groups, ranks, as_of=None):
    ranked = groups["ranked"]
    nsf = [row for row in ranked if row.get("title", "").startswith("NSF")]
    other = [row for row in ranked if not row.get("title", "").startswith("NSF")]
    body = '<section id="recommendations" class="card overview"><h2>Recommended opportunities</h2>'
    body += "<p class='section-intro'>Numbered in review order, with NSF first. Within each group, calls are ordered by team fit, "
    body += "then by the saved review priority. Each summary states the science and skills needed.</p>"
    if nsf:
        body += "<h3>NSF</h3>" + ranked_table(nsf, ranks, as_of)
    if other:
        body += "<h3>Other agencies</h3>" + ranked_table(other, ranks, as_of)
    if not ranked:
        body += "<p>No reviewed call currently qualifies for a rank.</p>"
    body += review_due_table(groups["recheck"], as_of)
    body += back_to_ranked_list(top_only=True) + "</section>"
    return body


def reading_row(label, content, class_name=""):
    return '<div class="reading-row"><h4>' + escape(label) + '</h4><div class="reading-content ' + class_name + '">' + content + "</div></div>"


def fact_list(items):
    return '<dl class="key-values">' + "".join("<div><dt>" + escape(k) + "</dt><dd>" + escape(v) + "</dd></div>" for k, v in items) + "</dl>"


def back_to_ranked_list(top_only=False):
    top = '<a href="#top">Back to top</a>'
    return '<p class="back">' + (top if top_only else '<a href="#recommendations">Back to overview</a> · ' + top) + "</p>"


def source_change_html(row, root):
    """Show the changed passages of each reviewed source, so the reader can judge the change quickly."""
    parts = []
    for change in row.get("changed_sources", []):
        name = link(change["url"], change["id"]) if change.get("url") else escape(change["id"])
        old = source_text(root, change["id"], change["reviewed"])
        new = source_text(root, change["id"], change["current"])
        if old is None or new is None:
            parts.append("<p><strong>" + name + ":</strong> The text of the reviewed or current version is not saved. "
                         "Read the source to find the change.</p>")
            continue
        passages, total = text_changes(old, new)
        if not passages:
            parts.append("<p><strong>" + name + ":</strong> Only spacing or punctuation changed.</p>")
            continue
        shown = f"{total} changed passages; the first {len(passages)} are shown" if total > len(passages) else f"{total} changed passages"
        items = "".join('<li><span class="before">Reviewed: ' + escape(item["removed"] or "(no text)") + '</span><br><span class="after">Now: '
                        + escape(item["added"] or "(removed)") + "</span></li>" for item in passages)
        parts.append("<p><strong>Changed text in " + name + "</strong> (" + shown + "):</p><ul class=\"diff\">" + items + "</ul>")
    return "".join(parts)


def opportunity_card(row, rank=None, as_of=None, team=None):
    review = row.get("review", {})
    science = review.get("science", {})
    eligibility = review.get("eligibility", {})
    identifier = escape(row.get("id", "opportunity"), quote=True)
    title = link(row["url"], row["title"])
    body = '<article class="opportunity" id="' + identifier + '">'
    if rank is None:
        body += '<p class="rank-label">' + escape(row.get("recommendation_group", "Reviewed record")) + " · not ranked</p>"
    number = '<span class="rank">#' + str(rank) + "</span> " if rank is not None else ""
    body += "<h3>" + number + title + "</h3>"
    body += '<p class="fit"><strong>Why consider this:</strong> ' + escape(ranking_reason(row)) + "</p>"
    if row.get("review_reasons"):
        body += '<div class="status">' + escape("; ".join(row["review_reasons"])) + "." + row.get("source_change_html", "") + "</div>"
    elif row.get("review_alerts"):
        body += '<p class="status">' + escape("; ".join(row["review_alerts"])) + "</p>"
    elif row.get("needs_new_review"):
        body += '<p class="status">Prior eligibility findings need a new review.</p>'
    if row.get("date_state") == "past_date_check_amendment":
        body += '<p class="status">The listed date has passed. Check amendments and the required entry stage.</p>'
    if row.get("stage_note"):
        body += '<p class="status">' + escape(row["stage_note"]) + "</p>"
    content = "<p><strong>Scientific goal:</strong> " + escape(science.get("goal") or science_summary(row)) + "</p>"
    if science.get("expected_work"):
        content += "<p><strong>Expected work:</strong> " + escape(science["expected_work"]) + "</p>"
    if science.get("expertise"):
        content += "<p><strong>Expertise needed:</strong> " + escape(science["expertise"]) + "</p>"
    if row.get("idea"):
        content += "<p><strong>Possible project for this team:</strong> " + escape(row["idea"]) + "</p>"
    body += reading_row("Research", content, "research-text")
    body += team_fit_detail(row, team or {})
    facts = [("First submission", row.get("short_stage", "Check notice")), ("Later stage", row.get("full_stage", "Check notice"))]
    facts.append((row.get("deadline_label", "Listed date; check stage"), with_days(row.get("deadline"), as_of) or "Discuss with the program"))
    for key, label in (("full_deadline", "Full proposal date"), ("deadline_time", "Submission time"),
                       ("submission_format", "Format notes"), ("entry_stage", "Entry status")):
        if row.get(key):
            facts.append((label, with_days(row[key], as_of) if key == "full_deadline" else row[key]))
    facts.append(("Funding", row.get("budget") or "Not fixed in this review"))
    if eligibility.get("entry_condition"):
        facts.append(("Project / entry condition", eligibility["entry_condition"]))
    body += reading_row("Proposal and dates", fact_list(facts))
    content = eligibility_detail(row, table, include_rules=False)
    content += "<p><strong>Citizenship and residency rules:</strong> " + escape(row.get("citizenship", "Check the specific notice.")) + "</p>"
    content += "<p><strong>Data and resources:</strong> " + escape(review.get("resources") or "Independent data access and resources need review.") + "</p>"
    body += reading_row("Applicant conditions", content)
    content = "<p><strong>Next step:</strong> " + escape(row.get("next_action", "Review the current notice.")) + "</p>"
    if row.get("gates"):
        content += '<ul class="conditions">' + "".join("<li>" + escape(g) + "</li>" for g in row["gates"]) + "</ul>"
    body += reading_row("Action and conditions", content)
    science_links = [link(source["url"], source.get("label", "Scientific scope")) for source in science.get("sources", [])]
    content = "<p><strong>Scientific scope:</strong> " + " · ".join(science_links) + "</p>" if science_links else ""
    content += "<p>" + escape(review.get("basis") or row.get("evidence") or "No separate evidence note is saved.") + "</p>"
    rules = eligibility.get("rules", [])
    if rules:
        content += '<ul class="source-list">'
        for rule in rules:
            content += "<li>" + link(rule["url"], rule["section"]) + " — " + escape(rule["finding"]) + "</li>"
        content += "</ul>"
    rule_urls = {rule["url"] for rule in rules}
    links = [(row["url"], "Official guidance" if is_general_proposal_type(row) else "Official notice")]
    for index, url in enumerate(review.get("sources", []), 1):
        if url not in rule_urls and url != row["url"]:
            links.append((url, "Supporting source " + str(index)))
    content += "<p>" + " · ".join(link(url, label) for url, label in links) + "</p>"
    content += '<p class="review-dates">Science review: ' + escape(science.get("checked", row.get("verified_on", "Not recorded")))
    content += " · Applicant rules: " + escape(eligibility.get("checked", review.get("checked", "Not recorded")))
    content += " · Proposal facts: " + escape(row.get("verified_on", "Not recorded")) + ".</p>"
    body += reading_row("Sources and review dates", content, "sources-content")
    return body + back_to_ranked_list() + "</article>"



class ReviewLinks:
    """Connect collected records to the reviewed cards and screened leads in this report."""

    def __init__(self, groups, ranks, screened):
        self.by_key, self.by_grants = {}, {}
        names = {"mechanisms": "general proposal type", "hardware": "hardware build, outside focus", "support": "support grant",
                 "watch": "watch item", "recheck": "needs a new review"}
        for group, rows in groups.items():
            for row in rows:
                label = f"Reviewed: rank #{ranks[row['id']]}" if group == "ranked" else "Reviewed: " + names.get(group, group)
                entry = (label, "#" + row["id"])
                self.by_key.setdefault(program_key(row.get("url", "")), entry)
                if row.get("grants_id"):
                    self.by_grants.setdefault(str(row["grants_id"]), entry)
        for lead in screened:
            entry = ("Screened " + lead.get("checked", "") + ": " + shorten(lead.get("finding", ""), 150), "#screened-leads")
            self.by_key.setdefault(program_key(lead.get("url", "")), entry)
            match = re.search(r"grants\.gov/search-results-detail/(\d+)", lead.get("url", ""))
            if match:
                self.by_grants.setdefault(match.group(1), entry)

    def for_url(self, url):
        return self.by_key.get(program_key(url))

    def for_grants(self, identifier):
        return self.by_grants.get(str(identifier))

    @staticmethod
    def cell(entry):
        return link(entry[1], entry[0]) if entry else "Not individually reviewed"


def catalog_section(run_dir, links=None, as_of=None, records=None):
    records = catalog_with_facts(run_dir) if records is None else records
    as_of = as_of or datetime.now(HST).date()
    body = '<details id="catalog-section"><summary>NSF catalog (' + str(len(records)) + ")</summary>"
    body += "<p>Check the solicitation for earlier stages, deadlines and applicant requirements.</p>"
    body += '<label for="filter">Find a topic:</label><br><input id="filter" placeholder="Enter a term">'
    rows = []
    for row in sorted(records, key=lambda r: (-r.get("score", 0), r.get("title", ""))):
        check = row.get("error") or "Read " + local_time({"created_utc": row.get("checked_utc")})
        summary = escape(brief(row.get("description", ""), 45)) + matched_terms_html(row)
        if row.get("page_flags"):
            summary += '<p class="note">Page flags: ' + escape("; ".join(row["page_flags"])) + "</p>"
        status = ReviewLinks.cell(links.for_url(row["url"])) if links else "Not individually reviewed"
        rows.append([escape(str(row.get("score", 0))), link(row["url"], row["title"]) + '<p class="note">' + escape(row.get("kind", "")) + "</p>",
                     summary, listed_date_cell(row, as_of), status, escape(check)])
    headers = ["Topic score", "Opportunity", "Research summary", "Next date on NSF page", "Review status", "Source check"]
    body += table(headers, rows, searchable=True)
    body += """<script>
document.getElementById("filter").addEventListener("input", function() {
const query = this.value.toLowerCase();
document.querySelectorAll("#catalog tbody tr").forEach(function(row) {
row.hidden = !row.textContent.toLowerCase().includes(query);
});
});
</script></details>"""
    return body



def unreviewed_dates(catalog, candidates, as_of, horizon, report):
    """Show upcoming dates from the sources separately from manually checked stages."""
    items = []
    for row in catalog:
        if row.get("status") != "ok" or row.get("page_status") == "archived_or_not_accepting":
            continue
        for stage in row.get("due_dates", []):
            label = stage.get("stage") or "NSF stage"
            if stage.get("end") and stage["end"] != stage.get("start"):
                events = [(stage.get("start"), label + " window opens"), (stage["end"], label + " window closes")]
            else:
                events = [(stage.get("start"), label)]
            for value, event in events:
                due = parse_date(value)
                if due and 0 <= (due - as_of).days <= horizon:
                    items.append((due, row, event, report.get("lead_score", LEAD_SCORE)))
    for row in candidates:
        due = parse_date(row.get("close_date"))
        if row.get("portal_status") != "posted" or not due or not 0 <= (due - as_of).days <= horizon:
            continue
        minimum = report.get("lead_score", LEAD_SCORE) if row.get("agency", "").startswith("NSF") else report.get("min_score", 1)
        items.append((due, row, "Grants.gov deadline", minimum))
    body = f'<section id="dates" class="stack"><h2>Dates in the next {horizon} days</h2>'
    matches, other = [], []
    grouped = {}
    for due, row, stage, minimum in sorted(items, key=lambda item: item[0]):
        key = (due, row["title"])
        is_match, stages = grouped.setdefault(key, (False, []))
        stages.append(link(row["url"], stage))
        grouped[key] = (is_match or row.get("score", 0) >= minimum, stages)
    for (due, title), (is_match, stages) in grouped.items():
        group = matches if is_match else other
        remaining = escape(days_text(due.isoformat(), as_of))
        when = f'<span class="date">{due:%d %b %Y}</span> <span class="days">{remaining}</span>'
        group.append([when, escape(title), " · ".join(dict.fromkeys(stages))])
    headers = ["Date", "Program or notice", "Stage and source"]
    if matches:
        body += '<p class="note">Follow the stage links to check the exact time and application requirements.</p>' + table(headers, matches)
    else:
        body += "<p>No matching NSF or Grants.gov dates in this period. Monitored sources can have separate deadlines.</p>"
    if other:
        body += f"<details><summary>Dates for other notices ({len(other)})</summary>" + table(headers, other) + "</details>"
    return body + "</section>"


def near_dates(groups, as_of, horizon=45):
    """List every reviewed stage date in the horizon, including full-proposal dates after a first stage."""
    labels = {"ranked": "Ranked", "support": "Support grant", "recheck": "Needs a new review"}
    items = []
    for group, label in labels.items():
        for row in groups.get(group, []):
            for stage in stage_dates(row):
                due = parse_date(stage["date"])
                if due and 0 <= (due - as_of).days <= horizon:
                    stage_label = stage["label"] + (" — " + stage["time"] if stage.get("time") else "")
                    items.append((due, row.get("title", ""), [date_html(stage["date"], as_of), link("#" + row["id"], row["title"]),
                                                             escape(stage_label), escape(label)]))
    if not items:
        return ""
    body = '<section class="card stack" id="dates"><h2>Dates in the next ' + str(horizon) + " days</h2>" + back_to_ranked_list()
    body += "<p class='section-intro'>Reviewed calls only. Each date is labeled by its submission stage.</p>"
    rows = [cells for _, _, cells in sorted(items, key=lambda item: (item[0], item[1]))]
    return body + table(["Date", "Call", "Submission stage", "Group"], rows) + "</section>"


def previous_live_run(root, run_dir, meta):
    """Return the live run before this one. A replay is never used for a comparison."""
    named = meta.get("previous_run")
    if named and (root / named / "metadata.json").exists() and (root / named).resolve() != run_dir.resolve():
        if read(root / named / "metadata.json", {}).get("mode") == "live public-source search":
            return root / named
    started, best = meta.get("created_utc") or "", None
    for path in (root / "data/runs").glob("*/metadata.json"):
        other = read(path, {})
        stamp = other.get("created_utc") or ""
        if path.parent.resolve() == run_dir.resolve() or other.get("mode") != "live public-source search":
            continue
        if not stamp or not started or stamp >= started:
            continue
        if best is None or stamp > best[0]:
            best = (stamp, path.parent)
    return best[1] if best else None


def dates_key(row):
    return [(item.get("stage"), item.get("kind"), item.get("start"), item.get("end")) for item in row.get("due_dates", [])]


def run_changes(root, run_dir, meta, catalog=None):
    """Compare this run with the previous live run. Page text uses a readable-text hash, not raw HTML."""
    previous = previous_live_run(root, run_dir, meta)
    if previous is None:
        return None
    current_settings = read(run_dir / "search_config.json", {})
    prior_settings = read(previous / "search_config.json", {})
    current = {row["url"]: row for row in (catalog if catalog is not None else catalog_with_facts(run_dir))}
    old = {row["url"]: row for row in catalog_with_facts(previous)}
    result = {"previous": previous, "previous_meta": read(previous / "metadata.json", {}),
              "new_pages": [row for url, row in current.items() if url not in old],
              "removed_pages": [row for url, row in old.items() if url not in current],
              "failed_pages": [row for url, row in current.items()
                               if url in old and row.get("status") != "ok" and old[url].get("status") == "ok"],
              "date_changed": [], "text_changed": []}
    for url, row in current.items():
        before = old.get(url)
        if not before or row.get("status") != "ok" or before.get("status") != "ok":
            continue
        if "due_dates" in row and "due_dates" in before and dates_key(row) != dates_key(before):
            result["date_changed"].append((row, before))
        elif row.get("content_sha256") and before.get("content_sha256") and row["content_sha256"] != before["content_sha256"]:
            result["text_changed"].append(row)
    result["settings_changed"] = bool(current_settings and prior_settings and current_settings != prior_settings)
    new_records = {row["id"]: row for row in read(run_dir / "candidates.json", [])}
    old_records = {row["id"]: row for row in read(previous / "candidates.json", [])}
    result["grants_new"] = [row for key, row in new_records.items() if key not in old_records]
    result["grants_missing"] = [row for key, row in old_records.items() if key not in new_records]
    result["grants_changed"] = []
    for key, row in new_records.items():
        if key in old_records:
            fields = changed_fields(row, old_records[key])
            if fields:
                result["grants_changed"].append((row, fields))
    seen = {row.get("url") for row in read(previous / "nsf/feed_items.json", [])}
    feeds = {}
    for row in read(run_dir / "nsf/feed_items.json", []):
        if row.get("url") not in seen:
            feeds.setdefault(row.get("url"), row)
    result["feeds_new"] = list(feeds.values())
    result["sources_changed"] = [row for row in read(run_dir / "source_checks.json", []) if row.get("change") == "changed"]
    return result


def change_anchor(heading):
    return "change-" + re.sub(r"[^a-z0-9]+", "-", heading.lower()).strip("-")


def change_list(heading, items):
    """Show a short list in full. A long list is collapsed, as a large source list."""
    if not items:
        return ""
    content = '<ul class="change-list">' + "".join("<li>" + item + "</li>" for item in items) + "</ul>"
    label = escape(heading) + " (" + str(len(items)) + ")"
    if len(items) <= VISIBLE_LIST:
        return '<h3 id="' + change_anchor(heading) + '">' + label + "</h3>" + content
    return '<details id="' + change_anchor(heading) + '"><summary>' + label + "</summary>" + content + "</details>"


def changes_section(changes, links, as_of, review=None):
    body = '<section class="card" id="changes"><h2>Changes since the last search</h2>'
    if review:
        body += "<h3>Findings reviewed on " + escape(review["checked"]) + "</h3><p>" + escape(review["summary"]) + "</p><ul>"
        for item in review.get("items", []):
            body += "<li><strong>" + link("#" + item["id"], item["title"]) + "</strong>: " + escape(item["finding"]) + "</li>"
        body += "</ul><p class='note'>" + escape(review.get("coverage", "")) + "</p>"
    if changes is None:
        return body + "<p>This is the first live search. The next report will show what changed.</p></section>"
    body += "<p class='section-intro'>Compared with the live search started " + escape(local_time(changes["previous_meta"]))
    body += ". A change is a reason to read the source. It is not a review finding.</p>"

    if changes.get("settings_changed"):
        body += '<p class="note">The two searches used different settings. A change in topics or agencies can add or remove notices.</p>'

    def status(url):
        entry = links.for_url(url)
        return ' <span class="note">— ' + escape(entry[0]) + "</span>" if entry else ""

    counts = [("New NSF catalog pages", changes["new_pages"]), ("NSF pages with changed listed dates", changes["date_changed"]),
              ("Other NSF page text changes", changes["text_changed"]), ("NSF pages that could not be read this time", changes["failed_pages"]),
              ("NSF pages no longer collected", changes["removed_pages"]), ("New NSF feed items", changes["feeds_new"]),
              ("New Grants.gov notices", changes["grants_new"]), ("Changed Grants.gov notices", changes["grants_changed"]),
              ("Grants.gov notices not returned", changes["grants_missing"]),
              ("Monitored sources with changed text", changes["sources_changed"])]
    changed = [(name, items) for name, items in counts if items]
    unchanged = [name for name, items in counts if not items]
    if not changed:
        return body + "<p><strong>No changes were found in the collected records.</strong></p><p class='note'>Checked: " + escape(
            "; ".join(unchanged)) + ".</p></section>"
    body += table(["Record type", "Count"], [[link("#" + change_anchor(name), name), str(len(items))]
                                             for name, items in changed]).replace("<table>", '<table class="counts">', 1)
    if unchanged:
        body += '<p class="note">No change: ' + escape("; ".join(unchanged)) + ".</p>"
    body += change_list("New NSF catalog pages", [link(r["url"], r.get("title", r["url"])) + status(r["url"]) for r in changes["new_pages"]])
    dated = []
    for row, before in changes["date_changed"]:
        now = "; ".join(describe_due(item) for item in row.get("due_dates", [])) or "no dates listed"
        then = "; ".join(describe_due(item) for item in before.get("due_dates", [])) or "no dates listed"
        dated.append(link(row["url"], row.get("title", "")) + status(row["url"]) + '<br><span class="note">Before: ' + escape(then)
                     + "<br>Now: " + escape(now) + "</span>")
    body += change_list("NSF pages with changed listed dates", dated)
    body += change_list("Other NSF page text changes", [link(r["url"], r.get("title", "")) + status(r["url"]) for r in changes["text_changed"]])
    body += change_list("NSF pages that could not be read this time",
                        [link(r["url"], r.get("title", "")) + " — " + escape(r.get("error", "")) for r in changes["failed_pages"]])
    body += change_list("NSF pages no longer collected", [link(r["url"], r.get("title", "")) + status(r["url"]) for r in changes["removed_pages"]])
    body += change_list("New NSF feed items", [link(r["url"], r.get("title", "")) + status(r["url"]) + ' <span class="note">'
                                               + escape(r.get("published", "")) + "</span>" for r in changes["feeds_new"]])

    def grants_status(row):
        entry = links.for_grants(row["id"])
        return ' <span class="note">— ' + escape(entry[0]) + "</span>" if entry else ""

    body += change_list("New Grants.gov notices", [link(r["url"], r.get("number", "") + ": " + r.get("title", "")) + grants_status(r)
                                                   + ' <span class="note">' + escape(r.get("agency", "")) + "</span>" for r in changes["grants_new"]])
    body += change_list("Changed Grants.gov notices", [link(r["url"], r.get("number", "") + ": " + r.get("title", "")) + grants_status(r)
                                                       + ' <span class="note">Changed fields: ' + escape(", ".join(fields)) + "</span>"
                                                       for r, fields in changes["grants_changed"]])
    body += change_list("Grants.gov notices not returned", [link(r["url"], r.get("number", "") + ": " + r.get("title", ""))
                                                            + ' <span class="note">Not returned is not proof of closure.</span>'
                                                            for r in changes["grants_missing"]])
    body += change_list("Monitored sources with changed text", [link(r["url"], r["id"]) for r in changes["sources_changed"]])
    return body + "</section>"


def leads_section(catalog, links, changes, as_of, visible=20, lead_score=LEAD_SCORE, profile=None):
    """List unreviewed NSF pages to screen next. This list has no rank and makes no eligibility finding."""
    new_urls = {row["url"] for row in changes["new_pages"]} if changes else set()
    date_urls = {row["url"] for row, _ in changes["date_changed"]} if changes else set()
    leads = []
    for row in catalog:
        if row.get("status") != "ok" or row.get("page_status") == "archived_or_not_accepting" or links.for_url(row["url"]):
            continue
        reasons = (["New in this search"] if row["url"] in new_urls else []) + (["Listed dates changed"] if row["url"] in date_urls else [])
        if not reasons and row.get("score", 0) < lead_score:
            continue
        found = next_listed_date(row.get("due_dates"), as_of)
        leads.append(((not reasons, -row.get("score", 0), found[0] if found else date.max, row.get("title", "")), row, reasons))
    body = '<section class="card" id="leads"><h2>NSF leads</h2>'
    body += '<details><summary>Search criteria</summary>'
    body += f"<p>New pages and changes to dates appear first. The minimum score for other pages is {lead_score}.</p>"
    if profile:
        body += "<p>Fields in this search: " + escape(", ".join(group["name"] for group in profile["term_groups"])) + ".</p>"
        if profile.get("penalties"):
            body += "<p>Penalties: " + escape(", ".join(item["name"] for item in profile["penalties"])) + ".</p>"
    body += "</details>"
    if not leads:
        return body + "<p>No unreviewed NSF page meets these conditions in this run.</p></section>"
    body += f'<details id="nsf-list"><summary>Review NSF pages ({len(leads)})</summary>'
    rows = []
    for _, row, reasons in sorted(leads, key=lambda item: item[0]):
        why = escape("; ".join(reasons + ["Topic score " + str(row.get("score", 0))]))
        if row.get("matched_terms"):
            why += '<p class="note">Terms: ' + escape(", ".join(dict.fromkeys(row["matched_terms"]))) + "</p>"
        rows.append([link(row["url"], row.get("title", "")) + '<p class="note">' + escape(row.get("kind", "")) + "</p>", why,
                     listed_date_cell(row, as_of), escape("; ".join(row.get("page_flags", [])) or "None shown")])
    headers = ["NSF lead", "Why it is listed", "Next date on NSF page", "Page flags"]
    body += table(headers, rows[:visible])
    if len(rows) > visible:
        body += "<details><summary>More leads to screen (" + str(len(rows) - visible) + ")</summary>" + table(headers, rows[visible:]) + "</details>"
    return body + "</details></section>"


def screened_nsf_leads(root):
    records = read(root / "data/nsf_screened_leads.json", [])
    if not records:
        return ""
    body = '<section class="card" id="screened-leads"><h2>Other NSF leads checked</h2>' + back_to_ranked_list()
    body += "<p>This is a limited check of topic, format, and entry stage. These entries are not ranked or confirmed eligible.</p>"
    rows = [[link(row["url"], row["title"]), escape(row["finding"]), date_html(row["checked"], None)] for row in records]
    return body + table(["NSF lead", "Why it is outside the ranked list", "Checked"], rows) + "</section>"


def source_highlights(root, checks, settings):
    """Quote the saved page only when the configured phrase and the content hash both match."""
    sources = {item["id"]: item for item in settings}
    cards = []
    for check in checks:
        source = sources.get(check["id"], {})
        phrase = source.get("highlight")
        if not phrase or check.get("status") != "ok" or not check.get("sha256"):
            continue
        text = source_text(root, check["id"], check["sha256"]) or ""
        start = text.lower().find(phrase.lower())
        if start < 0:
            continue
        excerpt = re.split(r"(?<=[.!?)])\s+(?=[A-Z])", text[start:], maxsplit=1)[0]
        if excerpt.lower().startswith("applications are currently closed"):
            excerpt = "Applications are closed. Check the source for the next round."
        title = source.get("label") or check["id"].replace("_", " ")
        cards.append("<article>" + link(check["url"], title) + "<p>" + escape(brief(excerpt, 32)) + "</p></article>")
    if not cards:
        if 0 < len(checks) <= 3:
            pages = [link(r["url"], sources.get(r["id"], {}).get("label") or r["id"].replace("_", " ")) for r in checks]
            return '<p class="note">Source links · ' + " · ".join(pages) + "</p>"
        return ""
    return '<h2>Source highlights</h2><div class="highlights">' + "".join(cards) + "</div>"


def portal_date(row):
    if row.get("portal_status") == "forecasted":
        return "Forecast"
    if row.get("date_state") == "possible_placeholder_date":
        return "Check date"
    if row.get("date_state") in ("closed", "archived", "past_date_check_amendment"):
        return "Check for an update"
    closing = parse_date(row.get("close_date"))
    return closing.strftime("%d %b %Y") if closing else escape(row.get("close_date") or "Not stated")


def match_counts(programs, matches, checks):
    parts = []
    for items, label in ((programs, "NSF catalog match"), (matches, "Grants.gov match"), (checks, "monitored page")):
        if len(items) != 1:
            label += "es" if label.endswith("match") else "s"
        parts.append(f"<span><strong>{len(items)}</strong> {label}</span>")
    return '<p class="scope">' + "".join(parts) + "</p>"


def search_overview(root, catalog, nsf, others, checks, config, as_of):
    """Show the search results when there are no manual reviews."""
    report = config.get("report", {})
    visible = report.get("visible_leads", 20)
    score = report.get("lead_score", LEAD_SCORE)
    minimum = report.get("min_score", 1)
    body = '<section id="recommendations" class="card results">'
    highlights = source_highlights(root, checks, config.get("sources", []))
    eligible = [r for r in catalog if r.get("status") == "ok" and r.get("page_status") != "archived_or_not_accepting"]
    best = max(eligible, key=lambda r: r.get("score", 0), default=None)
    matches = [r for r in others if r.get("score", 0) >= minimum]
    matches += [r for r in nsf if r.get("score", 0) >= score]
    matches.sort(key=lambda r: (-r["score"], parse_date(r.get("close_date")) or date.max))
    programs = sorted([r for r in eligible if r.get("score", 0) >= score], key=lambda r: -r["score"])
    if not matches:
        body += highlights
    body += "<h2>Search results</h2>"
    if programs or matches:
        body += '<p class="note">Higher scores indicate closer topic matches. Check eligibility and submission dates in each notice.</p>'
        rows = []
        if programs:
            row = programs[0]
            rows.append([link(row["url"], row["title"]) + matched_terms_html(row), "NSF catalog", escape(str(row["score"])),
                         listed_date_cell(row, as_of)])
        for row in matches:
            if programs and row["title"] == programs[0]["title"]:
                continue
            rows.append([link(row["url"], row["title"]) + matched_terms_html(row), escape(row.get("agency", "")),
                         notice_score(row), portal_date(row)])
        headers = ["Program or notice", "Source", "Score", "Listed date"]
        body += table(headers, rows[:visible])
        if len(rows) > visible:
            body += f"<details><summary>More matching notices ({len(rows) - visible})</summary>" + table(headers, rows[visible:]) + "</details>"
        if len(programs) > 1:
            body += f'<p class="note"><a href="#nsf-list">Review all {len(programs)} NSF catalog matches</a></p>'
    else:
        body += '<p>No notice reached the score thresholds. <a href="#search-records">Browse all records</a> or adjust the search terms.</p>'
    if others:
        details = sum("description" in r for r in others)
        body += f'<p class="note">The search retrieved details for {details} of {len(others)} notices from other agencies.'
        if details < len(others):
            body += f" The remaining {len(others) - details} were scored by title alone."
        body += "</p>"
    if best and 0 < best.get("score", 0) < score:
        body += '<details><summary>Closest NSF catalog match below the threshold</summary>'
        body += link(best["url"], best["title"]) + matched_terms_html(best)
        body += f'<p class="note">Score {best["score"]} · Minimum {score}</p></details>'
    if matches:
        body += highlights
    return body + "</section>", match_counts(programs, matches, checks)


def notice_score(row):
    score = str(row.get("score", 0))
    return escape(score) if "description" in row else escape(score) + " (Title only)"


def render_report(run_dir, destination, root, current_review=False):
    meta = read(run_dir / "metadata.json", {})
    candidates = read(run_dir / "candidates.json", [])
    shortlist = read(run_dir / "shortlist.json", [])
    config = read(run_dir / "search_config.json", {})
    report = config.get("report", {})
    horizon = report.get("deadline_days", 45)
    as_of = parse_date(meta.get("as_of")) or datetime.now(HST).date()
    if current_review:
        notes = read(root / "data/opportunity_reviews.json", {})
        manual = read(root / "data/opportunities.json", shortlist)
        as_of = max(as_of, datetime.now(HST).date())
        source_checks = merge_manual_source_checks(
            read(run_dir / "source_checks.json", []), read(root / "data/manual_source_checks.json", []), meta.get("created_utc"))
        review_days = report.get("review_days", 35)
        shortlist = [curated_state(dict(row, review=notes.get(row.get("id"), row.get("review", {}))), as_of, source_checks, review_days)
                     for row in manual]
        shortlist = [dict(row, source_change_html=source_change_html(row, root)) if row.get("changed_sources") else row for row in shortlist]
    ranking_notes = read(root / "search_config/report_rankings.json", {})
    shortlist = [dict(row, ranking_note=ranking_notes.get(row.get("id"), {})) for row in shortlist]
    team, fit_review = {}, {}
    if current_review:
        # Team fit applies to the current report only. Archived run reports keep their original order.
        team, fit_review = read(root / "search_config/team.json", {}), read(root / "data/team_fit.json", {})
        fits = fit_review.get("fit", {})
        shortlist = [dict(row, team_fit=dict(fits[row["id"]], checked=fits[row["id"]].get("checked", fit_review.get("checked"))))
                     if row.get("id") in fits else row for row in shortlist]
    groups = recommendation_groups(shortlist)
    ranks = {row["id"]: index for index, row in enumerate(groups["ranked"], 1)}
    links = ReviewLinks(groups, ranks, read(root / "data/nsf_screened_leads.json", []))
    catalog = catalog_with_facts(run_dir)
    changes = run_changes(root, run_dir, meta, catalog) if meta.get("mode") == "live public-source search" else None
    checks = read(run_dir / "source_checks.json", [])
    coverage = read(run_dir / "nsf/coverage.json", {})
    name = config.get("profile", {}).get("name", "")
    title = "Research funding report" + (" · " + name if name else "")
    nsf = [r for r in candidates if r.get("agency", "").startswith("NSF")]
    others = sorted([r for r in candidates if not r.get("agency", "").startswith("NSF")], key=lambda r: -r.get("score", 0))
    if shortlist:
        overview, scope = recommendation_overview(groups, ranks, as_of), ""
    else:
        overview, scope = search_overview(root, catalog, nsf, others, checks, config, as_of)
    label = "Research funding" if meta.get("mode") == "live public-source search" else "Research funding · Saved replay"
    body = f'<header class="mast"><div class="line"><span class="label">{label}</span><span>{escape(local_time(meta))}</span></div>'
    body += "<h1>" + escape(name or title) + "</h1>" + scope
    if meta.get("as_of") != as_of.isoformat() or meta.get("mode") != "live public-source search":
        body += '<p class="scope">Dates relative to ' + as_of.strftime("%d %b %Y") + "</p>"
    body += "</header>"
    heading = "Ranked list" if shortlist else "Results"
    body += f'<nav><a href="#recommendations">{heading}</a><a href="#dates">Dates</a>'
    body += '<a href="#changes">Changes</a>' if meta.get("mode") == "live public-source search" else ""
    if shortlist:
        body += '<a href="#nsf-recommendations">NSF details</a><a href="#other-recommendations">Other agencies</a>'
        body += '<a href="#watchlist">Other options</a>'
    body += '<a href="#leads">NSF leads</a>'
    body += '<a href="#search-records">All records</a><a href="#coverage">Coverage</a><a href="#files">History</a></nav>'
    warnings = list(meta.get("errors", []))
    if any(r.get("id") == "nsf_funding" and r.get("http_status") == 202 for r in checks):
        warnings.append("The NSF browser search returned HTTP 202 with no content. This older run used a source that needs human verification.")
    if warnings:
        body += '<div class="card warning"><h2>Checks that need attention</h2><ul>'
        body += "".join("<li>" + escape(x) + "</li>" for x in warnings) + "</ul></div>"
    body += overview
    empty_dates = f'<section class="card" id="dates"><h2>Dates in the next {horizon} days</h2><p>No reviewed date.</p></section>'
    if shortlist:
        body += near_dates(groups, as_of, horizon) or empty_dates
    else:
        body += unreviewed_dates(catalog, candidates, as_of, horizon, report)
    if meta.get("mode") == "live public-source search":
        refresh_review = read(root / "data/refresh_reviews.json", {}).get(run_dir.name) if current_review else None
        body += changes_section(changes, links, as_of, refresh_review)
    if shortlist:
        body += '<section id="nsf-recommendations"><h2>NSF: recommendation details</h2>' + back_to_ranked_list()
        for row in groups["ranked"]:
            if row.get("title", "").startswith("NSF"):
                body += opportunity_card(row, ranks[row["id"]], as_of, team)
        body += '</section><section id="other-recommendations"><h2>Other agencies: recommendation details</h2>' + back_to_ranked_list()
        for row in groups["ranked"]:
            if not row.get("title", "").startswith("NSF"):
                body += opportunity_card(row, ranks[row["id"]], as_of, team)
        body += '</section><section id="mechanisms"><h2>General proposal types (not funding announcements)</h2>' + back_to_ranked_list()
        body += "<p>These are unranked proposal mechanisms. Identify a receiving program and obtain its required approval.</p>"
        for row in groups["mechanisms"]:
            body += opportunity_card(dict(row, recommendation_group="General proposal type"), as_of=as_of, team=team)
        if not groups["mechanisms"]:
            body += "<p>No general proposal types in this saved list.</p>"
        body += '</section><section id="watchlist"><h2>Hardware calls, support grants, watch items, and records to check</h2>'
        body += back_to_ranked_list()
        body += "<p>These entries have no recommendation rank. Read the reason before you plan an application.</p>"
        headings = {"hardware": "Calls that need a hardware build: outside your current focus",
                    "support": "Support grants: not new research awards", "watch": "Watch items and weak matches",
                    "recheck": "Confirm entry conditions or update the review"}
        for group, heading in headings.items():
            if groups[group]:
                body += "<h3>" + escape(heading) + "</h3>"
                for row in groups[group]:
                    body += opportunity_card(dict(row, recommendation_group=heading), as_of=as_of, team=team)
        if not any(groups[group] for group in headings):
            body += "<p>No entries in these groups.</p>"
        body += "</section>"
    body += screened_nsf_leads(root)
    body += leads_section(catalog, links, changes, as_of, report.get("visible_leads", 20),
                          report.get("lead_score", LEAD_SCORE), config.get("profile"))
    body += '<section id="search-records"><h2>Complete search records</h2>'
    body += '<div class="records-controls" hidden><button type="button" data-expand="true">Expand all search records</button>'
    body += '<button type="button" data-expand="false">Collapse search records</button></div>'
    body += catalog_section(run_dir, links, as_of, catalog)
    body += f'<details id="nsf-notices"><summary>NSF notices on Grants.gov ({len(nsf)})</summary>'
    body += "<p>Check the applicant requirements in each notice before you apply.</p>"
    rows = [[link(r["url"], r["title"]), escape(brief(r.get("description") or "Open the notice for a research summary.")),
             escape(r.get("close_date") or "Not stated"), ReviewLinks.cell(links.for_grants(r["id"]))]
            for r in sorted(nsf, key=lambda r: -r.get("score", 0))]
    body += table(["Notice", "Research scope from the notice", "Portal date", "Review status"], rows) + "</details>"
    feeds = read(run_dir / "nsf/feed_items.json", [])
    body += "<details><summary>NSF news and upcoming dates (" + str(len(feeds)) + ")</summary>"
    rows = [[link(r["url"], r["title"]), escape(r.get("published", "")), escape(brief(r.get("description", "")))] for r in feeds]
    body += table(["Notice", "Publication date", "Research summary"], rows) + "</details>"
    body += f'<details id="other-notices"><summary>Other agencies ({len(others)})</summary>'
    rows = [[link(r["url"], r["title"]) + matched_terms_html(r), escape(r.get("agency", "")), escape(r.get("close_date") or "Not stated"),
             notice_score(r), ReviewLinks.cell(links.for_grants(r["id"]))] for r in others]
    body += table(["Notice", "Agency", "Portal date", "Topic score", "Review status"], rows) + "</details>"
    body += '</section><section class="card" id="coverage"><h2>Search coverage</h2>'
    body += '<div class="totals">'
    for target, label, items in (("catalog-section", "NSF catalog pages", catalog), ("nsf-notices", "NSF notices", nsf),
                                 ("other-notices", "other agency notices", others), ("source-checks", "monitored pages", checks)):
        if len(items) == 1:
            label = label.removesuffix("s")
        body += f'<a href="#{target}"><strong>{len(items)}</strong>{label}</a>'
    body += "</div>"
    body += f"<p>The search completed {meta.get('search_ok', 0)} of {meta.get('search_total', 0)} Grants.gov queries. "
    body += f"The report includes details for {sum('description' in r for r in nsf)} of {len(nsf)} NSF notices.</p>"
    if meta.get("nsf_status") != "public sources checked":
        body += "<p>NSF coverage · " + escape(meta.get("nsf_status", "not recorded")) + "</p>"
    body += "<details><summary>How the search checked coverage</summary>"
    if coverage and "pages_read" in coverage:
        body += f"<p>NSF public catalog: {coverage['pages_read']}/{coverage['catalog_pages']} pages read. "
        body += f"Funding document URLs indexed: {coverage['sitemap_funding_urls']}.</p>"
        body += f"<p>Reference check: {coverage['browser_baseline_count']} current browser-export entries on "
        body += escape(coverage.get("browser_baseline_date") or "unknown date") + ". "
        body += f"{len(coverage['baseline_pages_not_read'])} reference pages could not be read.</p>"
        reused = coverage.get("cached_pages", 0)
        if meta.get("mode") == "live public-source search" and coverage.get("fetch_policy") and not reused:
            body += "<p>All catalog pages were requested live. No cached catalog responses were used.</p>"
        elif reused:
            body += f"<p>This older run reused {reused} catalog page responses.</p>"
        read_pages = [row for row in catalog if "due_dates" in row]
        dated = sum(1 for row in read_pages if any(item.get("start") for item in row["due_dates"]))
        anytime = sum(1 for row in read_pages if any(item.get("anytime") for item in row["due_dates"]))
        body += f"<p>NSF page dates: {dated} pages list a dated stage and {anytime} state that proposals are accepted anytime. "
        letters = sum(1 for row in read_pages if row.get("kind") == "Dear Colleague Letter"
                      and not any(item.get("start") or item.get("anytime") for item in row["due_dates"]))
        body += f"{len(read_pages) - dated - anytime} pages have no structured date, including {letters} letters. "
        body += "Check the notice and the linked solicitation for dates.</p>"
        body += "<p>Check any source that changed or could not be read. "
        body += "The search covers only the sources listed here.</p>"
    else:
        body += "<p>This run has no expanded NSF catalog record.</p>"
    body += '</details><details id="source-checks"><summary>Primary source checks</summary>'
    labels = {r["id"]: r.get("label", r["id"]) for r in config.get("sources", [])}
    rows = [[link(r["url"], labels.get(r["id"], r["id"])), escape(r.get("error") or r.get("status", "")),
             escape(r.get("change", ""))] for r in checks]
    body += table(["Source", "Result", "Change"], rows) + "</details></section>"
    body += '<details id="files"><summary>History and supporting records</summary>' + back_to_ranked_list() + "<ul>"
    history = [(root / "reports/index.html", "Past runs in Honolulu time"),
               (run_dir / "report.md", "Search record as Markdown"),
               (run_dir / "candidates.json", "All agency candidate data"),
               (run_dir / "nsf/catalog.json", "NSF catalog data"),
               (run_dir / "nsf/changed_urls.json", "New or changed NSF document URLs")]
    for target, label in history:
        if target.exists() or target == root / "reports/index.html":
            body += "<li>" + file_link(target, destination, label) + "</li>"
    body += "</ul><p class='standalone-note note' hidden>This copy is outside the project folder, so the project files above are "
    body += "plain text. All other links in this report work.</p>"
    body += "<p>Run archive: <code>" + escape(str(run_dir.relative_to(root))) + "</code>.</p></details>"
    body += local_marker_script(root, destination)
    body += """
<script>
(function() {
    // An emailed copy cannot load the project-folder marker. Show project files as text instead of broken links.
    if (!window.fundingReportProjectFiles) {
        document.querySelectorAll("a.local-file").forEach(function(link) {
            const text = document.createElement("span");
            text.className = "local-missing";
            text.title = "This file is in the project folder. It is not part of this copy.";
            text.textContent = link.textContent + " (project file, not included)";
            link.replaceWith(text);
        });
        document.querySelectorAll(".standalone-note").forEach(function(note) { note.hidden = false; });
    }
    const controls = document.querySelector(".records-controls");
    if (controls) {
        controls.hidden = false;
        controls.addEventListener("click", function(event) {
            const button = event.target.closest("button[data-expand]");
            if (!button) return;
            const expand = button.dataset.expand === "true";
            document.querySelectorAll("#search-records details, #coverage details, #files").forEach(function(section) {
                section.open = expand;
            });
        });
    }
    function revealTarget() {
        let target;
        try { target = document.getElementById(decodeURIComponent(window.location.hash.slice(1))); }
        catch (error) { return; }
        if (!target) return;
        let element = target;
        while (element) {
            if (element.tagName === "DETAILS") element.open = true;
            element = element.parentElement;
        }
    }
    window.addEventListener("hashchange", revealTarget);
    revealTarget();
})();
</script>
"""
    destination.write_text(page(title, body), encoding="utf-8")


def write_index(root):
    destination = root / "reports/index.html"
    destination.parent.mkdir(exist_ok=True)
    body = "<h1>Funding reports</h1>"
    if (root / "FUNDING_REPORT.html").exists():
        body += "<div class='card'><p>" + file_link(root / "FUNDING_REPORT.html", destination, "Open the latest live search") + "</p></div>"
    body += "<h2>Past runs</h2><p>All times below use Honolulu time. Replay means saved data; it is not a new search.</p>"
    entries = []
    latest = read(root / "data/latest.json", {}).get("run_path")
    for path in (root / "data/runs").glob("*/metadata.json"):
        meta = read(path, {})
        run_dir = path.parent
        if (run_dir / "report.html").exists():
            label = local_time(meta) + (" — latest live search" if str(run_dir.relative_to(root)) == latest else "")
            entries.append((meta.get("created_utc", ""), [file_link(run_dir / "report.html", destination, label),
                           escape(meta.get("mode", "")), escape(meta.get("coverage", "")), escape(run_dir.name)]))
    body += table(["Honolulu start time", "Run type", "Coverage", "Archive folder"], [r[1] for r in sorted(entries, reverse=True)])
    body += "<p>New folders use YYMMDD_HHMMSS_HST. Existing UTC folders are kept so saved links still work.</p>"
    destination.write_text(page("Funding reports", body), encoding="utf-8")


def publish_latest(root, run_dir):
    meta = read(run_dir / "metadata.json", {})
    if meta.get("mode") != "live public-source search":
        return False
    render_report(run_dir, root / "FUNDING_REPORT.html", root, current_review=True)
    return True


def publish_run(root, run_dir, latest=False):
    write_local_marker(root)
    render_report(run_dir, run_dir / "report.html", root)
    if (run_dir / "nsf/catalog.json").exists():
        render_nsf(run_dir, run_dir / "nsf/catalog.html", root)
    if latest:
        publish_latest(root, run_dir)
    write_index(root)


def rebuild_reports(root):
    for path in (root / "data/runs").glob("*/metadata.json"):
        publish_run(root, path.parent)
    latest = read(root / "data/latest.json", {})
    if latest.get("run_path"):
        publish_latest(root, root / latest["run_path"])
    write_index(root)
