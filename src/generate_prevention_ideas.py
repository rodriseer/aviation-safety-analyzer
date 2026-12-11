"""Ask Claude what a report's nearest earlier reports suggest could prevent it.

For each report, the five most similar reports NASA logged earlier are found
with the TF-IDF search, and Claude is asked for a short summary and prevention
ideas drawn only from those reports, each idea citing the ACNs it came from.
Every answer is checked before it is kept: reading from the database, writing
only to results/.
"""

import argparse
import json
import os
import random
import textwrap
from pathlib import Path

import anthropic
from dotenv import load_dotenv

from clean_asrs import VALUE_SEPARATOR
from find_similar_reports import (
    DEFAULT_TOP_K,
    find_similar_reports,
    get_index,
)
from inspect_other_unknown import DOOR_SLIDE_PATTERN

PROJECT_FOLDER = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_FOLDER / ".env"
RESULTS_FOLDER = PROJECT_FOLDER / "results"

# Every run belongs to one named dataset, and a dataset owns its four files
# from end to end: the ideas this script writes, the review sheet
# make_review_sheet.py builds from them, the verdicts judge_prevention_ideas.py
# writes, and the blank sheet drawn for hand grading. Naming them in one table
# is what stops a later run from quietly overwriting an earlier one's results.
#
# "sample" keeps the file names it had before the other datasets existed,
# because the README quotes its numbers.
DATASETS = {
    "sample": {
        "ideas": "prevention_ideas_sample.json",
        "review": "prevention_ideas_review.csv",
        "judged": "prevention_ideas_judged.csv",
        "human_sample": "human_review_sample.csv",
    },
    "sample-opus": {
        "ideas": "prevention_ideas_sample_opus.json",
        "review": "prevention_ideas_sample_opus_review.csv",
        "judged": "prevention_ideas_sample_opus_judged.csv",
        "human_sample": "human_review_sample_opus.csv",
    },
    "by-family": {
        "ideas": "prevention_ideas_by_family.json",
        "review": "prevention_ideas_by_family_review.csv",
        "judged": "prevention_ideas_by_family_judged.csv",
        "human_sample": "human_review_sample_by_family.csv",
    },
}

# The short name each model contributes to a dataset name. A model that is not
# listed here is refused rather than guessed at, so a typo can never send a run
# to a file name nobody is expecting.
MODEL_SHORT_NAMES = {
    "claude-haiku-5-5": "haiku",
    "claude-sonnet-5-5": "sonnet",
    "claude-opus-5-5": "opus",
}

# The ten-report run stays on Haiku so the numbers in the README can be
# reproduced. The by-family run was asked for on Opus.
DEFAULT_MODELS = {
    "sample": "claude-haiku-5-5",
    "by-family": "claude-opus-5-5",
}

# Claude Haiku 5.5 rejects temperature: on this model any non-default sampling
# value is a 400, and from API version 2026-10-21 temperature is refused on
# every model. The run is kept steady instead by constraining the answer to a
# schema and asking for the least elaboration the model offers.
EFFORT = "low"
MAX_TOKENS = 8_000

SAMPLE_SIZE_PER_GROUP = 5
EVALUATION_YEAR = 2025
RANDOM_SEED = 20251207

# How many reports the by-family run draws from each anomaly family.
REPORTS_PER_FAMILY = 5
FAMILY_MAPPING_FILE = PROJECT_FOLDER / "reference" / "anomaly_families.csv"

# What the first ten-report run actually used, per report. The pre-flight
# estimate is built from these rather than from a guess.
MEASURED_INPUT_TOKENS_PER_REPORT = 5_258
MEASURED_OUTPUT_TOKENS_PER_REPORT = 442
MEASURED_WITH_MODEL = "claude-haiku-5-5"

# Published prices per million tokens, for the pre-flight estimate only.
MODEL_PRICES_PER_MILLION = {
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50},
    "claude-sonnet-5-5": {"input": 2.00, "output": 10.00},
    "claude-opus-5-5": {"input": 4.00, "output": 20.00},
}

