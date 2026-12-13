# Research funding search

Find U.S. research funding opportunities from the National Science Foundation (NSF) and other agencies.
The search reads public notices, compares them with the previous run, and writes a local HTML report.
It runs on Linux and WSL2 Ubuntu with Python 3.10 or later. You need internet access for a live search.
You do not need an account or an API key.

## Get the project

Clone this repository or download and extract its ZIP file. Open a terminal in the project folder.
On Windows, use Ubuntu in WSL2 for setup. Keep the folder on a drive that WSL can access.

## Choose a search

Each example is a complete search.

| Option | Research interests | Settings file | Grants.gov queries | Monitored pages |
| --- | --- | --- | ---: | ---: |
| 1 | Particle physics, research software and AI | [physics.json](search_config/examples/physics.json) | 14 | 47 |
| 2 | Coral biology and reef restoration in Hawaii | [hawaii-corals.json](search_config/examples/hawaii-corals.json) | 7 | 3 |
| 3 | Water resources, renewable energy and learning sciences (default) | [search.json](search_config/search.json) | 5 | 1 |

To make your own search, copy any example to `search_config/search.local.json` and edit `profile.term_groups`.
Put public search phrases in `keywords`. Use `terms` for additional local matches and `title_terms` for title matches only.
The [configuration guide](search_config/README.md) shows how to keep several personal searches and explains all settings.

## Set up and run

On Ubuntu, use these commands to install the dependencies and check your settings.

```bash
sudo apt update && sudo apt install -y python3-venv poppler-utils
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests
```

To open the menu, double-click [run-search.cmd](run-search.cmd) on Windows or run `bash run-search.sh` on Linux or WSL.
The Windows launcher uses the WSL distribution named Ubuntu.

Select **1**, **2** or **3** for one of the examples above. Option **3** always uses the general example.
Select **4** for your personal file in `search_config/search.local.json`. Select **5** to enter the path to another JSON file.
Select **0** to exit without a search.

Selecting an existing file starts a live search. The launcher tries to open the HTML report when the search finishes.
If a file is missing, the menu asks you to select another file.

### Check the examples offline

Any command-line option skips the menu. To check all three examples without sending a request, run these commands.

```bash
bash run-search.sh --config search_config/examples/physics.json --check-config
bash run-search.sh --config search_config/examples/hawaii-corals.json --check-config
bash run-search.sh --config search_config/search.json --check-config
```

### Run without the menu

To start one live search, repeat its command without `--check-config`. For example, run the following command for coral research.

```bash
bash run-search.sh --config search_config/examples/hawaii-corals.json
```

With command-line options and no `--config`, a new search uses `search_config/search.local.json` if it exists. Otherwise it uses `search_config/search.json`.
The launcher uses `.venv` automatically when it exists. Poppler supplies `pdftotext`, which reads the PDF notices.
A live search can take several minutes. The first search establishes the baseline for later comparisons.
Open `FUNDING_REPORT.html` in the project folder. You can also open the file in a text editor. Each table row and cell starts on a new line.

If you supply command-line options, open the printed report path yourself.
For a list of options, run `bash run-search.sh --help`.

## Read the first report

The heading shows the number of matches from each source. NSF and Grants.gov can list the same opportunity.
Select **All records** to see every notice. Open **Coverage** to check how many records the search collected.
**Source highlights** shows excerpts from the saved sources when the configured phrases occur.
A source can describe a program that has no open call. Follow the link to check the current status.
**Search results** shows the highest scoring NSF program and matching Grants.gov notices when they meet your limits.
A **Title only** score does not include the description. Open the monitored pages to check for calls that are separate from Grants.gov.
See **NSF leads** and **Complete search records** for details. Save your findings after review to see recommendations.
Check the official notice, all amendments, applicant requirements and each required submission date.
A topic score shows which leads to read first. It cannot establish eligibility.

Follow the [manual review procedure](search_config/manual_searches.md) to record your findings.
The [configuration guide](search_config/README.md) explains how to select agencies, change the scores and monitor sources.
Run times use Honolulu time. Deadlines keep the time zone of the issuing agency.
The search saves a copy of the settings with each run.

Keep private records out of Git. The files `search_config/team.json`, `data/opportunities.json` and `data/team_fit.json` start empty.
They are part of the repository. Keep personal changes to these files in a separate working copy.
Check the report for private information before you share it.

## Reviewed opportunities

When you have saved reviews, the report starts with a numbered list of specific funding announcements. NSF choices appear first.
Each entry states the scientific goal, expected work, and expertise needed. It also states the reason for its rank and the first check.
The same rank appears on its full detail card. A rank is a review priority, not confirmed eligibility or an award probability.

Each date shows the days that remain. Each date has the label of its submission stage.
If a reviewed call cannot be ranked, it appears below the ranked list with the reason.
A manual review can exceed the age limit (35 days by default). A reviewed source can also change.
If a reviewed status says that the first stage is optional, a passed first-stage date does not remove the call.
The reviewed full-proposal date then controls the date check. A required first stage is never treated this way.

