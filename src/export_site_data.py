"""Write the JSON the Next.js site reads, from results already on disk.

Four files land in web/data/:

  families.json       one entry per anomaly family: how its share moved, what
                      the family means in plain English, and the five reports
                      picked for it with the ideas the judge let through
  escape_slides.json  the keyword counts behind the escape slide finding, by
                      month and by year, with its five reports
  ai_check.json       every graded idea's verdicts, what they add up to, and
                      the two models compared on the same ten reports
  site_summary.json   the size of the data, the study window, the classifier
                      against its baseline, and which models did the work

Nothing is computed here that another script already computes. The shares come
from the trends table, the escape slide matching from inspect_other_unknown,
the strict rule from the judge, and the file names from the dataset table, so
a number on the site cannot drift away from the number in the results folder.

Reads the database and results/; writes only to web/data/.
"""

import csv
import json
from pathlib import Path

import pandas as pd
from sqlalchemy import text

from clean_asrs import STUDY_MONTHS, STUDY_YEARS
from generate_prevention_ideas import DATASETS, RESULTS_FOLDER

# The escape slide question belongs to inspect_other_unknown, so the matching,
# the monthly table and the two compared years all come from there. fetch_reports
# is renamed on the way in: find_similar_reports has a different function of the
# same name, and the two are easy to confuse.
from inspect_other_unknown import (
    COMPARISON_YEARS,
    DOOR_SLIDE_PHRASES,
    add_door_slide_flag,
    build_door_slide_month_table,
    fetch_reports as fetch_reports_for_slide_check,
)
from judge_prevention_ideas import MODEL as JUDGE_MODEL
from judge_prevention_ideas import is_strictly_good, paths_for
from load_to_postgres import REPORTS_TABLE_NAME, make_database_engine

PROJECT_FOLDER = Path(__file__).resolve().parent.parent
WEB_DATA_FOLDER = PROJECT_FOLDER / "web" / "data"
PLAIN_LANGUAGE_FILE = PROJECT_FOLDER / "reference" / "family_plain_language.csv"
FAMILY_SHARES_FILE = RESULTS_FOLDER / "anomaly_family_shares_by_year.csv"
CLASSIFIER_METRICS_FILE = RESULTS_FOLDER / "classifier_metrics.json"

# Which run supplies which part of the site. The ten-report runs are the two
# models asked the same questions; the by-family run is the main study.
FAMILY_DATASET = "by-family"
LATER_MODEL_DATASET = "sample-opus"
EARLIER_MODEL_DATASET = "sample"

# The group name generate_prevention_ideas gives the five reports it drew for
# the escape slide question.
ESCAPE_SLIDE_GROUP = "escape slide"

# Every family must appear in all three places, or some page would be built
# from a family one of them has never heard of.
EXPECTED_FAMILY_COUNT = 14

# What the review sheet's short list names are called on the site. "similar"
# is too terse to read as a source on a page.
SOURCE_LABELS = {"reporter": "reporter", "similar": "similar report"}

# Percentages are rounded for the site; p values and the classifier's scores
# are not, because rounding 5.6e-07 to two decimals would print it as 0.
SHARE_DECIMALS = 2


def check_share(value, description):
    """Refuse a percentage that cannot be one, naming where it came from."""
    if value is None or pd.isna(value):
        return  # A month outside the export has no share, which is not a bad one.
    if not 0 <= value <= 100:
        raise ValueError(
            f"{description} is {value}, which is not a percentage between 0 "
            "and 100. The results file it came from is wrong, so nothing was "
            "exported."
        )


def round_share(value):
    """Round a percentage for the site, keeping a missing one missing."""
    if value is None or pd.isna(value):
        return None
    return round(float(value), SHARE_DECIMALS)