# The answer's shape, enforced by the API rather than hoped for in the prompt.
# An idea carries the ACNs it came from, so every claim can be traced back.
IDEA_SCHEMA = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "idea": {
                "type": "string",
                "description": "One idea, in one or two sentences.",
            },
            "source_acns": {
                "type": "array",
                "description": "ACNs of the reports this idea came from.",
                "items": {"type": "integer"},
                "minItems": 1,
            },
        },
        "required": ["idea", "source_acns"],
        "additionalProperties": False,
    },
}

ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {
            "type": "string",
            "description": "Exactly two sentences summarising the report.",
        },
        # Kept apart because the two lists are worth different amounts: one
        # is the person who was there, the other is an echo from elsewhere.
        "reporter_suggestions": {
            **IDEA_SCHEMA,
            "description": (
                "What this report's own reporter said would have helped or "
                "should change. Each must cite this report's ACN and no "
                "other. Empty if the reporter suggested nothing."
            ),
        },
        "ideas_from_similar_reports": {
            **IDEA_SCHEMA,
            "description": (
                "Ideas drawn from what reporters in the earlier similar "
                "reports said or did. Each must cite one or more of those "
                "earlier reports. Empty if they contain none."
            ),
        },
        "no_ideas_reason": {
            "type": "string",
            "description": (
                "If both lists are empty, why neither this report nor the "
                "earlier ones offer anything. Otherwise an empty string."
            ),
        },
    },
    "required": [
        "summary",
        "reporter_suggestions",
        "ideas_from_similar_reports",
        "no_ideas_reason",
    ],
    "additionalProperties": False,
}

SYSTEM_PROMPT = textwrap.dedent(
    """
    You read aviation safety reports from NASA's ASRS database.

    You are given one report, and several earlier reports that use similar
    language. Your job has three parts.

    1. Summarise the given report in exactly two sentences.
    2. List what the report's own reporter said would help, in
       reporter_suggestions.
    3. List what the earlier reports suggest, in ideas_from_similar_reports.

    The rules are strict, and they differ between the two lists.

    reporter_suggestions holds only what the reporter of THIS report said:
    a change they asked for, a practice they recommended, something they
    said they would do differently, or a cause they named as fixable. Cite
    this report's ACN, and no other ACN, on each one.

    ideas_from_similar_reports holds only what reporters in the EARLIER
    reports said or did: an action they took, a practice they described, a
    change they asked for, or a cause they named. Cite the ACN of each
    earlier report an idea came from, and cite only ACNs you were given.

    For both lists: do not suggest anything from your own knowledge of
    aviation, however sensible it would be. If a list has nothing in it,
    leave it empty. An empty list is a correct answer, and is better than
    an idea you had to invent. If both are empty, say why in
    no_ideas_reason.
    """
).strip()


def make_client():
    """Return an Anthropic client, failing early if no key is configured."""
    load_dotenv(ENV_FILE)
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key or api_key == "change-me":
        raise ValueError(
            "ANTHROPIC_API_KEY is not set. Copy .env.example to .env and put "
            "your key there. The key itself is never printed or logged."
        )
    # The client reads the key from the environment itself.
    return anthropic.Anthropic()


def build_question(report, similar):
    """Lay out the report and its earlier neighbours for Claude to read."""
    parts = [
        textwrap.dedent(
            f"""
            THE REPORT (ACN {int(report["acn"])}, incident {report["incident_date"]})

            {" ".join(str(report["narrative_text"]).split())}

            EARLIER REPORTS WITH SIMILAR LANGUAGE
            """
        ).strip(),
        "",
    ]
    for _index, row in similar.iterrows():
        synopsis = row["synopsis"]
        if not isinstance(synopsis, str) or not synopsis.strip():
            synopsis = "(no synopsis)"
        narrative = row["narrative_text"]
        parts.append(
            textwrap.dedent(
                f"""
                ACN {int(row["acn"])} (incident {row["incident_date"]})
                Synopsis: {" ".join(synopsis.split())}
                Narrative: {" ".join(str(narrative).split())}
                """
            ).strip()
        )
        parts.append("")
    return chr(10).join(parts).strip()


def ask_claude(client, question, model):
    """Send one request and return the parsed answer and the tokens it used.

    No server-side refusal fallback is set. A fallback would answer on a
    different model than the one named in the results file, which would
    silently spoil the comparison between models that these runs exist to
    make. A refusal is recorded as a problem on that report instead.
    """
    response = client.messages.create(
        model=model,
        max_tokens=MAX_TOKENS,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": question}],
        output_config={
            "effort": EFFORT,
            "format": {"type": "json_schema", "schema": ANSWER_SCHEMA},
        },
    )

    usage = {
        "input_tokens": response.usage.input_tokens,
        "output_tokens": response.usage.output_tokens,
    }
    if response.stop_reason == "refusal":
        return None, usage, ["Claude declined to answer this report."]
    if response.stop_reason == "max_tokens":
        return None, usage, ["The answer was cut off by max_tokens."]

    text = next((block.text for block in response.content if block.type == "text"), "")
    return text, usage, []


