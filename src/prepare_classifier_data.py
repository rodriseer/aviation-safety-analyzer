"""Check what a text classifier could be trained on, before building one.

Reads from PostgreSQL only and writes nothing. The plan it is checking is to
learn each report's primary problem from the narrative the reporter wrote,
training on 2024 and testing on 2025.
"""

import re

import pandas as pd
from sqlalchemy import text

from load_to_postgres import REPORTS_TABLE_NAME, make_database_engine

LABEL_COLUMN = "assessments_primary_problem"

# ASRS's analysts use this when they cannot say what the problem was, so it
# cannot be a class a model learns.
EXCLUDED_LABELS = {"Ambiguous"}

TRAINING_YEAR = 2024
TESTING_YEAR = 2025
STUDY_YEARS = (TRAINING_YEAR, TESTING_YEAR)

# A class with fewer training reports than this cannot be learned or measured
# reliably, however good the model is, so its reports are folded into one
# "Other" class instead of being thrown away.
MIN_TRAINING_REPORTS = 50
OTHER_LABEL = "Other"

# Only the reporter's own text. A synopsis is written afterwards by an ASRS
# analyst, who has already decided the problem, so training on it would leak
# the answer. A callback is a later phone conversation, not part of the report.
EXCLUDED_TEXT_WORDS = ("synopsis", "callback")

WORD_PATTERN = re.compile(r"\S+")


def find_narrative_columns(connection):
    """Return the reporter-written narrative columns, newest schema first."""
    all_columns = connection.execute(
        text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name = :table ORDER BY ordinal_position"
        ),
        {"table": REPORTS_TABLE_NAME},
    ).scalars().all()

    narrative_columns = [
        column
        for column in all_columns
        if "narrative" in column
        and not any(word in column for word in EXCLUDED_TEXT_WORDS)
    ]
    excluded_columns = [
        column
        for column in all_columns
        if any(word in column for word in EXCLUDED_TEXT_WORDS)
    ]

    if not narrative_columns:
        raise ValueError(
            f"No narrative column found in {REPORTS_TABLE_NAME}. "
            "Has the table been loaded?"
        )
    return narrative_columns, excluded_columns


def fetch_reports(connection, narrative_columns):
    """Read the label and every narrative column, for the two study years."""
    selected = ", ".join(narrative_columns)
    return pd.read_sql(
        text(
            f"SELECT acn, incident_year, {LABEL_COLUMN} AS primary_problem, {selected} "
            f"FROM {REPORTS_TABLE_NAME} WHERE incident_year = ANY(:years)"
        ),
        connection,
        params={"years": list(STUDY_YEARS)},
    )


def add_narrative_text(reports, narrative_columns):
    """Join the narrative columns into the one piece of text a model would read."""
    prepared = reports.copy()
    joined = prepared[narrative_columns[0]].fillna("")
    for column in narrative_columns[1:]:
        joined = joined + " " + prepared[column].fillna("")

    prepared["narrative_text"] = joined.str.strip()
    prepared["word_count"] = prepared["narrative_text"].apply(
        lambda value: len(WORD_PATTERN.findall(value))
    )
    return prepared


def add_usable_label(reports):
    """Mark the reports whose label a model could actually learn."""
    labelled = reports.copy()
    label = labelled["primary_problem"].fillna("").str.strip()
    labelled["primary_problem"] = label
    labelled["has_usable_label"] = (label != "") & ~label.isin(EXCLUDED_LABELS)
    return labelled


def fold_small_classes(reports):
    """Replace the labels that are too rare in the training year with "Other".

    Which classes are rare is decided on the training year alone. Letting the
    test year have a say would be letting the model's exam set its own
    syllabus.
    """
    training_counts = reports.loc[
        reports["incident_year"] == TRAINING_YEAR, "primary_problem"
    ].value_counts()
    kept_labels = set(training_counts[training_counts >= MIN_TRAINING_REPORTS].index)

    folded = reports.copy()
    folded["label"] = folded["primary_problem"].where(
        folded["primary_problem"].isin(kept_labels), OTHER_LABEL
    )
    return folded


def load_classifier_data():
    """Return the training table (2024) and the testing table (2025).

    Each table holds one row per report: acn, the narrative text a model reads,
    and the label it should predict.
    """
    engine = make_database_engine()
    with engine.connect() as connection:
        # PostgreSQL itself refuses any write for the rest of this transaction.
        connection.execute(text("SET TRANSACTION READ ONLY"))
        narrative_columns, _excluded_columns = find_narrative_columns(connection)
        reports = fetch_reports(connection, narrative_columns)

    reports = add_usable_label(add_narrative_text(reports, narrative_columns))
    usable = reports[reports["has_usable_label"] & (reports["word_count"] > 0)]
    usable = fold_small_classes(usable)

    tables = []
    for year in STUDY_YEARS:
        year_table = usable.loc[
            usable["incident_year"] == year, ["acn", "narrative_text", "label"]
        ]
        tables.append(
            year_table.rename(columns={"narrative_text": "text"}).reset_index(drop=True)
        )
    return tables[0], tables[1]