def load_plain_language():
    """Read the plain English name and meaning written for each family."""
    if not PLAIN_LANGUAGE_FILE.exists():
        raise ValueError(f"{PLAIN_LANGUAGE_FILE} does not exist.")
    with open(PLAIN_LANGUAGE_FILE, encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    return {
        row["family"]: {"plain_name": row["plain_name"], "means": row["means"]}
        for row in rows
    }


def load_family_shares():
    """Read each family's two compared years out of the trends table."""
    if not FAMILY_SHARES_FILE.exists():
        raise ValueError(
            f"{FAMILY_SHARES_FILE} does not exist. Run analyze_anomaly_trends.py first."
        )
    table = pd.read_csv(FAMILY_SHARES_FILE)

    shares = {}
    for row in table.to_dict("records"):
        family = row["anomaly_family"]
        entry = {}
        for year in COMPARISON_YEARS:
            for column in (f"share_{year}", f"ci_low_{year}", f"ci_high_{year}"):
                check_share(row[column], f"{column} of {family}")
                entry[column] = round_share(row[column])
        entry["change_points"] = round_share(row["change_points"])
        # Not rounded: see SHARE_DECIMALS.
        entry["p_value"] = float(row["p_value"])
        entry["significant"] = bool(row["significant"])
        entry["coding_sensitive"] = bool(row["coding_sensitive"])
        shares[family] = entry
    return shares


def load_ideas_run(dataset):
    """Read what the generator wrote for one run."""
    ideas_file = RESULTS_FOLDER / DATASETS[dataset]["ideas"]
    if not ideas_file.exists():
        raise ValueError(
            f"{ideas_file} does not exist. Run "
            f"'python src/generate_prevention_ideas.py' for {dataset} first."
        )
    return json.loads(ideas_file.read_text(encoding="utf-8"))


def parse_cited_acns(cited, row_number, judged_file):
    """Turn a row's "1,977,439; 1,994,996" into [1977439, 1994996].

    The site links each idea to the reports it came from, so an ACN that is
    not a number would become a dead link. It stops the export instead.
    """
    acns = []
    for piece in str(cited).split(";"):
        cleaned = piece.strip().replace(",", "")
        if not cleaned:
            continue
        if not cleaned.isdigit():
            raise ValueError(
                f"row {row_number} of {judged_file} cites {piece.strip()!r}, "
                "which is not a number. Every cited ACN has to be one."
            )
        acns.append(int(cleaned))
    return acns


def load_judged_ideas(dataset):
    """Read one run's graded ideas, in order and grouped by the report each is for."""
    judged_file = paths_for(dataset)["judged"]
    if not judged_file.exists():
        raise ValueError(
            f"{judged_file} does not exist. Run "
            f"'python src/judge_prevention_ideas.py judge {dataset}' first."
        )
    with open(judged_file, encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))

    by_acn = {}
    for row in rows:
        row["cited_acn_numbers"] = parse_cited_acns(
            row["cited_acns"], row["row_number"], judged_file
        )
        by_acn.setdefault(int(row["query_acn"]), []).append(row)
    return rows, by_acn


def idea_entry(row):
    """One idea as a page shows it: the text, where it came from, what it cites."""
    return {
        "idea": row["idea"],
        "source": SOURCE_LABELS[row["list"]],
        "cited_acns": row["cited_acn_numbers"],
    }


def split_ideas(rows):
    """Split one report's graded ideas into fixes, causes and a hidden count.

    fixes and causes are the two halves of the judge's own strict rule, split
    by whether the idea says what to do differently: a fix does, a cause only
    names what went wrong. Everything the judge did not pass is counted but
    not shown, so a page can say how much was held back without printing it.
    """
    fixes = []
    causes = []
    hidden = 0
    for row in rows:
        if not is_strictly_good(row):
            hidden += 1
        elif row.get("actionable") == "yes":
            fixes.append(idea_entry(row))
        else:
            causes.append(idea_entry(row))
    return {"fixes": fixes, "causes": causes, "hidden": hidden}