def check_answer(text, query_acn, similar_acns):
    """Check the answer parses and that each list cites what it is allowed to.

    The two lists have different rules: a reporter suggestion may cite only
    the report it came from, and an idea from the earlier reports may cite
    only those. Returns the answer and a list of problems; anything with a
    problem is kept in the results file but marked, so a bad answer is
    visible rather than quietly dropped.
    """
    problems = []
    try:
        answer = json.loads(text)
    except (TypeError, json.JSONDecodeError) as error:
        return None, [f"The answer is not valid JSON: {error}"]

    summary = answer.get("summary", "")
    if not isinstance(summary, str) or not summary.strip():
        problems.append("The summary is missing or empty.")

    lists = {
        "reporter_suggestions": {query_acn},
        "ideas_from_similar_reports": set(similar_acns),
    }
    total_ideas = 0

    for list_name, allowed_acns in lists.items():
        ideas = answer.get(list_name, [])
        if not isinstance(ideas, list):
            problems.append(f"{list_name} is not a list.")
            continue
        total_ideas += len(ideas)

        for position, idea in enumerate(ideas, start=1):
            cited = idea.get("source_acns", [])
            if not cited:
                problems.append(f"{list_name} idea {position} cites no ACN.")
                continue
            not_allowed = [acn for acn in cited if int(acn) not in allowed_acns]
            if not_allowed:
                allowed_text = (
                    "this report"
                    if list_name == "reporter_suggestions"
                    else "the earlier reports Claude was given"
                )
                problems.append(
                    f"{list_name} idea {position} cites {not_allowed}, "
                    f"which is not {allowed_text}."
                )

    if total_ideas == 0 and not str(answer.get("no_ideas_reason", "")).strip():
        problems.append("Both lists are empty and no reason was given.")

    return answer, problems


def choose_reports(reports):
    """Pick the escape-slide reports and the random reports to run on."""
    from_year = reports[reports["incident_year"] == EVALUATION_YEAR]

    mentions_slide = from_year["narrative_text"].str.contains(
        DOOR_SLIDE_PATTERN, na=False
    )
    slide_reports = from_year[mentions_slide].sample(
        n=SAMPLE_SIZE_PER_GROUP, random_state=RANDOM_SEED
    )
    # Drawn from the reports that are not already in the first group, so the
    # two groups never describe the same report.
    random_reports = from_year.drop(slide_reports.index).sample(
        n=SAMPLE_SIZE_PER_GROUP, random_state=RANDOM_SEED
    )
    return [("escape slide", slide_reports), ("random", random_reports)]


def load_family_mapping():
    """Return {anomaly label: anomaly family} from the reference CSV."""
    import csv

    with open(FAMILY_MAPPING_FILE, encoding="utf-8", newline="") as handle:
        return {
            row["anomaly_label"]: row["anomaly_family"] for row in csv.DictReader(handle)
        }


def families_of(report, mapping):
    """Return the anomaly families one report belongs to.

    A report can carry several anomaly labels from different families, so it
    can belong to more than one. An unmapped label is an error rather than a
    skip: it would mean the reference file is older than the data, and the
    family it belongs to would be quietly short of reports.
    """
    cell = report.get("anomaly_cell")
    if not isinstance(cell, str):
        return []
    families = []
    for raw_label in cell.split(VALUE_SEPARATOR):
        label = raw_label.strip()
        if not label:
            continue
        if label not in mapping:
            raise ValueError(
                f"anomaly label {label!r} is missing from {FAMILY_MAPPING_FILE.name}. "
                "Rerun build_anomaly_families.py."
            )
        family = mapping[label]
        if family not in families:
            families.append(family)
    return families


def choose_reports_by_family(reports):
    """Pick REPORTS_PER_FAMILY reports from each anomaly family, with no repeats.

    Families are filled rarest first. A report can belong to several families,
    so whoever picks first takes it; going rarest first means a large family
    cannot use up the few reports a small one has to choose from.

    Every family draws from the same seeded generator, so the whole selection
    is reproducible, and a report already taken for an earlier family is
    skipped rather than asked for twice.
    """
    mapping = load_family_mapping()
    from_year = reports[reports["incident_year"] == EVALUATION_YEAR]

    # One list of row positions per family, built in one pass over the year.
    rows_by_family = {}
    for position, (_index, report) in enumerate(from_year.iterrows()):
        for family in families_of(report, mapping):
            rows_by_family.setdefault(family, []).append(position)

    rarest_first = sorted(rows_by_family, key=lambda family: len(rows_by_family[family]))
    generator = random.Random(RANDOM_SEED)

    groups = []
    already_taken = set()
    for family in rarest_first:
        available = [
            position
            for position in rows_by_family[family]
            if position not in already_taken
        ]
        wanted = min(REPORTS_PER_FAMILY, len(available))
        if wanted < REPORTS_PER_FAMILY:
            print(
                f"  note: {family} has only {len(available)} reports left to "
                f"draw from, fewer than {REPORTS_PER_FAMILY}"
            )
        chosen = generator.sample(available, wanted)
        already_taken.update(chosen)
        groups.append((family, from_year.iloc[sorted(chosen)]))

    # Printed and written in the order a reader expects, not the order the
    # draw happened to run in.
    groups.sort(key=lambda group: group[0])
    return groups


