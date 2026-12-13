# Search and review procedure

Set your fields and sources in the [search configuration](README.md). Run the search when you need it. Check each selected call again before its deadline.

## Run the saved search

Run this command in the project folder in WSL Ubuntu. Select the settings file from the menu.

```bash
./run-search.sh
```

The script returns code 0 if all configured API searches and page checks complete. It returns code 2 if coverage is partial.
Read the errors even if useful results were saved. A source can block scripted requests while the browser can still read it.

Open `FUNDING_REPORT.html` for the latest live run. Use `reports/index.html` for older runs. Each run keeps its own report, API responses, page snapshots, and change record.
An offline replay does not change `data/latest.json` and does not update any source verification date.

## Review each candidate

Use a private working copy for personal notes and team information. Git tracks the example files `search_config/team.json`,
`data/team_fit.json` and `data/opportunities.json`. Do not publish your completed copies.

1. Open the official notice. Record its number, amendment, and download date.
2. Determine whether the source is a grant, contract, prize, forecast, information request, or resource allocation.
3. Check the full deadline and every required earlier stage. Record the agency time zone.
4. Record the first-stage length and the full narrative length separately. Count covers, references, and attachments as directed.
5. Check applicant type, company ownership, PI employment, citizenship, and the work location of each team member.
6. Check permission to use data and facilities. If a call requires a partner that your project excludes, set `excluded_partner_required` to `true`.
7. Check research fit. State a concrete question and expected result.
   If hardware development is outside your scope, put calls that require it in the hardware group in search_config/report_rankings.json.
8. Check for overlap with other applications and awards.
   Compare the expertise that the call needs with search_config/team.json. Record the rating, the coverage, the gaps,
   and the team facts to confirm in data/team_fit.json.
9. Add a reviewed entry to `data/opportunities.json`. Update `verified_on` only after these checks.
10. Write a new dated review in `reports/`. Preserve the old report.

The Grants.gov closing date can be an end date for a whole program. It can also be a placeholder.
NASA's NSPIRES umbrella page can say closed while a new mission cycle is announced in an amendment for submission through ARK/RPS.
Check the document and the actual submission route.

## Manual sources

| Source | Check |
|---|---|
| [NSF funding](https://www.nsf.gov/funding/opportunities) | EAGER and Planning notices, AI Datasets, PESOSE, scientific computing, physics, data infrastructure |
| [NSF PAPPG](https://www.nsf.gov/policies/pappg) | New editions and supplements. Do not keep using 24-1 automatically. |
| [DOE Office of Science](https://science.osti.gov/grants/FOAs/Open) | Open Call, ASCR, HENP, AI methods, scientific software, Genesis |
| [DOE eXCHANGE](https://exchange.energy.gov/) | ARPA-E and applied energy concept-paper calls. The old ARPA-E eXCHANGE has moved. |
| [NASA NSPIRES](https://nspires.nasaprs.com/external/solicitations/solicitations!init.do) | Open and future solicitations, ROSES tables, amendments, mission cycles, data-analysis calls |
| [NASA ROSES](https://science.nasa.gov/researchers/solicitations/roses-2025/) | Follow the current year's replacement when published |
| [DARPA opportunities](https://www.darpa.mil/research/opportunities) | Program BAAs, office-wide BAAs, Disruptioneering, current abstract templates |
| [SAM.gov opportunities](https://sam.gov/opportunities) | Contract-only notices that Grants.gov can miss. Search the exact agency and topic. No login or credentials are stored by this project. |
| [ONR](https://www.onr.navy.mil/work-with-us/funding-opportunities) | Replacement Long Range BAA and topic-specific white papers |
| [AFOSR](https://www.afrl.af.mil/AFOSR/) | Current Research Interests BAA and program-officer instructions |
| [SBIR topics](https://www.sbir.gov/topics) | New Phase I topics at NSF, DOE, NASA, defense agencies, NOAA, and NIST. Verify at the issuing agency. |
| [DSIP](https://www.dodsbirsttr.mil/submissions/login) | Defense SBIR release dates, topic attachments, and questions |
| [DIU](https://www.diu.mil/work-with-us/open-solicitations) | Only matched open commercial-solution topics |
| [NOAA CPO](https://cpo.noaa.gov/funding-opportunities/) | AI/ML, Earth-system prediction, scientific datasets, remote sensing |
| [HTDC](https://www.htdc.org/funding/hsbir-grants/) | Phase 0, Phase I match, local company conditions, receipts, and state deadlines |
| [HIePRO](https://hiepro.ehawaii.gov/welcome.html) | State contracts for data, software, AI, and remote sensing |
| [Hawaiʻi procurement notices](https://hands.ehawaii.gov/hands/) | Wider state notices and agency solicitations |

These example portal queries use the [physics preset](examples/physics.json). Replace them with your own terms.

- `scientific machine learning`, `AI for science`, `scientific discovery`, `physics informed`
- `dataset`, `data readiness`, `metadata`, `scientific software`, `open source`, `open science`, `big data`
- `uncertainty quantification`, `inverse problems`, `reproducibility`, `validation`
- `Fermi`, `Swift`, `cosmic rays`, `particle physics`, `nuclear physics`
- `white paper`, `concept paper`, `abstract`, `planning`, `Phase I`
- `Hawaii artificial intelligence`, `Hawaii scientific data`, `Pacific remote sensing`

Use exact agency domains when a general search returns vendor summaries. A vendor summary can identify a lead, but cannot settle eligibility.
Read new attachments even when the main page is unchanged. Static page hashes are change alerts, not a complete amendment monitor.

## Current gaps

The automated search does not cover all SAM.gov contracts, all state procurement results, or every linked attachment.
It does not log in to submission portals, send messages, register a company, or submit a proposal.
Complete the manual steps before calling a refresh a full reviewed search.

The generic website filters can miss new terminology. Inspect all saved hits when the target agencies change their names or program structure.
Set the queries and source checks in your search file. You do not need to change the Python code.

NSF is the primary source. The automatic catalog check uses the public sitemap, both NSF feeds, and the saved browser-export reference.
The script does not need browser verification. Review the NSF coverage record and any failed pages in the latest report.

## Applicant category review

Read the notice's applicant clause and the applicable agency-wide rules. Record the source, section, date, and finding.
Record the findings for the organization and the U.S. LLC separately. Use the keys `organization` and `llc` in the eligibility record.
Use restricted when a stated ownership, size, or state-company test applies. State that test.
Keep company eligibility separate from PI employment, citizenship, research fit, and the open entry stage.
Do not use a blanket team-confirmation label when the applicant category is explicit.
Record user-provided company facts as user statements. Do not present planned SAM registration as complete.
Keep company records private. State which facts can change the result.
Keep manual_source_checks.json for dated checks after a saved search. Never use an older manual check to replace a newer failed live check.
Read the Phase 0 form for first-time SBIR applicant and reimbursement conditions; it is distinct from the Phase I match.

## Fresh source collection and report content

The normal launcher always performs live requests, including every NSF catalog page. Saved data is used only for change comparisons and explicit replays.
Keep the reviewed science notes and eligibility findings separate from the live source check date.
For each recommendation, state the scientific goal, expected research approach or result, and expertise needed.
Distinguish the agency's stated scope from a possible project for this team. Expertise advice is a review assessment unless the notice requires it.
Use a plain layout with consistent sections. Keep audit notes and general explanations out of the main report introduction.
