# SkyLens: Aviation Safety Analyzer

**Question:** Which phases of flight and types of problems show up most often in recent NASA aviation safety reports, and is their share of reports rising?

## Data
NASA Aviation Safety Reporting System (ASRS) reports with incident dates from January to September of 2023, 2024, and 2025, exported from ASRS Database Online on December 5, 2026.

## Data quality checks
- Loaded 12,323 reports from three exports (3,465 + 4,166 + 4,692).
- Every report has a unique ID (ACN), and no report appears in more than one export.
- All three exports have identical columns. Each header ends with a trailing comma, which creates one blank column; it is named `unnamed_125` so it can be checked and removed.
- Every date is a valid year and month (YYYYMM).
- Each report's year comes from its incident date, not from the export it came in. 4 reports were moved to the year they happened.
- 6 reports fell outside January to September of the study years (4 from December, 2 from 2015) and were set aside.
- The export separates one anomaly's severity with a semicolon, the same character that separates one anomaly from the next, so `Conflict Ground Conflict; Critical` reads as two anomalies instead of one. 1,230 cells were repaired by rejoining the pair with a comma (1,229 of them in the final dataset), and the load fails if any severity is still listed on its own.
- 12 columns were empty in every report and were removed.
- ASRS anomaly tagging dropped sharply at ACN ~2,010,000 (3.3 to 2.8 labels per report, among incidents from the same months), so trends compare 2024 with 2025.
- Final dataset: 12,317 reports (2023: 3,467, 2024: 4,165, 2025: 4,685).

## Limitations
ASRS reports are voluntary, and NASA enters [fewer than 20%](https://asip.faa.gov/explore/asrs/info/business-rules) of submitted reports into the database. Counts show what was reported, not how often problems happen. This project compares each problem's share of reports per year instead of raw counts.