def estimate_tokens(report_count):
    """Project the tokens a run will use, from what the first run measured."""
    return (
        report_count * MEASURED_INPUT_TOKENS_PER_REPORT,
        report_count * MEASURED_OUTPUT_TOKENS_PER_REPORT,
    )


def estimate_cost(input_tokens, output_tokens, model):
    """Return the projected dollar cost, or None for a model with no price here."""
    prices = MODEL_PRICES_PER_MILLION.get(model)
    if prices is None:
        return None
    return (
        input_tokens / 1_000_000 * prices["input"]
        + output_tokens / 1_000_000 * prices["output"]
    )


def confirm_before_spending(report_count, model, results_file):
    """Show what the run will send and cost, and wait for a typed y.

    Returns True only if the answer was exactly y. Nothing has been sent to
    the API at the point this is asked.
    """
    input_tokens, output_tokens = estimate_tokens(report_count)
    cost = estimate_cost(input_tokens, output_tokens, model)

    print()
    print("about to send:")
    print(f"  {report_count} reports, one request each")
    print(f"  model {model}, effort {EFFORT}")
    print(f"  writing to {results_file}")
    print()
    print(f"estimated {input_tokens:,} input tokens and {output_tokens:,} output tokens")
    print(
        f"  (from the first run: {MEASURED_INPUT_TOKENS_PER_REPORT:,} in and "
        f"{MEASURED_OUTPUT_TOKENS_PER_REPORT} out per report)"
    )
    if cost is not None:
        print(f"estimated cost at list prices: ${cost:.2f}")
    if model != MEASURED_WITH_MODEL:
        print()
        print(
            f"  CAUTION: those rates were measured on {MEASURED_WITH_MODEL}, not "
            f"{model}."
        )
        print(
            "  This model thinks before it answers and those thinking tokens are "
            "billed as output, so the real output count will be higher than the "
            "estimate above. Treat the cost as a floor."
        )
    print()

    answer = input("type y to continue: ").strip()
    return answer == "y"


def print_answer(record):
    """Print one report's summary and both lists, with the ACNs behind each."""
    print()
    print(
        f"--- ACN {record['acn']:,}  {record['incident_date']}  "
        f"[{record['group']}] ---"
    )
    if record["problems"]:
        print("  REJECTED:")
        for problem in record["problems"]:
            print(f"    {problem}")
        if record["answer"] is None:
            return

    answer = record["answer"]
    print("  summary:")
    print(
        textwrap.fill(
            answer["summary"], width=92, initial_indent="    ", subsequent_indent="    "
        )
    )

    total_ideas = 0
    for list_name, heading in (
        ("reporter_suggestions", "what this reporter said would help"),
        ("ideas_from_similar_reports", "from the earlier similar reports"),
    ):
        ideas = answer.get(list_name, [])
        total_ideas += len(ideas)
        if not ideas:
            print(f"  {heading}: none")
            continue
        print(f"  {heading} ({len(ideas)}):")
        for idea in ideas:
            citations = ", ".join(
                f"ACN {int(acn):,}" for acn in idea["source_acns"]
            )
            print(
                textwrap.fill(
                    idea["idea"],
                    width=92,
                    initial_indent="    - ",
                    subsequent_indent="      ",
                )
            )
            print(f"      from {citations}")

    if total_ideas == 0:
        print(
            textwrap.fill(
                answer.get("no_ideas_reason") or "(no reason given)",
                width=92,
                initial_indent="    ",
                subsequent_indent="    ",
            )
        )


