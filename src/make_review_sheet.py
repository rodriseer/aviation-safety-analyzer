"""Turn Claude's prevention ideas into a sheet for a person to mark up.

Reads results/prevention_ideas_sample.json and the narratives behind every
cited ACN, and writes one row per idea with the text it claims to come from,
so each idea can be checked against its source without hunting for it. Reads
the database; writes only to results/.
"""

import argparse
import csv
import json
from pathlib import Path

from find_similar_reports import fetch_reports

# The dataset table lives with the script that writes the ideas files, so the
# four file names of a dataset are declared in exactly one place.
from generate_prevention_ideas import DATASETS, RESULTS_FOLDER

PROJECT_FOLDER = Path(__file__).resolve().parent.parent

# The dataset this script reads when none is named, which keeps the plain
# "python src/make_review_sheet.py" behaving exactly as it did before.
DEFAULT_DATASET = "sample"

# The two lists Claude fills in, and the short name each gets in the sheet.
LIST_NAMES = {
    "reporter_suggestions": "reporter",
    "ideas_from_similar_reports": "similar",
}

# The three left empty, for the reviewer. supported: does the cited text
# really say this? relevant: would it have helped the report it is attached
# to? notes: anything else.
REVIEW_COLUMNS = ["supported", "relevant", "notes"]

COLUMNS = [
    "query_acn",
    "list",
    "idea",
    "cited_acns",
    "cited_text",
] + REVIEW_COLUMNS

# The by-family run records which anomaly family each report was drawn for.
# That column is added only for a dataset that has it, so the sheets for the
# ten-report runs keep exactly the columns they had before.
FAMILY_COLUMN = "family"

PARAGRAPH_BREAK = chr(10) + chr(10)


def load_narratives():
    """Return every report's narrative, keyed by ACN."""
    reports = fetch_reports()
    return {
        int(acn): " ".join(str(narrative).split())
        for acn, narrative in zip(reports["acn"], reports["narrative_text"])
    }


def cited_text_for(cited_acns, narratives):
    """Join the narratives an idea cites, each one labelled with its ACN."""
    pieces = []
    for acn in cited_acns:
        narrative = narratives.get(int(acn))
        if narrative is None:
            pieces.append(f"ACN {int(acn):,}: (not in the database)")
        else:
            pieces.append(f"ACN {int(acn):,}: {narrative}")
    return PARAGRAPH_BREAK.join(pieces)


def build_rows(results, narratives):
    """Build one row per idea, across both lists of every report.

    A report's family, where the run recorded one, is copied onto every idea
    drawn from that report, so the verdicts can be counted per family later
    without reopening the ideas file.
    """
    rows = []
    for record in results["reports"]:
        answer = record.get("answer")
        if answer is None:
            continue  # Nothing to review: the answer was rejected outright.

        for list_key, list_label in LIST_NAMES.items():
            for idea in answer.get(list_key, []):
                cited_acns = [int(acn) for acn in idea.get("source_acns", [])]
                row = {
                    FAMILY_COLUMN: record.get(FAMILY_COLUMN, ""),
                    "query_acn": record["acn"],
                    "list": list_label,
                    "idea": idea.get("idea", ""),
                    "cited_acns": "; ".join(f"{acn:,}" for acn in cited_acns),
                    "cited_text": cited_text_for(cited_acns, narratives),
                }
                for column in REVIEW_COLUMNS:
                    row[column] = ""
                rows.append(row)
    return rows


def columns_for(rows):
    """Return the sheet's columns, adding family only when the rows have one."""
    if any(row.get(FAMILY_COLUMN) for row in rows):
        return [FAMILY_COLUMN] + COLUMNS
    return COLUMNS


def parse_arguments():
    """Read which dataset's ideas to turn into a sheet."""
    parser = argparse.ArgumentParser(
        description="Turn a run's prevention ideas into a sheet for review."
    )
    parser.add_argument(
        "dataset",
        nargs="?",
        default=DEFAULT_DATASET,
        choices=sorted(DATASETS),
        help=f"Which run to read. Defaults to {DEFAULT_DATASET}.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    arguments = parse_arguments()
    files = DATASETS[arguments.dataset]
    ideas_file = RESULTS_FOLDER / files["ideas"]
    review_file = RESULTS_FOLDER / files["review"]

    if not ideas_file.exists():
        raise ValueError(
            f"{ideas_file} does not exist. Run generate_prevention_ideas.py "
            f"for the {arguments.dataset} dataset first."
        )

    results = json.loads(ideas_file.read_text(encoding="utf-8"))
    narratives = load_narratives()
    rows = build_rows(results, narratives)
    columns = columns_for(rows)

    review_file.parent.mkdir(exist_ok=True)
    # newline="" is what the csv module needs to control line endings itself.
    with open(review_file, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)

    by_list = {label: 0 for label in LIST_NAMES.values()}
    for row in rows:
        by_list[row["list"]] += 1

    rejected = [record for record in results["reports"] if record.get("answer") is None]
    print(f"read {ideas_file}")
    print(
        f"  dataset {arguments.dataset}, model "
        f"{results.get('model', '(not recorded)')}"
    )
    print(f"{len(results['reports'])} reports, {len(rejected)} with no answer to review")
    for label, count in by_list.items():
        print(f"  {label:<9} {count:>4} ideas")
    if FAMILY_COLUMN in columns:
        families = sorted({row[FAMILY_COLUMN] for row in rows})
        print(f"  ideas carry a family column, {len(families)} families present")
    print(f"wrote {review_file} with {len(rows)} rows, {len(columns)} columns")
    print(f"columns left empty for you: {', '.join(REVIEW_COLUMNS)}")
