"""Have Claude grade each prevention idea, then check the grader against me.

Three steps, run in this order:

  judge    grade the review sheet, or finish grading one left part-done
  sample   draw 10 rows for me to grade by hand, with no verdicts shown
  compare  read my filled sample and count how often we agree

The point of the third step is that a model grading a model's work is not
evidence on its own. The hand-graded sample is the only thing here that says
whether the judge can be believed, so the sample is drawn from the review
sheet rather than from the judge's output, and it never shows its verdicts.

The judge step is safe to stop and restart. Each verdict is saved the moment
it arrives, and a rerun grades only the ideas that are not in the judged file
yet, so a run cut short by spent credits or a dropped connection loses nothing
but the one idea it was waiting on.

Reads the database; writes only to results/.
"""

import csv
import json
import random
import sys
from pathlib import Path

import anthropic

from find_similar_reports import fetch_reports
from generate_prevention_ideas import (
    DATASETS,
    MODEL_PRICES_PER_MILLION,
    RESULTS_FOLDER,
    make_client,
)

PROJECT_FOLDER = Path(__file__).resolve().parent.parent

# The dataset used when none is named, which keeps the three steps behaving
# exactly as they did before the other datasets existed.
DEFAULT_DATASET = "sample"

# The judge stays on Sonnet whatever model wrote the ideas, so the work is
# always graded by a different model than the one that produced it.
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

# Carried through from the review sheet when the run recorded one, so the
# verdicts can be counted per anomaly family.
FAMILY_COLUMN = "family"

# Used only to size the request before it is sent. English prose runs at
# roughly four characters to the token; this is an estimate for a spending
# decision, never a billing figure.
CHARS_PER_TOKEN = 4

# What one graded idea is assumed to cost in output tokens. The judge thinks
# before it answers and thinking is billed as output, so this is a stated
# assumption rather than something measured, and the estimate says so.
ASSUMED_OUTPUT_TOKENS_PER_IDEA = 450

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


def paths_for(dataset):
    """Return the three files this script reads and writes for one dataset."""
    files = DATASETS[dataset]
    return {
        "review": RESULTS_FOLDER / files["review"],
        "judged": RESULTS_FOLDER / files["judged"],
        "human_sample": RESULTS_FOLDER / files["human_sample"],
    }


def load_review_rows(review_file):
    """Read the review sheet, numbering the rows so files can be matched up."""
    if not review_file.exists():
        raise ValueError(
            f"{review_file} does not exist. Run make_review_sheet.py first."
        )
    with open(review_file, encoding="utf-8", newline="") as handle:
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


def columns_for(rows):
    """Return the output columns, adding family only when the rows have one."""
    if any(row.get(FAMILY_COLUMN) for row in rows):
        return [FAMILY_COLUMN] + COLUMNS
    return COLUMNS


def write_rows(path, rows):
    """Write rows in the shared column order, filling anything missing."""
    path.parent.mkdir(exist_ok=True)
    columns = columns_for(rows)
    # newline="" is what the csv module needs to control line endings itself.
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({column: row.get(column, "") for column in columns})


def confirm_before_spending(questions, judged_file, already_graded=0):
    """Show what grading will send and cost, and wait for a typed y.

    The input estimate is measured from the questions themselves, which are
    already built at this point. Nothing has been sent to the API yet.
    """
    question_chars = sum(len(question) for question in questions)
    system_chars = len(SYSTEM_PROMPT) * len(questions)
    input_tokens = (question_chars + system_chars) // CHARS_PER_TOKEN
    output_tokens = len(questions) * ASSUMED_OUTPUT_TOKENS_PER_IDEA

    prices = MODEL_PRICES_PER_MILLION.get(MODEL)
    cost = None
    if prices is not None:
        cost = (
            input_tokens / 1_000_000 * prices["input"]
            + output_tokens / 1_000_000 * prices["output"]
        )

    print()
    print("about to send:")
    print(f"  {len(questions)} ideas, one request each")
    if already_graded:
        print(f"  skipping {already_graded} already graded, which cost nothing")
    print(f"  model {MODEL}, effort {EFFORT}")
    print(f"  {'adding to' if already_graded else 'writing to'} {judged_file}")
    print()
    print(
        f"estimated {input_tokens:,} input tokens and {output_tokens:,} output tokens"
    )
    print(
        f"  (input measured from the text about to be sent, at about "
        f"{CHARS_PER_TOKEN} characters per token)"
    )
    print(
        f"  (output assumed at {ASSUMED_OUTPUT_TOKENS_PER_IDEA} tokens per idea; "
        "the judge thinks before answering and thinking is billed as output, "
        "so this one is an assumption, not a measurement)"
    )
    if cost is not None:
        print(f"estimated cost at list prices: ${cost:.2f}")
    print()

    answer = input("type y to continue: ").strip()
    return answer == "y"


def start_judged_file(path, columns):
    """Create the judged file with its header row, unless it is already there.

    Writing the header before any verdict arrives is what makes the file
    readable at every moment of a run, instead of only after the last row.
    """
    path.parent.mkdir(exist_ok=True)
    if path.exists():
        return
    with open(path, "w", encoding="utf-8", newline="") as handle:
        csv.DictWriter(handle, fieldnames=columns).writeheader()


