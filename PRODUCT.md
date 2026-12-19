# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Data pipeline (existing): Python 3.11+ with pandas, statsmodels, scikit-learn and the Anthropic SDK, against PostgreSQL in Docker. Run with `.venv\Scripts\python`.

Public site (new): Next.js as a fully static export, hosted anywhere — no server, no database, no runtime API calls. It reads the four JSON files in `web/data/` that `src/export_site_data.py` writes.

The Streamlit app in `app/` (Home plus Report Explorer, reading PostgreSQL through `app/data.py`) was the stepping stone and is being replaced by the Next.js site. Do not extend it.

## Users

**Primary: hiring managers and technical reviewers** assessing the author's data, machine learning and AI-evaluation work. They arrive from a CV, a portfolio link or the GitHub repo, give the site a few minutes on a desktop browser, and are deciding whether the thinking behind it is sound. Most have no aviation background, so every aviation term has to be explained in passing without slowing a reader who already knows it.

**Secondary: the author.** He is building SkyLens to learn, and must be able to explain every line of it. Code he cannot explain is a defect, however good it looks.

A general reader curious about aviation safety should be able to follow the whole site, but when hierarchy forces a choice, the reviewer's question — "is this person rigorous?" — wins.

## Product Purpose

SkyLens takes 12,317 voluntary safety reports that pilots, controllers, mechanics and cabin crew sent to NASA's Aviation Safety Reporting System, and answers two questions: which problems show up most, and which genuinely changed between 2024 and 2025. It then asks whether a language model can turn past reports into prevention advice a crew could act on, and measures how often it fails.

Success is a reviewer finishing the site convinced that the author tests his own findings before publishing them, and can tell a real result from an artifact of how the data was recorded.

## Positioning

The mechanism is **refusing to publish a number until the data-collection process behind it has been ruled out as the cause.**

- The first comparison, 2023 vs 2025, showed procedural problems falling 74% → 53%. Sorting reports by ACN (NASA's roughly chronological report number) revealed that labels per report dropped from ~3.3 to ~2.8 in mid-2023 — NASA had changed how it tags reports. That finding was discarded, along with two others (ground incursions, track/heading deviations), and all comparisons were redone on 2024 vs 2025, which average the same labels per report (2.76 and 2.74).
- The same discipline is applied to the AI output: a second model grades every idea on three questions kept deliberately apart (supported, relevant, actionable), ten ideas were labeled independently before the judge ran as a calibration check, and the site reports that this check is weak evidence because a grader answering "yes" to everything would have scored nearly as well.
- The negative result is published and acted on: 12 of 18 similar-report ideas were judged not relevant because TF-IDF matches words rather than failure types, so the site shows similar-report ideas only where the judge rated them both supported and relevant.

A neighboring project can copy the charts. It cannot truthfully copy the discarded finding, the labeling-change check, or the published failure rate of its own AI feature.

## Operating Context

Read in a browser during a hiring review, usually on a desktop, often with the GitHub repo or README open in another tab. Skimmed first — headings, numbers and charts — then read closely in one or two places. The site must survive being judged on its first screen and still reward a reader who goes to the method. Phone reading happens and must work, but is not the main scene.

The site is static and self-contained: a reviewer never needs Docker, Postgres or an API key to see it.

## Capabilities and Constraints

**Confirmed content.** Fourteen anomaly families with plain-language meanings and how each one's share moved; the escape-slide finding by month and by year; every graded AI prevention idea with its verdicts; dataset size, study window, classifier scores against a baseline, and which models did which job.

**Hard constraints.**
- No live model calls, ever. Only stored answers that have already been judged. AI text changes between runs, so a fresh call would make the site unreproducible.
- No number may be computed in the site. Every figure comes from `web/data/*.json`, which is derived from `results/` and the database, so the site cannot drift from the analysis.
- Static export only: no server, no database, no secrets in the client.
- `data/raw/` is never edited, and is not committed (anyone can re-download it from NASA).
- Every AI-written sentence is labeled as AI-written and cites the ACNs it came from.

**Terminology that must be defined on first use:** ACN (NASA's report number), anomaly family, primary problem, ASRS, narrative vs synopsis, and why the synopsis is excluded from the classifier (analysts write it after classifying, so it leaks the answer).

**Honest limits to state, not hide.** Reports are voluntary and NASA enters fewer than 20% of submissions, so counts show what was reported, not how often problems happen; results describe a change between two years, not a trend; the Procedural family is shown but not compared; primary problem is "Ambiguous" in 9.3% of reports; the escape-slide count is a keyword match.

**Open decisions.** Whether `app/` is deleted or left in place once the Next.js site ships. Whether the site keeps the Streamlit Report Explorer's per-report browsing at all, given the static constraint.

## Brand Commitments

- Name: **SkyLens**. Tagline in use: "Aviation Safety Analyzer".
- Voice: plain words and short sentences. Explain before showing numbers. Every number with its total ("79 of 4,685 reports", not "1.69%"). Plain problem names first, NASA's label second.
- **Never imply NASA affiliation.** Every page carries: "Independent project, not affiliated with NASA. Data from NASA ASRS." No NASA logo or branding.
- Repository: https://github.com/rodriseer/aviation-safety-analyzer
- An approved visual direction already exists in `skylens-mockup.html` and is recorded in `DESIGN.md`. New work preserves it.

## Evidence on Hand

- `README.md` — the findings in their final wording; the site quotes it rather than restating it.
- `web/data/` — `families.json`, `escape_slides.json`, `ai_check.json`, `site_summary.json`, written by `src/export_site_data.py`.
- `results/` — anomaly family shares, classifier metrics, prevention ideas with judge verdicts, the human review sample.
- `charts/` — five rendered PNG charts (family shares, escape slides by month, coding-change check, confusion matrix).
- `reference/` — `anomaly_families.csv`, `family_plain_language.csv`.
- `skylens-mockup.html` — the approved comp for the main screen.

**Absent, and not to be invented:** testimonials, user counts, press, case studies, pricing, awards, team, or any claim that the project has been used operationally. There are no photographs of aircraft, crews or incidents, and none may be implied as real.

## Product Principles

1. **A finding is not published until its measurement has been cleared.** Show the check, including the finding it killed.
2. **The reader gets the total with every number**, and the limitation next to every claim.
3. **AI output is evidence to be graded, not an answer to be trusted.** Show how often it was wrong and what that changed.
4. **Explain the domain in passing.** No aviation knowledge is assumed, and no reader who has it is condescended to.
5. **Nothing ships that the author cannot explain line by line.**

## Accessibility & Inclusion

No formal standard has been adopted. The real requirement is that a reviewer skimming on an unfamiliar machine never misses a number: text contrast at least 4.5:1, real buttons and links, 44px touch targets, full function at 390px wide, and a text alternative for every chart, since several findings exist only as charts. These rules are already stated in `DESIGN.md`.