def report_entry(record, ideas_by_acn):
    """One picked report: what happened, and what the judge let through for it."""
    answer = record.get("answer") or {}
    entry = {
        "acn": int(record["acn"]),
        "incident_date": record["incident_date"],
        "summary": answer.get("summary", ""),
    }
    # A report whose ideas were all rejected, or that produced none at all,
    # still belongs on the page: empty lists are part of the picture.
    entry.update(split_ideas(ideas_by_acn.get(int(record["acn"]), [])))
    return entry


def check_family_lists(shares, plain_language):
    """Refuse to export unless both reference files name the same 14 families.

    These two are the authoritative lists: the trends table says how each
    family moved, the plain-language file says what it means. Counting to 14
    is not enough on its own, because a family misspelled in one of them would
    still count and would then be exported with the other's numbers missing.
    """
    sources = {
        FAMILY_SHARES_FILE.name: set(shares),
        PLAIN_LANGUAGE_FILE.name: set(plain_language),
    }
    for name, families in sources.items():
        if len(families) != EXPECTED_FAMILY_COUNT:
            raise ValueError(
                f"{name} names {len(families)} families, not "
                f"{EXPECTED_FAMILY_COUNT}: {sorted(families)}"
            )

    # Reported as what each file is MISSING rather than what it has extra, so
    # the message points at the file to fix.
    every_family = set.union(*sources.values())
    missing = {
        name: sorted(every_family - families)
        for name, families in sources.items()
        if every_family - families
    }
    if missing:
        raise ValueError(
            "the two reference files do not name the same families, so they "
            f"cannot be joined. Missing: {missing}"
        )


def build_families(run, ideas_by_acn, shares, plain_language):
    """Build one entry per family: its trend, its meaning, and its five reports."""
    check_family_lists(shares, plain_language)

    records_by_family = {}
    for record in run["reports"]:
        records_by_family.setdefault(record["family"], []).append(record)

    # Checked against the reference list rather than against the run's own
    # families, so a family the run never reached is reported as having no
    # reports instead of quietly disappearing from the site.
    unknown = sorted(set(records_by_family) - set(plain_language))
    if unknown:
        raise ValueError(
            f"{DATASETS[FAMILY_DATASET]['ideas']} picked reports for families "
            f"that {PLAIN_LANGUAGE_FILE.name} has never heard of: {unknown}"
        )

    families = []
    for family in sorted(plain_language):
        records = records_by_family.get(family, [])
        if not records:
            raise ValueError(
                f"no reports were picked for {family!r} in "
                f"{DATASETS[FAMILY_DATASET]['ideas']}, so the site would have "
                "an empty page for it."
            )
        families.append(
            {
                "family": family,
                "plain_name": plain_language[family]["plain_name"],
                "means": plain_language[family]["means"],
                **shares[family],
                "reports": [report_entry(record, ideas_by_acn) for record in records],
            }
        )
    return families


def build_escape_slides(run, ideas_by_acn):
    """Build the monthly counts, the yearly totals, and the five reports."""
    reports = add_door_slide_flag(fetch_reports_for_slide_check())
    month_table = build_door_slide_month_table(reports)

    months = []
    for row in month_table.itertuples():
        check_share(row.share, f"the share for {row.year}-{row.month:02d}")
        months.append(
            {
                "year": int(row.year),
                "month": int(row.month),
                "reports": int(row.reports),
                "mentions": int(row.mentions),
                # A month outside the export has no share. json.dump would
                # write that as a bare NaN, which no JSON reader accepts, so
                # the gap is carried as null instead.
                "share": round_share(row.share),
            }
        )

    years = []
    for year in COMPARISON_YEARS:
        in_year = reports[reports["incident_year"] == year]
        mentions = int(in_year["mentions_door_slide"].sum())
        share = mentions / len(in_year) * 100
        check_share(share, f"the share for {year}")
        years.append(
            {
                "year": int(year),
                "reports": int(len(in_year)),
                "mentions": mentions,
                "share": round_share(share),
            }
        )

    picked = [
        record for record in run["reports"] if record["group"] == ESCAPE_SLIDE_GROUP
    ]
    if not picked:
        raise ValueError(
            f"no report in {DATASETS[LATER_MODEL_DATASET]['ideas']} is in the "
            f"{ESCAPE_SLIDE_GROUP!r} group."
        )

    return {
        "phrases": DOOR_SLIDE_PHRASES,
        "months": months,
        "years": years,
        "reports": [report_entry(record, ideas_by_acn) for record in picked],
    }


