"""Have Claude grade each prevention idea, then check the grader against me.

Three steps, run in this order:

  judge    grade every row of results/prevention_ideas_review.csv
  sample   draw 10 rows for me to grade by hand, with no verdicts shown
  compare  read my filled sample and count how often we agree

The point of the third step is that a model grading a model's work is not
evidence on its own. The hand-graded sample is the only thing here that says
whether the judge can be believed, so the sample is drawn from the review
sheet rather than from the judge's output, and it never shows its verdicts.

Reads the database; writes only to results/.
"""

import csv
import json
import random
import sys
from pathlib import Path

from find_similar_reports import fetch_reports
from generate_prevention_ideas import make_client

PROJECT_FOLDER = Path(__file__).resolve().parent.parent
REVIEW_FILE = PROJECT_FOLDER / "results" / "prevention_ideas_review.csv"
JUDGED_FILE = PROJECT_FOLDER / "results" / "prevention_ideas_judged.csv"
HUMAN_SAMPLE_FILE = PROJECT_FOLDER / "results" / "human_review_sample.csv"

MODEL = "claude-sonnet-5-5"

# Reading a claim against its source is careful work, so the judge gets more
# thinking than the generator did. Sampling is not set: Claude Sonnet 5.5
# rejects temperature, top_p and top_k with a 400, and from API version
# 2026-10-21 every model does. The schema below is what keeps answers uniform.
EFFORT = "medium"
MAX_TOKENS = 4_000

HUMAN_SAMPLE_SIZE = 10
RANDOM_SEED = 20251207

# The three verdicts, and what each one may say. Kept here so the schema, the
# blank sheet and the agreement count cannot drift apart.
VERDICT_VALUES = {
    "supported": ["yes", "partly", "no"],
    "relevant": ["yes", "no"],
    "actionable": ["yes", "no"],
}
VERDICT_COLUMNS = list(VERDICT_VALUES)

# Short forms, so a sheet filled in by hand does not fail on "y".
VERDICT_SHORTHAND = {"y": "yes", "n": "no", "p": "partly"}

COLUMNS = [
    "row_number",
    "query_acn",
    "list",
    "idea",
    "cited_acns",
    "cited_text",
] + VERDICT_COLUMNS + ["reason"]

JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "supported": {
            "type": "string",
            "enum": VERDICT_VALUES["supported"],
            "description": (
                "Does the cited text actually say this? yes if it states or "
                "plainly implies the idea, partly if it gestures at it or "
                "supports only some of it, no if the idea is not in the text."
            ),
        },
        "relevant": {
            "type": "string",
            "enum": VERDICT_VALUES["relevant"],
            "description": (
                "Would acting on this idea have helped with the event in the "
                "report being advised?"
            ),
        },
        "actionable": {
            "type": "string",
            "enum": VERDICT_VALUES["actionable"],
            "description": (
                "Does the idea say what to do differently, or does it only "
                "describe what happened? no for a restatement of the event."
            ),
        },
        "reason": {
            "type": "string",
            "description": "One sentence explaining the three verdicts.",
        },
    },
    "required": ["supported", "relevant", "actionable", "reason"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = (
    "You grade prevention ideas that another model drew from aviation safety "
    "reports in NASA's ASRS database. You are given one idea, the report it "
    "is offered for, and the text the idea claims to come from."
    + chr(10) + chr(10) +
    "Judge three things separately, and do not let one answer drag the "
    "others along."
    + chr(10) + chr(10) +
    "supported is a question about the text alone. Does the cited text say "
    "this? Answer from the text in front of you, never from your own "
    "knowledge of aviation. An idea can be excellent advice and still be "
    "unsupported, and that is exactly the case worth catching."
    + chr(10) + chr(10) +
    "relevant is about the report being advised. Would this have helped with "
    "that event? A well-supported idea about a different kind of problem is "
    "not relevant."
    + chr(10) + chr(10) +
    "actionable asks whether the idea tells someone what to do differently. "
    "A sentence that only describes what went wrong is not actionable, "
    "however true it is."
    + chr(10) + chr(10) +
    "Then give one sentence of reason. Be blunt. A grader that says yes to "
    "everything is useless."
)

PARAGRAPH_BREAK = chr(10) + chr(10)


def load_review_rows():
    """Read the review sheet, numbering the rows so files can be matched up."""
    if not REVIEW_FILE.exists():
        raise ValueError(f"{REVIEW_FILE} does not exist. Run make_review_sheet.py first.")
    with open(REVIEW_FILE, encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    for number, row in enumerate(rows, start=1):
        row["row_number"] = number
    return rows


def load_query_narratives(rows):
    """Return the narrative of every report an idea is offered for."""
    wanted = {int(row["query_acn"]) for row in rows}
    reports = fetch_reports()
    return {
        int(acn): " ".join(str(narrative).split())
        for acn, narrative in zip(reports["acn"], reports["narrative_text"])
        if int(acn) in wanted
    }


def build_question(row, query_narrative):
    """Lay out one grading job: the idea, the report, and the cited text."""
    parts = [
        "THE IDEA BEING GRADED:",
        row["idea"],
        "THE REPORT IT IS OFFERED FOR (ACN " + f"{int(row['query_acn']):,}" + "):",
        query_narrative or "(no narrative on file)",
        "THE TEXT THE IDEA CLAIMS TO COME FROM (ACN " + row["cited_acns"] + "):",
        row["cited_text"] or "(no cited text)",
    ]
    if row["list"] == "reporter":
        # Worth saying plainly: here the source and the subject are one report,
        # so "supported" is asking whether this reporter really said this.
        parts.append(
            "Note: this idea is offered as something this report's own "
            "reporter said, so the cited text is the same report."
        )
    return PARAGRAPH_BREAK.join(parts)


def ask_judge(client, question):
    """Send one grading job and return the verdicts and the tokens it used."""
    response = client.messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": question}],
        output_config={
            "effort": EFFORT,
            "format": {"type": "json_schema", "schema": JUDGE_SCHEMA},
        },
    )
    usage = {
        "input_tokens": response.usage.input_tokens,
        "output_tokens": response.usage.output_tokens,
    }
    if response.stop_reason == "refusal":
        return None, usage, "Claude declined to grade this idea."
    if response.stop_reason == "max_tokens":
        return None, usage, "The grade was cut off by max_tokens."

    text = next((block.text for block in response.content if block.type == "text"), "")
    try:
        return json.loads(text), usage, ""
    except (TypeError, ValueError) as error:
        return None, usage, f"The grade is not valid JSON: {error}"


def write_rows(path, rows):
    """Write rows in the shared column order, filling anything missing."""
    path.parent.mkdir(exist_ok=True)
    # newline="" is what the csv module needs to control line endings itself.
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({column: row.get(column, "") for column in COLUMNS})


def run_judge():
    """Grade every row of the review sheet and save the verdicts."""
    rows = load_review_rows()
    narratives = load_query_narratives(rows)
    client = make_client()

    judged = []
    failures = 0
    input_tokens = 0
    output_tokens = 0

    print(f"grading {len(rows)} ideas with {MODEL}, effort {EFFORT}")
    for row in rows:
        narrative = narratives.get(int(row["query_acn"]), "")
        question = build_question(row, narrative)
        verdicts, usage, problem = ask_judge(client, question)
        input_tokens += usage["input_tokens"]
        output_tokens += usage["output_tokens"]

        judged_row = dict(row)
        if verdicts is None:
            failures += 1
            for column in VERDICT_COLUMNS:
                judged_row[column] = ""
            judged_row["reason"] = problem
            print(f"  row {row['row_number']:>2}  FAILED: {problem}")
        else:
            for column in VERDICT_COLUMNS:
                judged_row[column] = verdicts[column]
            judged_row["reason"] = verdicts["reason"]
            marks = "  ".join(
                f"{column}={verdicts[column]}" for column in VERDICT_COLUMNS
            )
            print(f"  row {row['row_number']:>2}  {row['list']:<8} {marks}")
        judged.append(judged_row)

    write_rows(JUDGED_FILE, judged)
    print()
    print(f"wrote {JUDGED_FILE} with {len(judged)} rows, {failures} ungraded")
    print(f"{input_tokens:,} input tokens, {output_tokens:,} output tokens")
    print_judge_totals(judged)


def print_judge_totals(rows):
    """Print how the judge voted, split by which list the idea came from."""
    lists = sorted({row["list"] for row in rows})
    print()
    print("judge totals by list")
    for column in VERDICT_COLUMNS:
        print(f"  {column}")
        for list_name in lists:
            in_list = [row for row in rows if row["list"] == list_name]
            counts = {
                value: sum(1 for row in in_list if row.get(column) == value)
                for value in VERDICT_VALUES[column]
            }
            ungraded = sum(1 for row in in_list if not row.get(column))
            parts = [f"{value} {count}" for value, count in counts.items()]
            if ungraded:
                parts.append(f"ungraded {ungraded}")
            print(f"    {list_name:<8} n={len(in_list):<3} " + "  ".join(parts))


def run_sample():
    """Draw rows for hand grading, with the verdict columns left empty."""
    if HUMAN_SAMPLE_FILE.exists():
        with open(HUMAN_SAMPLE_FILE, encoding="utf-8", newline="") as handle:
            existing = list(csv.DictReader(handle))
        if any(row.get(column) for row in existing for column in VERDICT_COLUMNS):
            raise ValueError(
                f"{HUMAN_SAMPLE_FILE} already has verdicts in it. Rewriting it "
                "would throw away your work. Move or rename it first."
            )

    rows = load_review_rows()
    if len(rows) < HUMAN_SAMPLE_SIZE:
        raise ValueError(
            f"only {len(rows)} ideas to sample from, fewer than {HUMAN_SAMPLE_SIZE}."
        )

    chosen = random.Random(RANDOM_SEED).sample(rows, HUMAN_SAMPLE_SIZE)
    chosen.sort(key=lambda row: row["row_number"])
    blank = []
    for row in chosen:
        blank_row = dict(row)
        for column in VERDICT_COLUMNS + ["reason"]:
            blank_row[column] = ""
        blank.append(blank_row)

    write_rows(HUMAN_SAMPLE_FILE, blank)
    print(f"wrote {HUMAN_SAMPLE_FILE} with {len(blank)} rows for you to grade")
    print(f"rows drawn: {', '.join(str(row['row_number']) for row in chosen)}")
    print("fill in these columns, then run the compare step:")
    for column in VERDICT_COLUMNS:
        print(f"  {column:<11} {' / '.join(VERDICT_VALUES[column])}")
    print("  reason      optional, for your own notes")


def normalize_verdict(value, column):
    """Turn what I typed into one of the allowed words, or return None."""
    cleaned = str(value).strip().lower()
    if not cleaned:
        return None
    cleaned = VERDICT_SHORTHAND.get(cleaned, cleaned)
    if cleaned not in VERDICT_VALUES[column]:
        return cleaned  # Kept so the mismatch is reported, not silently dropped.
    return cleaned


def run_compare():
    """Count how often my verdicts and the judge's verdicts match."""
    for path in (JUDGED_FILE, HUMAN_SAMPLE_FILE):
        if not path.exists():
            raise ValueError(f"{path} does not exist. Run the earlier steps first.")

    with open(JUDGED_FILE, encoding="utf-8", newline="") as handle:
        judged = {row["row_number"]: row for row in csv.DictReader(handle)}
    with open(HUMAN_SAMPLE_FILE, encoding="utf-8", newline="") as handle:
        mine = list(csv.DictReader(handle))

    missing = [row["row_number"] for row in mine if row["row_number"] not in judged]
    if missing:
        raise ValueError(
            f"rows {', '.join(missing)} are in the sample but not in the judged "
            "file. Both must come from the same review sheet."
        )

    print(f"comparing {len(mine)} hand-graded rows against {MODEL}")
    print()

    disagreements = []
    for column in VERDICT_COLUMNS:
        compared = 0
        matched = 0
        unusable = []
        for row in mine:
            my_value = normalize_verdict(row.get(column, ""), column)
            if my_value is None:
                continue
            if my_value not in VERDICT_VALUES[column]:
                unusable.append((row["row_number"], row.get(column, "")))
                continue
            judge_value = judged[row["row_number"]].get(column, "")
            if not judge_value:
                continue  # The judge never graded this row.
            compared += 1
            if my_value == judge_value:
                matched += 1
            else:
                disagreements.append((row["row_number"], column, my_value, judge_value))

        if compared == 0:
            print(f"  {column:<11} nothing to compare (sample not filled in?)")
        else:
            share = 100 * matched / compared
            print(f"  {column:<11} {matched}/{compared} agree  ({share:.0f}%)")
        for row_number, typed in unusable:
            allowed = " / ".join(VERDICT_VALUES[column])
            print(f"    row {row_number}: cannot read '{typed}', expected {allowed}")

    if disagreements:
        print()
        print("where we disagree")
        for row_number, column, my_value, judge_value in disagreements:
            idea = judged[row_number]["idea"]
            if len(idea) > 70:
                idea = idea[:67] + "..."
            print(
                f"  row {row_number:>2}  {column:<11} "
                f"me {my_value:<7} judge {judge_value:<7} {idea}"
            )

    print_judge_totals(list(judged.values()))


STEPS = {"judge": run_judge, "sample": run_sample, "compare": run_compare}

if __name__ == "__main__":
    step = sys.argv[1] if len(sys.argv) > 1 else ""
    if step not in STEPS:
        print("usage: python src/judge_prevention_ideas.py [" + " | ".join(STEPS) + "]")
        print()
        print("  judge    grade every idea in the review sheet with Claude")
        print("  sample   draw 10 rows for you to grade by hand")
        print("  compare  count how often your verdicts match the judge's")
        sys.exit(1)
    STEPS[step]()