def print_label_counts(reports):
    """Count the usable labels in each year, flagging the small classes."""
    usable = reports[reports["has_usable_label"]]
    counts = (
        usable.groupby(["primary_problem", "incident_year"])["acn"]
        .nunique()
        .unstack(fill_value=0)
    )
    for year in STUDY_YEARS:
        if year not in counts.columns:
            counts[year] = 0
    counts = counts[list(STUDY_YEARS)].sort_values(TRAINING_YEAR, ascending=False)

    header = (
        f"{'primary problem':<42} {TRAINING_YEAR:>8} {TESTING_YEAR:>8} {'':>6}"
    )
    print(header)
    print("-" * len(header))
    for problem, row in counts.iterrows():
        flag = "<50" if row[TRAINING_YEAR] < MIN_TRAINING_REPORTS else ""
        print(f"{problem:<42} {row[TRAINING_YEAR]:>8,} {row[TESTING_YEAR]:>8,} {flag:>6}")
    print("-" * len(header))
    print(
        f"{'TOTAL':<42} {counts[TRAINING_YEAR].sum():>8,} "
        f"{counts[TESTING_YEAR].sum():>8,}"
    )
    return counts


def print_narrative_lengths(reports):
    """Report how long the narratives are and how many are missing."""
    header = f"{'year':<6} {'reports':>9} {'empty':>7} {'median words':>14} {'95th pct':>10}"
    print(header)
    print("-" * len(header))
    for year in STUDY_YEARS:
        year_reports = reports[reports["incident_year"] == year]
        with_text = year_reports[year_reports["word_count"] > 0]
        print(
            f"{year:<6} {len(year_reports):>9,} "
            f"{int((year_reports['word_count'] == 0).sum()):>7,} "
            f"{with_text['word_count'].median():>14,.0f} "
            f"{with_text['word_count'].quantile(0.95):>10,.0f}"
        )
    print("-" * len(header))
    print("Lengths cover the reports that have a narrative; empty ones are counted separately.")


if __name__ == "__main__":
    engine = make_database_engine()
    with engine.connect() as connection:
        # PostgreSQL itself refuses any write for the rest of this transaction.
        connection.execute(text("SET TRANSACTION READ ONLY"))
        narrative_columns, excluded_columns = find_narrative_columns(connection)
        reports = fetch_reports(connection, narrative_columns)

    print("=== 1. narrative columns ===")
    print("reporter-written text, used as the model's input:")
    for column in narrative_columns:
        print(f"  {column}")
    print("text columns deliberately left out:")
    for column in excluded_columns:
        print(f"  {column}")
    print()

    reports = add_usable_label(add_narrative_text(reports, narrative_columns))

    print(f"=== 2. reports per {LABEL_COLUMN}, missing and {sorted(EXCLUDED_LABELS)} left out ===")
    counts = print_label_counts(reports)
    print()

    print(f"=== 3. classes with fewer than {MIN_TRAINING_REPORTS} reports in {TRAINING_YEAR} ===")
    small_classes = counts[counts[TRAINING_YEAR] < MIN_TRAINING_REPORTS]
    if small_classes.empty:
        print(f"none: every class has at least {MIN_TRAINING_REPORTS} training reports")
    else:
        for problem, row in small_classes.iterrows():
            print(
                f"  {problem:<42} {row[TRAINING_YEAR]:>4,} in {TRAINING_YEAR}, "
                f"{row[TESTING_YEAR]:>4,} in {TESTING_YEAR}"
            )
    print()

    print("=== 4. narrative length ===")
    print_narrative_lengths(reports)
    print()

    print("=== 5. how much data a model would get ===")
    usable = reports[reports["has_usable_label"] & (reports["word_count"] > 0)]
    for year, role in ((TRAINING_YEAR, "training"), (TESTING_YEAR, "testing")):
        year_reports = reports[reports["incident_year"] == year]
        year_usable = usable[usable["incident_year"] == year]
        print(
            f"  {role:<9} ({year}): {len(year_usable):>5,} of {len(year_reports):,} reports "
            f"have both a usable label and a narrative "
            f"({len(year_usable) / len(year_reports) * 100:.1f}%)"
        )
    print(f"  classes      : {len(counts)}")
    print()

    print(f"=== 6. classes after folding anything under {MIN_TRAINING_REPORTS} into {OTHER_LABEL!r} ===")
    folded = fold_small_classes(usable)
    folded_counts = (
        folded.groupby(["label", "incident_year"])["acn"].nunique().unstack(fill_value=0)
    )
    folded_counts = folded_counts[list(STUDY_YEARS)].sort_values(
        TRAINING_YEAR, ascending=False
    )
    header = f"{'label':<42} {TRAINING_YEAR:>8} {TESTING_YEAR:>8}"
    print(header)
    print("-" * len(header))
    for label, row in folded_counts.iterrows():
        print(f"{label:<42} {row[TRAINING_YEAR]:>8,} {row[TESTING_YEAR]:>8,}")
    print("-" * len(header))
    print(f"{len(folded_counts)} classes a model would learn")
