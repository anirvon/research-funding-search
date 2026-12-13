# Configure your funding search

You can change the topics, agency searches, scores, report limits and monitored pages in **one JSON file**.

## Compare the examples

| Example | What to look at |
| --- | --- |
| [Particle physics, software and AI](examples/physics.json) | Combines agency queries with independent keyword queries. The scoring rules give extra weight to scientific software and physics. See how title exemptions affect the hardware penalty. |
| [Hawaii coral research](examples/hawaii-corals.json) | Uses field keywords for both queries and scores. A Hawaii match adds points. A nationwide coral opportunity can still qualify. |
| [General search](search.json) | The default uses three fields, a travel penalty and one monitored page. Start here for a short file. |

The [project README](../README.md#set-up-and-run) gives a command for each example. Use `--check-config` to preview the queries offline.
The examples all use the NSF catalog. The list of monitored pages is separate from the Grants.gov queries.

### How the Hawaii example works

The search requests NSF and NOAA records and looks for coral, coral reef, coral restoration, Hawaii and reef resilience.
The broad query for `coral` retrieves candidates. The scoring rules use more specific phrases so a place name such as Coral Gables alone gets no points.
The local terms include Hawaiian place names and several spellings of Hawaiʻi.
The marine research group also checks for marine ecology and the Ocean Sciences Program. These matches identify broader research programs.
Read the solicitation to check whether it covers your coral project.

With a title multiplier of 2, “Coral reef restoration in Hawaiʻi” scores 22 points. Coral research gives 16 and Hawaii gives 6.
“Coral reef restoration” alone scores 16. “Hawaiian agriculture” scores 6. A location match does not establish geographic eligibility.
Read the notice for the places where the work can take place and the organizations that can apply.

The example monitors [Hawaiʻi Sea Grant](https://seagrant.soest.hawaii.edu/research/request-for-proposals/),
[NOAA coral reef funding](https://coralreef.noaa.gov/funding/opportunities) and the
[Coral Reef Stewardship Fund](https://www.nfwf.org/programs/coral-reef-stewardship-fund).
The `highlight` for Sea Grant starts at the Island Resilience pre-proposal text. The excerpt comes from the saved page.
Open **Primary source checks** for all the pages. A change to a page does not add a reviewed recommendation.

## Set your fields of interest

Use the optional `profile.name` to identify your search in the report heading and browser tab. It has no effect on the queries or scores.

1. From the project folder, make a personal copy once. Skip this command if you already have a personal file.

   ```bash
   cp -n search_config/search.json search_config/search.local.json
   ```

2. Open `search_config/search.local.json`. Find `profile`, then `term_groups`. Replace one example with the object below.
   To add a field, put a comma after the last object and insert the new object before the closing `]`.
   Delete the examples you do not want. Update any field names in `focus_groups` and `title_exempt_groups`.
   Use double quotes. Do not add comments or a final comma.

   ```json
   {
     "name": "Coastal resilience",
     "weight": 5,
     "keywords": ["coastal resilience"],
     "terms": ["shoreline erosion", "storm surge", "sea level rise"],
     "title_terms": ["coastal adaptation"]
   }
   ```

3. Check the file before you contact any sources.

   ```bash
   bash run-search.sh --check-config
   ```

   Check the file name, fields, weights, queries, detail limit and number of monitored pages.
   This command does not use the network or create a run. It cannot confirm that an agency code or URL works.

4. Run `bash run-search.sh` or open `run-search.cmd` on Windows. Select **4** to use your personal file.
   Look at **NSF leads** and **Complete search records**. If you get too few leads, add synonyms or lower `report.lead_score`.

**What leaves your computer?** The program sends each entry in `keywords` and each entry in `queries` to Grants.gov.
It also requests the configured source URLs and the NSF catalog and feeds. Use public search words.
The program uses `terms` and `title_terms` locally. The HTML report can show field names, matched words and penalties.
Git ignores `search_config/search.local.json`, `search_config/local/` and the run folders. Check the report before you share it.

## Select a file

With no arguments, the launchers show a menu. Options **1**, **2** and **3** select the three examples above.
Option **4** uses `search_config/search.local.json`. Option **5** accepts a file path relative to the project folder or an absolute path.
For example, enter `search_config/local/field-project.json`. In WSL you can also paste a Windows path.
Select **0** to exit without a search.

With command-line options, a new search or a settings check uses the first applicable file in this table.
Each file contains a complete search. The program does not merge files.

| Priority | File | Use |
| --- | --- | --- |
| 1 | `--config PATH` | Select a file for one run. A relative path starts in the project folder when you use a launcher. |
| 2 | `search_config/search.local.json` | Save your usual search on this computer. |
| 3 | [search_config/search.json](search.json) | Run the examples for water resources, renewable energy and learning sciences. |

## Keep several personal searches

Use `search_config/search.local.json` for the search you run most often. Keep additional files in `search_config/local/`.
Git ignores both locations. Each file must contain the full set of settings.

For example, make a copy for a separate field project.

```bash
mkdir -p search_config/local
cp -n search_config/examples/hawaii-corals.json search_config/local/field-project.json
```

Edit `search_config/local/field-project.json` in this order.

1. Set the field names, public keywords, local terms and weights in `profile.term_groups`.
2. Update any references to the field names in `focus_groups` and `title_exempt_groups`. Review the scoring rules and penalties.
3. Set the agency queries and the prefix filter. Check the page and detail limits in `grants`.
4. Select the score thresholds and time windows in `report`. Replace the monitored pages in `sources` with sources for this project.
5. Preview your settings. Review the outgoing queries. Remove `--check-config` when you are ready for a live search.

```bash
bash run-search.sh --config search_config/local/field-project.json --check-config
```

Each live search replaces `FUNDING_REPORT.html`. Open `reports/index.html` to compare saved runs.
A live search compares results with the previous live run, even if you select another file.
A change of topic can explain why notices appear or disappear. Check the saved `search_config.json` in each run before comparing the results.

## Fields and scores

Each object in `profile.term_groups` defines one field. Use at least one field and at least one search word or phrase in each field.

| Field option | Effect |
| --- | --- |
| `name` | A unique label for the report and for references from other options. The label alone does not start a query. |
| `weight` | Positive integer points for a body match. Increase this value to give one field more importance. |
| `keywords` | Each string starts a separate Grants.gov keyword search. It also counts in the title and body. Use `[]` for local scoring only. |
| `terms` | Additional words and phrases to match in the title or body. These do not start queries. |
| `title_terms` | Additional terms to match only in the title. Use this for broad words that occur often in the body. |

The match ignores case and uses whole words or phrases. A singular form does not automatically match its plural.
A repeated term counts each time it occurs. A field gives points once per notice. A title match takes precedence over a body match.
Scores from different fields add up.

With the example above and the default rules, **Coastal adaptation research** scores 10 points for its title (5 × 2).
Two mentions of “storm surge” in the body give 5 points if the title has no match. A single mention gives 0.
New leads and leads with changed dates come first. The score sets the order within each group. A manual review determines the recommendation rank.

### profile.scoring

| Option | Example value | Effect |
| --- | --- | --- |
| `title_multiplier` | 2 | Multiply the field weight by this positive integer for a title match. |
| `min_body_hits` | 2 | Require this many occurrences within one field to award body points. Set 1 to count a single mention. |
| `focus_groups` | `[]` | List exact field names. Body matches in these fields can prevent a body penalty. This does not increase their scores. |
| `score_until` | Three headings | Stop at the earliest qualifying heading in the body. The first occurrence of a heading must start after character 200. The match uses the exact case. Use `[]` to score the full text. |
| `ignore_phrases` | One standard phrase | Remove these phrases from the title and body before the match. The match ignores case. Use this to exclude standard text. |

If you omit the scoring rules, one hit gives the field weight. If you omit either numeric rule, its value is 1.
The optional `note` field in a scoring rule or penalty is for your own explanation. It has no effect on the score.

### profile.penalties

A penalty lowers the score. It does not remove a notice. Use `[]` to disable all penalties.
The example subtracts 4 points for a travel award. Each penalty applies at most once per notice.

| Option | Effect |
| --- | --- |
| `name` | Label for the penalty in the report. |
| `weight` | Negative integer to add to the score. |
| `title_terms` | A match in the title triggers the penalty unless an exemption applies. |
| `title_exempt_groups` | Exact field names. A title match for one of these fields cancels only the title trigger. |
| `body_terms` | Count these words or phrases in the body. The count must exceed the total number of body hits in the focus groups. |
| `min_body_hits` | Minimum number of body hits for this penalty. The travel example uses 3. If omitted, the value is 1. |

For example, put `"Water resources"` in `focus_groups` to protect notices with many water terms.
If you rename a field, also update its name in `focus_groups` and `title_exempt_groups`.

## Grants.gov searches

The program sends the entries in `queries` first. Use an agency code, a keyword, or both in each entry. It adds one query for each distinct field keyword.
The program combines the results by notice ID before it filters agencies and selects the records for full details.

| Option | Example value | Effect |
| --- | --- | --- |
| `queries[].agencies` | Separate NSF and PAMS-SC queries | Request an agency code. Use a vertical bar to combine codes in one query, as in `"NASA\|NASA-HQ"`. |
| `queries[].keyword` | None in the short example | Make an extra keyword request without adding a scoring term. A query can include both an agency and a keyword. |
| `profile.agency_prefixes` | `[]` | Keep all agencies returned by the queries. For example, `["NSF", "DOE"]` keeps codes that start with NSF or DOE. The match uses the exact case. This filter does not request more agencies. |
| `grants.statuses` | `"posted\|forecasted"` | Set the status string sent with each query. Use `"posted"` for posted notices only. |
| `grants.rows` | 100 | Number of records requested per page. The search controls the page offset. |
| `grants.max_pages` | 30 | Maximum pages per query. If the search cannot read all pages within this limit, it reports incomplete coverage for that query. |
| `grants.max_details` | 60 | Number of additional notices to select by title score. All retained NSF notices and manually reviewed Grants.gov IDs are separate. Set 0 to request only those required records. |

Keep the separate `{"agencies": "NSF"}` query and allow NSF in the prefix filter. Include both posted and forecast notices. A narrower search gives an incomplete NSF status.
The program checks the NSF catalog, sitemap and feeds even if you change the agency queries.
A Grants.gov notice without full details receives only a title score. With details, the program also scores the description and eligibility text.

## Report options

| Option | Example value | Effect |
| --- | --- | --- |
| `report.lead_score` | 10 | Minimum score for NSF matches in the overview. New NSF pages and pages with changed dates can still enter the lead list below this score. |
| `report.visible_leads` | 20 | Number of rows to show before the expandable list in the first overview and the NSF lead section. |
| `report.deadline_days` | 45 | Show dates from today through this many days ahead for ranked calls, support grants and calls that need a new review. Use 0 for today only. |
| `report.review_days` | 35 | Maximum age of a manual review or applicant check. An older review needs an update. A changed or unavailable source can also cause an alert. |
| `report.min_score` | 1 | Minimum score for other agency matches in the first report summary and Markdown report. The full HTML records and `candidates.json` retain all selected notices. |

## Monitored sources

Set `watch_sources` to `true` to check the pages in `sources`. Use `false` to skip the checks and mark coverage as partial.
These checks track page changes. They do not add keyword queries. The short example checks one NSF policy page.

| Source option | Effect |
| --- | --- |
| `id` | Unique name for the saved files and change history. Use letters, digits, underscores and hyphens. Keep the ID when you track the same source. |
| `url` | Public HTTP or HTTPS address to check. |
| `label` | Optional display name for the source link. The source ID stays the same. |
| `highlight` | Optional phrase that starts a short excerpt in the first overview. The report uses the saved text for that run. A missing phrase omits the excerpt. |
| `expected_text` | Optional phrase that must occur in the extracted text. Case does not matter. |
| `min_chars` | Minimum length of the readable text. The default is 250 characters. |
| `format` | Use `"docx"` for a Word document. Omit this key for HTML or PDF. PDF text extraction uses `pdftotext`. |
| `windows_fallback` | Set `true` to try Windows PowerShell if the Python request fails in WSL. The default is `false`. |

## Overrides and saved runs

- `--max-details N` and `--no-watch` override the selected file for one run. You can use these options with `--check-config`.
- `--as-of YYYY-MM-DD` sets the review date for a run. The current live report also checks the actual date in Honolulu.
- Each run saves the effective settings in `data/runs/RUN_DIRECTORY/search_config.json`. A new search uses the current file. An offline replay keeps the saved scores and settings.
- Use `--offline-from data/runs/RUN_DIRECTORY` for a replay or `--rebuild-reports` to regenerate reports. Do not supply new search settings with either command.
- The search stores the NSF reference separately. Team information, manual reviews and evidence also stay separate. See the [manual review procedure](manual_searches.md).
