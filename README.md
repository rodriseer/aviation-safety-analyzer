# AVERTIQ: Aviation Safety Analyzer

Live site: https://avertiq-eight.vercel.app/

**AVERTIQ reads 12,317 voluntary safety reports that pilots, controllers, mechanics and cabin crew sent to NASA, and shows which kinds of problems genuinely changed between 2024 and 2025.**

![The AVERTIQ home page](docs/home.png)

**What it found**

1. **Most problem types held steady.** Only 2 of 14 kinds of problem changed by more than chance between 2024 and 2025.
2. **Reports mentioning escape slides rose about 14-fold**, from 5 of 4,165 reports in 2024 to 79 of 4,685 in 2025, starting in February 2025.
3. **Speed deviations rose from 2.5% to 3.8% of reports**, and were higher in 7 of the 9 months compared.

The point of the project is the check behind those numbers: a first finding was thrown away after sorting reports by NASA's report number showed the drop came from a change in how NASA tags reports, not from aviation. See [How I checked before trusting a trend](#how-i-checked-before-trusting-a-trend).

**Status:** data pipeline, analysis, text classifier, AI prevention ideas and the website are done.

**Question:** Which problems show up most in recent NASA aviation safety reports, and which changed between 2024 and 2025?

## Data
NASA Aviation Safety Reporting System (ASRS) reports with incident dates from January to September of 2023, 2024, and 2025, exported from ASRS Database Online on December 5, 2026.

## Key findings

![Share of reports in each anomaly family, 2023 to 2025](charts/anomaly_family_shares_by_year.png)

1. **Most problem types held steady.** Only 2 of 14 anomaly families changed by more than chance between 2024 and 2025 (two-proportion z-test, Bonferroni-corrected: p < 0.05/14).
2. **Reports about aircraft doors and escape slides rose about 14-fold.** Reading the cabin reports showed one topic: escape slides deploying by accident, armed doors opened from outside, girt bars left attached. It is measured three ways, all between 2024 and 2025:

   | Measurement | 2024 | 2025 | p |
   |---|---|---|---|
   | Narratives mentioning "escape slide", "girt bar" or "slide deploy" | 5 of 4,165 (0.12%) | 79 of 4,685 (1.69%) | 3.3e-14 |
   | NASA's cabin problem label "Other / Unknown" | 57 of 4,165 (1.37%) | 186 of 4,685 (3.97%) | 7.7e-14 |
   | NASA's part label "Doors and escape slides" | 56 of 1,760 (3.18%) | 190 of 2,125 (8.94%) | 2.2e-13 |

   NASA's analysts add both labels after reading the same reports, so these are three measurements of the same reports, not three independent sources. Each one was recorded separately, and all three moved together. The rise starts in February 2025 and peaks in March at 3.1% of that month's reports.
3. **Speed deviations rose from 2.5% to 3.8% of reports** (p = 0.0008) and were higher in 7 of 9 months. More of them happened near the ground (takeoff, climb, final approach) and fewer in cruise, but those groups are too small to test on their own.

![Reports mentioning escape slides by month](charts/door_slide_reports_by_month.png)

ASRS data can't tell more events from more reporting. A rise can also mean more people chose to report a topic, or NASA chose to enter more of those reports into its database.

## How I checked before trusting a trend

My first comparison, 2023 vs 2025, showed procedural problems falling from 74% to 53% of reports. Before publishing it, I sorted reports by ACN, NASA's report number, which is assigned roughly in the order reports are logged. Labels per report dropped from about 3.3 to about 2.8 in mid-2023, even among incidents from the same months. NASA had changed how it tags reports, so most of that drop was not about safety. All comparisons use 2024 vs 2025, which average the same number of labels per report (2.76 and 2.74). This check also removed two false findings: ground incursions and track/heading deviations.

![Anomaly labels per report in processing order](charts/coding_change_check.png)

## Narrative classifier

Can a model read a reporter's own words and predict the main cause NASA's analysts assign?

- **Input:** reporter-written narratives only. NASA's synopsis is left out because analysts write it after classifying the report, so it would leak the answer. ASRS redaction placeholders (zzz, xx and 65 other spellings) are removed before training.
- **Labels:** NASA's primary problem, with "Ambiguous" reports removed and the 11 categories with fewer than 50 training reports grouped as Other, for 7 categories.
- **Setup:** trained on 2024 (3,749 reports) and tested once on 2025 (4,182). Settings were chosen by 5-fold cross-validation on 2024 only.
- **Model:** TF-IDF on single words and word pairs, then logistic regression with balanced class weights (scikit-learn).

| | Always "Human Factors" | Model |
|---|---|---|
| Accuracy on 2025 | 38.6% | 67.7% |
| Macro F1 on 2025 | 0.08 | 0.52 |

![Where the classifier sent each kind of 2025 report](charts/classifier_confusion_matrix.png)