def dataset_for(mode, model):
    """Return the dataset name a run writes to, from its mode and model.

    The by-family run has one home whichever model it uses, because the model
    is recorded inside the file. The ten-report run keeps "sample" on its
    default model and gets its own file on any other, so a comparison run can
    never overwrite the numbers the README quotes.
    """
    if mode == "by-family":
        return "by-family"
    if model == DEFAULT_MODELS["sample"]:
        return "sample"
    return f"sample-{MODEL_SHORT_NAMES[model]}"


def parse_arguments():
    """Read the mode and the model from the command line."""
    parser = argparse.ArgumentParser(
        description=(
            "Ask Claude what earlier similar reports suggest could prevent a "
            "report's event."
        )
    )
    parser.add_argument(
        "mode",
        nargs="?",
        default="sample",
        choices=["sample", "by-family"],
        help=(
            "sample: 5 escape-slide and 5 random reports from "
            f"{EVALUATION_YEAR} (the default). "
            f"by-family: {REPORTS_PER_FAMILY} reports from each anomaly family."
        ),
    )
    parser.add_argument(
        "--model",
        choices=sorted(MODEL_SHORT_NAMES),
        help="Which model answers. Defaults to Haiku for sample, Opus for by-family.",
    )
    arguments = parser.parse_args()
    if arguments.model is None:
        arguments.model = DEFAULT_MODELS[arguments.mode]
    return arguments


if __name__ == "__main__":
    arguments = parse_arguments()
    model = arguments.model
    dataset = dataset_for(arguments.mode, model)
    results_file = RESULTS_FOLDER / DATASETS[dataset]["ideas"]

    reports, _vectorizer, _document_vectors = get_index()
    print(f"indexed {len(reports):,} reports")
    print(f"mode {arguments.mode}, dataset {dataset}")

    if arguments.mode == "by-family":
        groups = choose_reports_by_family(reports)
    else:
        groups = choose_reports(reports)
    report_count = sum(len(group) for _name, group in groups)

    print()
    print(f"{len(groups)} groups:")
    for group_name, group in groups:
        print(f"  {len(group):>3} reports  {group_name}")

    if not confirm_before_spending(report_count, model, results_file):
        print("stopped. Nothing was sent and no file was written.")
        raise SystemExit(0)

    print()
    print(f"model {model}, effort {EFFORT}, no temperature (see the comment)")

    client = make_client()
    records = []
    total_input_tokens = 0
    total_output_tokens = 0

    for group_name, group in groups:
        for _index, report in group.iterrows():
            similar = find_similar_reports(
                report["narrative_text"],
                top_k=DEFAULT_TOP_K,
                exclude_acn=report["acn"],
                before_acn=report["acn"],
            )
            # The search returns the columns needed for a citation; the
            # narratives are taken from the indexed reports themselves.
            similar = similar.merge(
                reports[["acn", "narrative_text"]], on="acn", how="left"
            )
            allowed_acns = {int(acn) for acn in similar["acn"]}

            question = build_question(report, similar)
            text, usage, problems = ask_claude(client, question, model)
            total_input_tokens += usage["input_tokens"]
            total_output_tokens += usage["output_tokens"]

            answer = None
            if text is not None:
                answer, check_problems = check_answer(
                    text, int(report["acn"]), allowed_acns
                )
                problems = problems + check_problems

            record = {
                "acn": int(report["acn"]),
                "incident_date": report["incident_date"],
                "group": group_name,
                "similar_acns": sorted(allowed_acns),
                "answer": answer,
                "problems": problems,
                "usage": usage,
            }
            # The by-family run records which family the report was drawn for,
            # under its own name, so every later step can group by it without
            # having to know that "group" happens to hold a family here.
            if arguments.mode == "by-family":
                record["family"] = group_name
            records.append(record)
            print_answer(records[-1])

    accepted = [record for record in records if not record["problems"]]
    print()
    print(f"{len(accepted)} of {len(records)} answers passed every check")
    print(
        f"{total_input_tokens:,} input tokens, {total_output_tokens:,} output tokens"
    )
    estimated_cost = estimate_cost(total_input_tokens, total_output_tokens, model)
    if estimated_cost is not None:
        print(f"about ${estimated_cost:.2f} at list prices")

    results_file.parent.mkdir(exist_ok=True)
    results_file.write_text(
        json.dumps(
            {
                "dataset": dataset,
                "mode": arguments.mode,
                "model": model,
                "effort": EFFORT,
                "similar_reports_per_question": DEFAULT_TOP_K,
                "random_seed": RANDOM_SEED,
                "accepted": len(accepted),
                "total": len(records),
                "usage": {
                    "input_tokens": total_input_tokens,
                    "output_tokens": total_output_tokens,
                },
                "reports": records,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"wrote {results_file}")