def build_model_comparison():
    """Compare the two models that were asked about the same ten reports."""
    entries = []
    asked_about = None
    for dataset in (EARLIER_MODEL_DATASET, LATER_MODEL_DATASET):
        run = load_ideas_run(dataset)
        rows, _by_acn = load_judged_ideas(dataset)
        acns = [int(record["acn"]) for record in run["reports"]]

        if asked_about is None:
            asked_about = acns
        elif acns != asked_about:
            raise ValueError(
                f"{EARLIER_MODEL_DATASET} and {dataset} were not asked about "
                "the same reports, so their rates are not comparable."
            )

        strict = sum(1 for row in rows if is_strictly_good(row))
        entries.append(
            {
                "dataset": dataset,
                "model": run.get("model", ""),
                "ideas": len(rows),
                "strict_passes": strict,
                "rate": round_share(100 * strict / len(rows)) if rows else None,
            }
        )
    return {"reports": len(asked_about), "rule": "supported = yes and relevant = yes",
            "models": entries}


def build_ai_check(judged_rows, comparison):
    """Build every graded idea's verdicts, the totals, and the model comparison."""
    ideas = []
    for row in judged_rows:
        ideas.append(
            {
                "family": row.get("family", ""),
                "source": SOURCE_LABELS[row["list"]],
                "supported": row["supported"],
                "relevant": row["relevant"],
                "actionable": row["actionable"],
                # Whether the site shows this idea at all.
                "shown": is_strictly_good(row),
            }
        )

    totals_by_source = {}
    for label in SOURCE_LABELS.values():
        of_source = [idea for idea in ideas if idea["source"] == label]
        shown = [idea for idea in of_source if idea["shown"]]
        totals_by_source[label] = {
            "ideas": len(of_source),
            "shown": len(shown),
            "fixes": sum(1 for idea in shown if idea["actionable"] == "yes"),
            "causes": sum(1 for idea in shown if idea["actionable"] == "no"),
            "hidden": len(of_source) - len(shown),
        }

    return {
        "ideas": ideas,
        "totals_by_source": totals_by_source,
        "model_comparison": comparison,
    }


def fetch_reports_per_year():
    """Count every report in the database, by incident year."""
    engine = make_database_engine()
    with engine.connect() as connection:
        # PostgreSQL itself refuses any write for the rest of this transaction.
        connection.execute(text("SET TRANSACTION READ ONLY"))
        return pd.read_sql(
            text(
                f"SELECT incident_year, COUNT(*) AS reports "
                f"FROM {REPORTS_TABLE_NAME} GROUP BY incident_year "
                f"ORDER BY incident_year"
            ),
            connection,
        )


def build_site_summary(per_year, generating_models):
    """Build the figures every page may want: size, window, classifier, models."""
    if not CLASSIFIER_METRICS_FILE.exists():
        raise ValueError(
            f"{CLASSIFIER_METRICS_FILE} does not exist. Run the classifier first."
        )
    metrics = json.loads(CLASSIFIER_METRICS_FILE.read_text(encoding="utf-8"))

    return {
        "total_reports": int(per_year["reports"].sum()),
        "reports_per_year": [
            {"year": int(row.incident_year), "reports": int(row.reports)}
            for row in per_year.itertuples()
        ],
        "study_window": {
            "years": [int(year) for year in STUDY_YEARS],
            "first_month": int(min(STUDY_MONTHS)),
            "last_month": int(max(STUDY_MONTHS)),
            "compared_years": [int(year) for year in COMPARISON_YEARS],
        },
        "classifier": {
            "training_year": metrics["training_year"],
            "testing_year": metrics["testing_year"],
            "testing_reports": metrics["testing_reports"],
            "accuracy": metrics["test_accuracy"],
            "macro_f1": metrics["test_macro_f1"],
            "baseline_rule": metrics["baseline"]["rule"],
            "baseline_accuracy": metrics["baseline"]["accuracy"],
            "baseline_macro_f1": metrics["baseline"]["macro_f1"],
        },
        "models": {"generating": generating_models, "judging": JUDGE_MODEL},
    }