The model is reliable for Aircraft (F1 0.86), Weather (0.71) and Human Factors (0.68), and weak for Procedure (0.29) and Environment - Non Weather Related (0.23). Procedure reports are often predicted as Human Factors: analysts separate the two by judging the cause, and the reporters' words often don't. Cross-validation on 2024 predicted a macro F1 of 0.554, and 2025 gave 0.518, so the model holds up on a new year.

## Aircraft parts

Which part of the aircraft was involved? NASA records this in free-form component fields, so the 358 distinct component values in the dataset are mapped to 10 plain-language parts in [`reference/aircraft_parts.csv`](reference/aircraft_parts.csv).

Only about 45% of reports name a part at all, so each part's share is out of the reports that named one (1,760 in 2024 and 2,125 in 2025), not out of all reports. Dividing by all reports would make every part look like it fell whenever more reports arrived without a component field filled in.

Of the 10 parts, only **doors and escape slides** changed by more than chance: 56 of 1,760 reports in 2024 to 190 of 2,125 in 2025 (p = 2.2e-13, Bonferroni-corrected: p < 0.05/10). The other nine are shown without a change.

**Diagrams.** Each part on the site carries a labelled line diagram taken from the FAA's Pilot's Handbook of Aeronautical Knowledge and Aviation Maintenance Technician Handbooks, which are U.S. government works. Figures were screened for credit lines and for manufacturer artwork, and anything credited to a company was rejected; doors and escape slides has no figure because the handbooks contain none. Every figure used is recorded with its handbook, edition, page and credit line in [`reference/faa_figures.csv`](reference/faa_figures.csv).

## AI prevention ideas

Can a language model turn past reports into advice a crew could act on, without inventing it?

**The pipeline**, which every run below uses. For one report, a TF-IDF search over all 12,317 narratives finds the 5 most similar reports with a *lower* ACN, so only reports already on file can be used. A writing model is given the report plus those 5, and returns a two-sentence summary and two separate lists: what this report's own reporter said would help, and ideas drawn from the similar reports. Every idea must cite the ACNs it came from. The answer's shape is fixed by a JSON schema rather than requested in the prompt, and the code rejects any answer that fails to parse, cites no ACN, or cites an ACN it was never given. Claude Sonnet 5.5 grades every run's ideas on three questions kept deliberately apart: is it **supported** by the cited text, is it **relevant** to the report it is offered for, and is it **actionable** (does it say what to do differently, or only describe what happened?).

### The pilot: 10 reports, Claude Haiku

**Results** for 10 reports from 2025, giving 30 ideas written by Claude Haiku 5.5:

| Judge's verdict | Reporter's own suggestions (12) | From similar reports (18) |
|---|---|---|
| Supported by the cited text | 10 | 13 |
| Partly supported | 2 | 4 |
| Not supported | 0 | 1 |
| Relevant to the report | 11 | 6 |
| Actionable | 10 | 15 |

**Spot check.** Ten of the thirty ideas were drawn at random (fixed seed) and graded separately from the judge — labeled by Claude Opus 5.5 in a separate chat session and reviewed by me, and recorded before the judge ran: supported 9/10, relevant 8/10, actionable 9/10. This is weak evidence. Most labels in the sample were "yes", so a grader that answered "yes" to everything would have scored 80%, 90% and 90% on the same rows — the judge does not clearly beat that. The sample is a check for a badly miscalibrated grader, not a measurement of how good this one is.

**The finding.** The reporter's own suggestions are reliable: 10 of 12 are both supported and relevant. Ideas from similar reports often miss, and 12 of 18 were judged not relevant. The reason is the search: TF-IDF matches words, not failure types. One idea about rushed mechanics was retrieved for a different hazard because both reports said "crew chief". Citation checking cannot catch this, because the ideas cite real reports that really were in the prompt and simply describe a different kind of event.

Only **4 of the 18** similar-report ideas were judged both supported and relevant. The website shows similar-report ideas only when the judge rated them both, alongside the reporter's own suggestions.

### Does a bigger model help?

The same 10 reports were run again with Claude Opus 5.5 in place of Claude Haiku 5.5, and graded by the same judge on the same rule (supported and relevant):

| Model that wrote the ideas | Ideas | Passed | Pass rate |
|---|---|---|---|
| Claude Haiku 5.5 | 30 | 14 | 46.7% |
| Claude Opus 5.5 | 53 | 25 | 47.2% |

The pass rates came out about the same, so there is no sign in these 10 reports that the bigger model is more accurate. It wrote more ideas, so it found almost twice as many usable ones.

### The run the site shows: 70 reports, Claude Opus

**Claude Opus 5.5** wrote **428** ideas for **70** reports — the five reports behind each of the 14 problem types. **Claude Sonnet 5.5** graded every one on the same three questions, and the site shows the **255** that it judged both supported and relevant:

| Where the idea came from | Ideas | Shown | Hidden |
|---|---|---|---|
| The report's own reporter | 98 | 84 (85.7%) | 14 |
| Similar earlier reports | 330 | 171 (51.8%) | 159 |
| **Total** | **428** | **255** | **173** |

Of the 255 shown, **237 say what to do** and **18 name a cause** without one; the site lists the two separately. Ideas drawn from similar reports fail far more often for the reason the pilot found: the search matches words, not kinds of failure.

## Website

The site explains the 14 problem types, the escape slide finding, the 10 aircraft parts with their FAA diagrams, how the AI output is checked, and the method behind all of it. Design rules are in [DESIGN.md](DESIGN.md); who it is for and why is in [PRODUCT.md](PRODUCT.md).

It is a **static Next.js export** — no server, no database, no runtime API calls. Every number on it is read from the JSON files in `web/data/`, so the site cannot drift from the analysis.

Run it locally:

```
cd web
npm install
npm run dev
```

Refresh its data after re-running the analysis, then commit what changed:

```
python src/export_site_data.py
git add web/data
```

The FAA diagrams are exported separately and only need rebuilding if a figure changes. That script needs `pymupdf` and the handbook PDFs in `design/source/faa/`, which are not committed:

```
python src/export_faa_figures.py design/source/faa web/public/images/faa
```

## Known issues

- One flight phase value, `Other VFR Arrival (45Âº Entry)`, is double-encoded in NASA's export: a degree sign stored as UTF-8 and read back as Latin-1. It is carried through as NASA wrote it rather than silently repaired. It affects 1 report, and groups under "Other" like the rest.
- October to December 2024 are not in the data. The export covers January to September of each year, so those months are a gap in the by-month charts, not zeros.

## Data quality checks
- Loaded 12,323 reports from three exports (3,465 + 4,166 + 4,692).
- Every report has a unique ID (ACN), and no report appears in more than one export.
- All three exports have identical columns. Each header ends with a trailing comma, which creates one blank column; it is named `unnamed_125` so it can be checked and removed.
- Every date is a valid year and month (YYYYMM).
- Each report's year comes from its incident date, not from the export it came in. 4 reports were moved to the year they happened.
- 6 reports fell outside January to September of the study years (4 from December, 2 from 2015) and were set aside.
- The export separates one anomaly's severity with a semicolon, the same character that separates one anomaly from the next, so `Conflict Ground Conflict; Critical` reads as two anomalies instead of one. 1,230 cells were repaired by rejoining the pair with a comma (1,229 of them in the final dataset), and the load fails if any severity is still listed on its own.
- 12 columns were empty in every report and were removed.
- NASA's anomaly tagging changed during processing: labels per report fell from about 3.3 to about 2.8 from around ACN 2,010,000 (mid-2023), among incidents from the same months, then changed much less. A smaller drift remains within 2024 (2.82 to 2.70 labels per report between its earlier and later halves, which also differ by season). Comparisons use 2024 vs 2025.
- Final dataset: 12,317 reports (2023: 3,467, 2024: 4,165, 2025: 4,685).

## Limitations
ASRS reports are voluntary, and NASA enters [fewer than 20%](https://asip.faa.gov/explore/asrs/info/business-rules) of submitted reports into the database. Counts show what was reported, not how often problems happen. This project compares each problem's share of reports per year instead of raw counts.

- Only 2024 and 2025 were tagged the same way, so results describe a change between two years, not a trend.
- The Procedural family is shown but not compared, because its share keeps drifting with NASA's tagging.
- NASA's analysts list the primary problem as "Ambiguous" in 9.3% of reports (1,151).
- The escape-slide count is a keyword match and misses events described in other words. Also matching NASA's analyst-written synopses, as well as the narratives, gives 7 reports in 2024 and 136 in 2025, the same pattern.
- Primary problem is an analyst's judgment about cause. When two causes are close, such as Procedure and Human Factors, a model that reads only the words can't reliably tell them apart.
- The AI summaries and prevention ideas change between runs, so the site shows only stored answers that have been judged, never a fresh call.

## How to run

1. In ASRS Database Online, export reports with incident dates from January to September of 2023, 2024 and 2025 as CSV. Save them as `data/raw/asrs_2023.csv`, `asrs_2024.csv` and `asrs_2025.csv`.
2. Copy `.env.example` to `.env` and choose a password.
3. Start the database: `docker compose up -d`
4. Create the environment: `python -m venv .venv`, activate it, then `pip install -r requirements.txt`
5. Load the data: `python src/load_to_postgres.py`
6. Run the analysis: `python src/analyze_anomaly_trends.py`, `python src/check_coding_change.py`, `python src/inspect_other_unknown.py`
7. Train the classifier: `python src/train_problem_classifier.py`
8. Generate and judge prevention ideas (needs `ANTHROPIC_API_KEY` in `.env`): `python src/generate_prevention_ideas.py`, `python src/make_review_sheet.py`, `python src/judge_prevention_ideas.py judge`
