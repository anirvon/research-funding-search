# Research funding search

Search the National Science Foundation (NSF) catalog and Grants.gov for U.S. research funding.
Choose your research topics and the funding pages you want to monitor.

The local HTML report shows matching opportunities, submission dates and links to the official notices.
Run the search again to see new calls, revised deadlines and changes to the pages you monitor.

## Set up and run

You need Python 3.10 or later on Linux or Ubuntu in WSL2. A live search needs internet access.
You do not need an account or an API key.

Clone this repository or download and extract the ZIP file. Open a terminal in the project folder.
On Windows, use the WSL2 distribution named `Ubuntu`.

### Install the dependencies

Run these commands once in Ubuntu.

```bash
sudo apt update && sudo apt install -y python3-venv poppler-utils
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

The launcher uses `.venv` automatically. Poppler supplies `pdftotext` to read PDF notices.

### Choose a search

On Windows, double-click `run-search.cmd` in the project folder. On Linux or in WSL, run the following command.

```bash
bash run-search.sh
```

Select **1**, **2** or **3** to start a live search. Each example has its own search terms, scoring rules and sources.

| Option | Research interests | Settings file |
| --- | --- | --- |
| **1** | Particle physics, research software and AI | [physics.json](search_config/examples/physics.json) |
| **2** | Coral biology and reef restoration in Hawaii | [hawaii-corals.json](search_config/examples/hawaii-corals.json) |
| **3** | Water resources, renewable energy and learning sciences (default) | [search.json](search_config/search.json) |

Select **4** for [your own search](#customize-a-search), **5** to enter the path to another settings file, or **0** to exit.

A live search can take several minutes. If the report does not open automatically, open `FUNDING_REPORT.html` in the project folder.

### Check the examples offline

Use `--check-config` to see the research fields, queries and source counts for each example.
This check does not contact any funding agency or create a report.

```bash
bash run-search.sh --config search_config/examples/physics.json --check-config
bash run-search.sh --config search_config/examples/hawaii-corals.json --check-config
bash run-search.sh --config search_config/search.json --check-config
```

### Run without the menu

Any command-line option skips the menu. To run the Hawaii coral search, omit `--check-config`.

```bash
bash run-search.sh --config search_config/examples/hawaii-corals.json
```

Open the report at the path printed in the terminal. Use `bash run-search.sh --help` to see all options.

## Read the first report

Start with **Search results**. The table shows the top NSF catalog match and the Grants.gov notices that meet your score limits.
The same opportunity can appear in both sources.

| What do you want to check? | Where to look |
| --- | --- |
| Which other NSF programs match my research? | Open **NSF leads**. New pages and pages with changed dates appear first. |
| What is due soon? | Open **Dates**. The examples show the next 45 days. Check each stage, including any required letter of intent. |
| What changed since the previous live search? | Open **Changes** to see new notices, revised dates and changes to monitored sources. |
| Which notices fell below the score limits? | Open **All records** to browse the full results or search the NSF catalog. |
| Did the search reach all sources? | Open **Coverage** to check how many queries completed and which pages the search reached. |

Look under **Source highlights** for excerpts from monitored pages that contain a phrase you selected.
For example, the Hawaii search monitors Hawaiʻi Sea Grant, NOAA coral reef funding and the Coral Reef Stewardship Fund.
Check these pages even if you see few matches in the results table.

### Topic scores

A higher score means a closer match to your search terms. **Title only** means the score uses only the notice title.
All three examples give double points for a title match. See [Fields and scores](search_config/README.md#fields-and-scores) for details.

A score cannot establish eligibility. Open the official notice and check the applicant requirements, amendments and deadlines.
A forecast can change. A missing deadline does not mean that the agency accepts proposals at any time.
The report shows search times in Honolulu time. Use the agency's time zone for submission deadlines.

### Reviewed opportunities

You can [record a manual review](search_config/manual_searches.md#review-each-candidate) to assess an opportunity for your team.
The report can then show ranked recommendations and flag reviews that need an update.

## Customize a search

Copy the example closest to your research. This command uses the general example and keeps an existing custom file intact.

```bash
cp -n search_config/search.json search_config/search.local.json
```

Open `search_config/search.local.json` and edit `profile.term_groups`.
The [Hawaii example](search_config/examples/hawaii-corals.json) shows how to use three types of search terms.

| Setting | Example | How the search uses it |
| --- | --- | --- |
| `keywords` | `coral reef` | Sends a query to Grants.gov and scores matches in the results. |
| `terms` | `coral bleaching` | Scores matches locally without sending another query. |
| `title_terms` | `coral monitoring` | Scores matches in titles only. |

Run `bash run-search.sh --check-config` to check your settings. Then open the menu and select **4**.
Option **3** still runs the original general example.
When you use command-line options without `--config`, a new search uses `search_config/search.local.json` if it exists. Otherwise it uses `search_config/search.json`.

The [configuration guide](search_config/README.md) explains how to add research fields, select agencies, adjust scores, monitor pages and keep several searches.

## Search history

Open `reports/index.html` for past reports. The first live search provides the baseline for later comparisons.
Each run saves its settings, source documents and results in `data/runs/`. The source documents account for most of the disk space.

You can read `FUNDING_REPORT.html` on its own. Links to other local files need the project folder.

### Replay a search offline

Replace `RUN_DIRECTORY` with the name of a folder in `data/runs/`.

```bash
bash run-search.sh --offline-from data/runs/RUN_DIRECTORY
```

A replay creates a separate report from the saved results. It leaves the latest live report unchanged.
To rebuild all reports from saved data, run `bash run-search.sh --rebuild-reports`.

## NSF coverage

Each example checks posted and forecast NSF notices on Grants.gov, the NSF sitemap and the NSF feeds for new funding and upcoming dates.
It also checks NSF program pages and Dear Colleague Letters.

Each live search requests the catalog pages again. It also checks a [reference list](search_config/nsf_browser_baseline.json)
of 376 titles and URLs from the [NSF funding search](https://www.nsf.gov/funding/opportunities) on November 6, 2026.
A search can miss a new attachment or amendment. Check the linked solicitation before you apply.

## Troubleshooting

If a source fails, read **Checks that need attention** near the top of the report. You can still review results from the sources that responded.

| Exit code | Meaning |
| --- | --- |
| `0` | The command completed. A settings check does not create a report. |
| `1` | The search could not complete. Check the error message, your settings and the installation. |
| `2` | If the terminal shows a report path, check the warnings in the report. If it shows command usage, check the arguments. |

An offline replay returns code `2` because it cannot verify current information.

## License

The software uses the [MIT License](LICENSE). The funding notices and linked documents come from their respective sources.