def write_json(name, data):
    """Write one file for the site: UTF-8, indented, with real characters kept."""
    WEB_DATA_FOLDER.mkdir(parents=True, exist_ok=True)
    path = WEB_DATA_FOLDER / name
    # newline="\n" keeps Windows from putting carriage returns in a file the
    # site build reads. allow_nan=False turns a stray NaN into an error here
    # rather than a file that no JSON reader can parse.
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False, allow_nan=False)
        handle.write("\n")
    return path


def print_escape_slide_totals(escape_slides):
    """Print the yearly escape slide counts for checking against the chart."""
    print()
    print("escape slide mentions by year")
    for year in escape_slides["years"]:
        print(
            f"  {year['year']}  {year['mentions']:>4} of {year['reports']:>6,} "
            f"reports  {year['share']:>5.2f}%"
        )


def print_family_totals(families):
    """Print the fixes and causes per family, and the total of the two."""
    print()
    print("ideas the judge let through, per family")
    header = f"  {'family':<38} {'fixes':>6} {'causes':>7} {'hidden':>7} {'reports':>8}"
    print(header)
    print("  " + "-" * (len(header) - 2))

    total_fixes = 0
    total_causes = 0
    for family in families:
        fixes = sum(len(report["fixes"]) for report in family["reports"])
        causes = sum(len(report["causes"]) for report in family["reports"])
        hidden = sum(report["hidden"] for report in family["reports"])
        total_fixes += fixes
        total_causes += causes
        print(
            f"  {family['family'][:38]:<38} {fixes:>6} {causes:>7} {hidden:>7} "
            f"{len(family['reports']):>8}"
        )

    print("  " + "-" * (len(header) - 2))
    print(f"  {'all families':<38} {total_fixes:>6} {total_causes:>7}")
    print()
    print(
        f"  {total_fixes} fixes + {total_causes} causes = "
        f"{total_fixes + total_causes} ideas shown on the site"
    )


if __name__ == "__main__":
    plain_language = load_plain_language()
    shares = load_family_shares()

    family_run = load_ideas_run(FAMILY_DATASET)
    family_rows, family_ideas_by_acn = load_judged_ideas(FAMILY_DATASET)
    slide_run = load_ideas_run(LATER_MODEL_DATASET)
    _slide_rows, slide_ideas_by_acn = load_judged_ideas(LATER_MODEL_DATASET)

    families = build_families(family_run, family_ideas_by_acn, shares, plain_language)
    escape_slides = build_escape_slides(slide_run, slide_ideas_by_acn)
    ai_check = build_ai_check(family_rows, build_model_comparison())
    site_summary = build_site_summary(
        fetch_reports_per_year(),
        [
            {"dataset": dataset, "model": load_ideas_run(dataset).get("model", "")}
            for dataset in (FAMILY_DATASET, EARLIER_MODEL_DATASET, LATER_MODEL_DATASET)
        ],
    )

    print(f"writing to {WEB_DATA_FOLDER}")
    for name, data in (
        ("families.json", families),
        ("escape_slides.json", escape_slides),
        ("ai_check.json", ai_check),
        ("site_summary.json", site_summary),
    ):
        path = write_json(name, data)
        print(f"  wrote {path.name:<20} {path.stat().st_size:>9,} bytes")

    print_escape_slide_totals(escape_slides)
    print_family_totals(families)
