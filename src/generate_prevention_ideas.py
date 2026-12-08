"""Ask Claude what a report's nearest earlier reports suggest could prevent it.

For each report, the five most similar reports NASA logged earlier are found
with the TF-IDF search, and Claude is asked for a short summary and prevention
ideas drawn only from those reports, each idea citing the ACNs it came from.
Every answer is checked before it is kept: reading from the database, writing
only to results/.
"""

import json
import os
import random
import textwrap
from pathlib import Path

import anthropic
from dotenv import load_dotenv

from find_similar_reports import (
    DEFAULT_TOP_K,
    find_similar_reports,
    get_index,
)
from inspect_other_unknown import DOOR_SLIDE_PATTERN

PROJECT_FOLDER = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_FOLDER / ".env"
RESULTS_FILE = PROJECT_FOLDER / "results" / "prevention_ideas_sample.json"

# The user asked for this model by name.
MODEL = "claude-haiku-5-5"

# Claude Haiku 5.5 rejects temperature: on this model any non-default sampling
# value is a 400, and from API version 2026-10-21 temperature is refused on
# every model. The run is kept steady instead by constraining the answer to a
# schema and asking for the least elaboration the model offers.
EFFORT = "low"
MAX_TOKENS = 8_000

SAMPLE_SIZE_PER_GROUP = 5
EVALUATION_YEAR = 2025
RANDOM_SEED = 20251207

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


def ask_claude(client, question):
    """Send one request and return the parsed answer and the tokens it used."""
    response = client.messages.create(
        model=MODEL,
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


if __name__ == "__main__":
    client = make_client()
    reports, _vectorizer, _document_vectors = get_index()
    print(f"indexed {len(reports):,} reports")
    print(f"model {MODEL}, effort {EFFORT}, no temperature (see the comment)")

    records = []
    total_input_tokens = 0
    total_output_tokens = 0

    for group_name, group in choose_reports(reports):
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
            text, usage, problems = ask_claude(client, question)
            total_input_tokens += usage["input_tokens"]
            total_output_tokens += usage["output_tokens"]

            answer = None
            if text is not None:
                answer, check_problems = check_answer(
                    text, int(report["acn"]), allowed_acns
                )
                problems = problems + check_problems

            records.append(
                {
                    "acn": int(report["acn"]),
                    "incident_date": report["incident_date"],
                    "group": group_name,
                    "similar_acns": sorted(allowed_acns),
                    "answer": answer,
                    "problems": problems,
                    "usage": usage,
                }
            )
            print_answer(records[-1])

    accepted = [record for record in records if not record["problems"]]
    print()
    print(f"{len(accepted)} of {len(records)} answers passed every check")
    print(
        f"{total_input_tokens:,} input tokens, {total_output_tokens:,} output tokens"
    )

    RESULTS_FILE.parent.mkdir(exist_ok=True)
    RESULTS_FILE.write_text(
        json.dumps(
            {
                "model": MODEL,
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
    print(f"wrote {RESULTS_FILE}")