def append_judged_row(path, columns, row):
    """Add one graded row to the judged file and close it again.

    Opened and closed around the single row on purpose: a run that is killed
    between two ideas then has every grade it paid for already on disk, with
    no half-written row and nothing waiting in a buffer.
    """
    with open(path, "a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writerow({column: row.get(column, "") for column in columns})


def load_graded_so_far(judged_file, columns, rows):
    """Read the verdicts an earlier run saved, so they are not paid for twice.

    Returns an empty list when there is no file yet. Anything that cannot be
    matched up with this review sheet is refused rather than worked around:
    two different runs sharing one file would make every number in it
    meaningless, and that is worse than having to move a file aside.
    """
    if not judged_file.exists():
        return []

    with open(judged_file, encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        found_columns = reader.fieldnames or []
        existing = list(reader)

    if found_columns != columns:
        raise ValueError(
            f"{judged_file} has the columns {found_columns}, but this review "
            f"sheet needs {columns}. Move the old file aside before grading."
        )
    if len(existing) > len(rows):
        raise ValueError(
            f"{judged_file} holds {len(existing)} rows but the review sheet "
            f"has only {len(rows)}. Move the old file aside before grading."
        )

    # Grading runs in review-sheet order and stops at the first failed call,
    # so a saved file always holds rows 1..N with no gaps. Checking that here
    # is what lets the rest of the run simply append and still come out in
    # the right order.
    for position, graded_row in enumerate(existing, start=1):
        if graded_row["row_number"] != str(position):
            raise ValueError(
                f"{judged_file} has row {graded_row['row_number']} where row "
                f"{position} belongs. Grading always runs in order, so a gap "
                "means the file was edited by hand. Move it aside and start "
                "again."
            )
        review_row = rows[position - 1]
        if (
            graded_row["idea"] != review_row["idea"]
            or graded_row["query_acn"] != str(review_row["query_acn"])
        ):
            raise ValueError(
                f"row {position} of {judged_file} is a different idea "
                f"from row {position} of the review sheet, so the two files "
                "come from different runs. Move the old judged file aside "
                "before grading."
            )

    return existing


def run_judge(paths, dataset):
    """Grade the ideas that are not graded yet, saving each verdict at once.

    Every graded row is appended to the judged file as soon as it comes back,
    so a run that stops partway keeps everything it has paid for. A rerun
    reads that file, skips the rows already in it, and sends only the rest.
    """
    rows = load_review_rows(paths["review"])

    # Worked out from the whole review sheet rather than from the graded rows,
    # because the header has to be written before the first verdict exists.
    columns = columns_for(rows)

    graded_so_far = load_graded_so_far(paths["judged"], columns, rows)
    already_done = {row["row_number"] for row in graded_so_far}
    remaining = [row for row in rows if str(row["row_number"]) not in already_done]

    if graded_so_far:
        print()
        print(
            f"{len(graded_so_far)} of {len(rows)} ideas are already graded in "
            f"{paths['judged']}"
        )

    if not remaining:
        print("nothing left to grade. Nothing was sent and nothing was written.")
        print_judge_totals(graded_so_far)
        print_family_totals(graded_so_far)
        return

    narratives = load_query_narratives(remaining)

    # Built before anything is sent, so the estimate below is measured from
    # the real text rather than guessed at.
    questions = [
        build_question(row, narratives.get(int(row["query_acn"]), ""))
        for row in remaining
    ]

    if not confirm_before_spending(questions, paths["judged"], len(graded_so_far)):
        print("stopped. Nothing was sent and the judged file is unchanged.")
        return

    client = make_client()
    start_judged_file(paths["judged"], columns)

    judged = list(graded_so_far)
    input_tokens = 0
    output_tokens = 0
    stopped_early = ""

    print()
    print(f"grading {len(remaining)} ideas with {MODEL}, effort {EFFORT}")
    for row, question in zip(remaining, questions):
        try:
            verdicts, usage, problem = ask_judge(client, question)
        except KeyboardInterrupt:
            stopped_early = "stopped by Ctrl-C"
            break
        except anthropic.APIError as error:
            # Out of credits, a dropped connection, a bad key: the row was
            # never answered, so nothing is written for it and the next run
            # will ask for it again.
            stopped_early = f"the API call failed: {error}"
            break

        input_tokens += usage["input_tokens"]
        output_tokens += usage["output_tokens"]

        judged_row = dict(row)
        if verdicts is None:
            # The call was answered and billed, but the answer is unusable.
            # It is still saved, with the problem in place of a reason, so a
            # rerun does not quietly pay for it a second time.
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

        append_judged_row(paths["judged"], columns, judged_row)
        judged.append(judged_row)

    print()
    print(f"{input_tokens:,} input tokens, {output_tokens:,} output tokens this run")
    prices = MODEL_PRICES_PER_MILLION.get(MODEL)
    if prices is not None:
        spent = (
            input_tokens / 1_000_000 * prices["input"]
            + output_tokens / 1_000_000 * prices["output"]
        )
        print(f"about ${spent:.2f} at list prices")

    if stopped_early:
        print()
        print(stopped_early)
        print(f"{len(judged)} of {len(rows)} ideas are graded and saved in {paths['judged']}")
        print(f"{len(rows) - len(judged)} left. Resume with:")
        print(f"  .venv\\Scripts\\python src\\judge_prevention_ideas.py judge {dataset}")
        # No totals here: this run did not finish, so counting its verdicts
        # would read like a result when it is a part of one.
        return

    ungraded = sum(1 for row in judged if not row.get("supported"))
    print(f"wrote {paths['judged']} with {len(judged)} rows, {ungraded} ungraded")
    print_judge_totals(judged)
    print_family_totals(judged)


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


def is_strictly_good(row):
    """Whether one idea was rated both supported and relevant, strictly.

    Strict means supported == "yes": an idea the judge marked "partly" does
    not count here. The website uses this rule, so the headline column and
    the website cannot disagree. "partly" is still shown, in its own column,
    so a more generous reading stays visible rather than being hidden by this
    choice.
    """
    return row.get("supported") == "yes" and row.get("relevant") == "yes"


def print_family_totals(rows):
    """Print, per anomaly family, how many ideas were supported and relevant."""
    families = sorted({row.get(FAMILY_COLUMN, "") for row in rows if row.get(FAMILY_COLUMN)})
    if not families:
        return  # This dataset has no families; the totals above are the whole story.

    print()
    print("ideas rated both supported and relevant, by anomaly family")
    print("  strict: supported = yes and relevant = yes")
    header = (
        f"  {'family':<38} {'ideas':>6} {'strict':>7} {'share':>7} "
        f"{'partly':>7} {'ungraded':>9}"
    )
    print(header)
    print("  " + "-" * (len(header) - 2))

    total_ideas = 0
    total_strict = 0
    for family in families:
        in_family = [row for row in rows if row.get(FAMILY_COLUMN) == family]
        strict = sum(1 for row in in_family if is_strictly_good(row))
        partly = sum(
            1
            for row in in_family
            if row.get("supported") == "partly" and row.get("relevant") == "yes"
        )
        ungraded = sum(1 for row in in_family if not row.get("supported"))
        share = 100 * strict / len(in_family) if in_family else 0
        total_ideas += len(in_family)
        total_strict += strict
        print(
            f"  {family[:38]:<38} {len(in_family):>6} {strict:>7} "
            f"{share:>6.0f}% {partly:>7} {ungraded:>9}"
        )

    overall = 100 * total_strict / total_ideas if total_ideas else 0
    print("  " + "-" * (len(header) - 2))
    print(
        f"  {'all families':<38} {total_ideas:>6} {total_strict:>7} {overall:>6.0f}%"
    )


def run_sample(paths, dataset):
    """Draw rows for hand grading, with the verdict columns left empty."""
    human_sample_file = paths["human_sample"]
    if human_sample_file.exists():
        with open(human_sample_file, encoding="utf-8", newline="") as handle:
            existing = list(csv.DictReader(handle))
        if any(row.get(column) for row in existing for column in VERDICT_COLUMNS):
            raise ValueError(
                f"{human_sample_file} already has verdicts in it. Rewriting it "
                "would throw away your work. Move or rename it first."
            )

    rows = load_review_rows(paths["review"])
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

    write_rows(human_sample_file, blank)
    print(f"wrote {human_sample_file} with {len(blank)} rows for you to grade")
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


def run_compare(paths, dataset):
    """Count how often my verdicts and the judge's verdicts match."""
    for path in (paths["judged"], paths["human_sample"]):
        if not path.exists():
            raise ValueError(f"{path} does not exist. Run the earlier steps first.")

    with open(paths["judged"], encoding="utf-8", newline="") as handle:
        judged = {row["row_number"]: row for row in csv.DictReader(handle)}
    with open(paths["human_sample"], encoding="utf-8", newline="") as handle:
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
    print_family_totals(list(judged.values()))


# All three take (paths, dataset) so one line can dispatch any of them. Only
# the judge uses the name, to print the command that resumes it.
STEPS = {"judge": run_judge, "sample": run_sample, "compare": run_compare}

if __name__ == "__main__":
    step = sys.argv[1] if len(sys.argv) > 1 else ""
    dataset = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_DATASET

    if step not in STEPS or dataset not in DATASETS:
        print(
            "usage: python src/judge_prevention_ideas.py ["
            + " | ".join(STEPS)
            + "] [" + " | ".join(sorted(DATASETS)) + "]"
        )
        print()
        print("  judge    grade the review sheet with Claude, skipping rows")
        print("           already graded, so a stopped run can be resumed")
        print("  sample   draw 10 rows for you to grade by hand")
        print("  compare  count how often your verdicts match the judge's")
        print()
        print(f"the dataset defaults to {DEFAULT_DATASET}:")
        for name in sorted(DATASETS):
            print(f"  {name:<12} {DATASETS[name]['judged']}")
        sys.exit(1)

    print(f"dataset {dataset}")
    STEPS[step](paths_for(dataset), dataset)
