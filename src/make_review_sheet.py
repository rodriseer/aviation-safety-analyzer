"""Turn Claude's prevention ideas into a sheet for a person to mark up.

Reads results/prevention_ideas_sample.json and the narratives behind every
cited ACN, and writes one row per idea with the text it claims to come from,
so each idea can be checked against its source without hunting for it. Reads
the database; writes only to results/.
"""

import csv
import json
from pathlib import Path

from find_similar_reports import fetch_reports

PROJECT_FOLDER = Path(__file__).resolve().parent.parent
IDEAS_FILE = PROJECT_FOLDER / "results" / "prevention_ideas_sample.json"
REVIEW_FILE = PROJECT_FOLDER / "results" / "prevention_ideas_review.csv"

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
    """Build one row per idea, across both lists of every report."""
    rows = []
    for record in results["reports"]:
        answer = record.get("answer")
        if answer is None:
            continue  # Nothing to review: the answer was rejected outright.

        for list_key, list_label in LIST_NAMES.items():
            for idea in answer.get(list_key, []):
                cited_acns = [int(acn) for acn in idea.get("source_acns", [])]
                row = {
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


if __name__ == "__main__":
    if not IDEAS_FILE.exists():
        raise ValueError(
            f"{IDEAS_FILE} does not exist. Run generate_prevention_ideas.py first."
        )

    results = json.loads(IDEAS_FILE.read_text(encoding="utf-8"))
    narratives = load_narratives()
    rows = build_rows(results, narratives)

    REVIEW_FILE.parent.mkdir(exist_ok=True)
    # newline="" is what the csv module needs to control line endings itself.
    with open(REVIEW_FILE, "w", encoding="utf-8", newline="") as review_file:
        writer = csv.DictWriter(review_file, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    by_list = {label: 0 for label in LIST_NAMES.values()}
    for row in rows:
        by_list[row["list"]] += 1

    rejected = [record for record in results["reports"] if record.get("answer") is None]
    print(f"read {IDEAS_FILE}")
    print(f"{len(results['reports'])} reports, {len(rejected)} with no answer to review")
    for label, count in by_list.items():
        print(f"  {label:<9} {count:>4} ideas")
    print(f"wrote {REVIEW_FILE} with {len(rows)} rows, {len(COLUMNS)} columns")
    print(f"columns left empty for you: {', '.join(REVIEW_COLUMNS)}")