With the example settings, the report includes the following sections.

- **Dates in the next 45 days.** Before manual review, this list shows dates from NSF and posted Grants.gov notices.
  When the same title and date occur twice, the report groups the source links in one row.
  Expand the other dates to check items below the score limits. Forecasts do not count as posted deadlines.
  After manual review, the list uses stage dates for ranked calls, support grants and calls that need a new review.
- **Changes since the last search.** New NSF pages, NSF pages with changed due dates, other NSF text changes,
  failed pages, new feed items, new or changed Grants.gov notices, and changed monitored sources.
  The report flags a change of search settings. The change check compares only fields that both searches retrieved.
  A change is a reason to read the source. It is not a review finding.
- **NSF leads.** Unreviewed NSF pages that are new, have changed dates, or have a topic score of 10 or more.
  This list has no rank and makes no eligibility finding.

## Topic scores

The search requests details for all retained NSF notices and reviewed Grants.gov IDs. It uses title scores to select up to 60 additional notices by default.
Full scores help order the results and select NSF leads and other agency matches for review.
A manual review determines the recommendation rank.
All three examples give double points for a title match. A body match needs two occurrences in one field for the general and physics searches.
The coral search needs only one occurrence.
The report lists the fields and penalties from the saved settings. Each lead shows the matched terms.
See [Fields and scores](search_config/README.md#fields-and-scores) for an example.

## Search history

Open `reports/index.html` for past runs. The search saves the data for each run in `data/runs/`.
You can read the HTML report on its own. Links to other local files need the project folder.
Each live run keeps the NSF pages, feeds, sitemaps, Grants.gov responses and monitored documents.
These files let you check what the sources said on the search date. They account for most of the disk space.
The **Search report** link in each NSF catalog opens the report for that run. When you switch files, the change list still compares with the previous live run.
An offline replay creates a separate report and keeps the latest live report unchanged.
The [saved NSF reference](search_config/nsf_browser_baseline.json) contains 376 titles and URLs from the [NSF funding search](https://www.nsf.gov/funding/opportunities) on November 6, 2026.
The search checks these entries against current sources. The reference cannot establish complete coverage.

## NSF coverage

NSF is the primary source. With the example settings, a live run requests the following records.

1. All posted and forecast NSF records from Grants.gov, including every NSF API detail record.
2. NSF's public sitemap and all funding document URLs listed in it.
3. NSF's new-funding and upcoming-dates RSS feeds.
4. Program and Dear Colleague Letter pages found through those sources.

Every normal run requests all NSF catalog pages again. It does not reuse saved page responses.
It also requests the agency searches, NSF feeds, NSF API details, and monitored notices again.
New or changed document URLs are recorded for review.

The catalog reads the "Upcoming due dates" block on each NSF program page. It keeps the stage label,
for example "Letter of intent required" or "Full proposal". It also records windows, target dates, and explicit "accepted anytime" text.
A blank date block is not read as a rolling call. Many letters and some programs have no date block.
For these, the report tells you to read the letter or the linked solicitation.

The change check compares the readable page text, not the raw HTML.
NSF pages contain cache times and tracking codes that change on each request. These do not count as changes.
Grants.gov can return applicant-type lists in a different order. A different order also does not count as a change.
Automatic discovery does not establish proposal eligibility or renew a manual review date.
See the [manual review procedure](search_config/manual_searches.md).

## Warnings and maintenance

| Exit code | Meaning |
| --- | --- |
| 0 | The command completed. A settings check does not create a report. |
| 1 | The search could not complete. Check the settings, installation and error message. |
| 2 | If the program shows a report path, check the warnings in that report. If it shows command usage, correct the arguments and try again. |

Use `bash run-search.sh --rebuild-reports` to rebuild reports from saved data. The command prints the path to `reports/index.html`, including for offline runs.
To replay one run, replace `RUN_DIRECTORY` with its directory name.

```bash
bash run-search.sh --offline-from data/runs/RUN_DIRECTORY
```

An offline replay returns code 2 because it cannot verify current information.

The [configuration guide](search_config/README.md) lists the search settings and the command-line overrides.
Reviewed opportunity facts are in data/opportunities.json.
Research summaries and organization assessments go in the optional file data/opportunity_reviews.json.
Change manual review dates only after a new review of the official notice.
Reviewed records can include source_evidence hashes. If a monitored source changes or fails, its recommendation moves to the review group.
The report then shows the changed passages: the reviewed text and the current text.
For this, each run keeps a copy of every source text that a review cites in data/evidence/.
Do not delete data/evidence/. Without the reviewed copy, the report can only say that the source changed.
Older runs get a derived nsf/page_facts.json file with page dates. Their original records do not change.
The latest HTML report uses corrected manual facts. Archived run data keeps the original facts.
Source hashes cover the monitored documents. They do not prove that all new attachments or amendments were found.

## License

The software uses the [MIT License](LICENSE). The funding notices and linked documents come from their respective sources.
