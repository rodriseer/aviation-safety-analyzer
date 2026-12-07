"""Map each ASRS anomaly label to its top-level anomaly family.

Reads the loaded reports table and writes reference/anomaly_families.csv.
Nothing is written to the database.
"""

from pathlib import Path

import pandas as pd
from sqlalchemy import text

from clean_asrs import ANOMALY_COLUMN, VALUE_SEPARATOR
from load_to_postgres import REPORTS_TABLE_NAME, make_database_engine, to_sql_column_name

# The top-level anomaly categories of ASRS's own coding taxonomy, as used by
# the Anomaly field of the ASRS Database Online search form and described in
# the ASRS Coding Form:
# https://asrs.arc.nasa.gov/docs/ASRS_Coding_Form.pdf
# Each exported label is one of these followed by its subcategory, for example
# "Deviation - Altitude" plus "Overshoot".
ANOMALY_FAMILIES = [
    "Aircraft Equipment Problem",
    "Airspace Violation",
    "ATC Issue",
    "Conflict",
    "Deviation - Altitude",
    "Deviation - Speed",
    "Deviation - Track / Heading",
    "Deviation / Discrepancy - Procedural",
    "Flight Deck / Cabin / Aircraft Event",
    "Ground Event / Encounter",
    "Ground Excursion",
    "Ground Incursion",
    "Inflight Event / Encounter",
    "No Specific Anomaly Occurred",
]

# Longest first, so a label is claimed by the most specific family that fits.
FAMILIES_LONGEST_FIRST = sorted(ANOMALY_FAMILIES, key=len, reverse=True)

ANOMALY_SQL_COLUMN = to_sql_column_name(ANOMALY_COLUMN)

OUTPUT_FILE = Path(__file__).resolve().parent.parent / "reference" / "anomaly_families.csv"


def family_for_label(anomaly_label):
    """Return the family an anomaly label belongs to, or None if none fits."""
    for family in FAMILIES_LONGEST_FIRST:
        if anomaly_label == family or anomaly_label.startswith(family + " "):
            return family
    return None


def fetch_report_label_pairs(connection):
    """Return one row per report and anomaly label, splitting cells on the separator.

    The export's split severity labels are repaired during cleaning, so the
    separator is the only thing that has to be handled here.
    """
    pairs_query = text(
        f"""
        SELECT acn, btrim(split_value) AS anomaly_label
        FROM {REPORTS_TABLE_NAME},
             unnest(string_to_array({ANOMALY_SQL_COLUMN}, :separator)) AS split_value
        WHERE {ANOMALY_SQL_COLUMN} IS NOT NULL
          AND btrim(split_value) <> ''
        """
    )
    return pd.read_sql(pairs_query, connection, params={"separator": VALUE_SEPARATOR})


def add_families(report_label_pairs):
    """Add an anomaly_family column, refusing to continue if any label is unmapped.

    An unmapped label means ASRS has used a category this script does not know
    about, which would quietly leave reports out of every family total.
    """
    pairs = report_label_pairs.copy()
    pairs["anomaly_family"] = pairs["anomaly_label"].map(family_for_label)

    unmapped_labels = sorted(
        pairs.loc[pairs["anomaly_family"].isna(), "anomaly_label"].unique()
    )
    if unmapped_labels:
        raise ValueError(
            f"{len(unmapped_labels)} anomaly labels belong to no family: "
            f"{unmapped_labels}. Add the missing category to ANOMALY_FAMILIES."
        )
    return pairs


def build_label_table(pairs):
    """Count the reports behind each label, one row per label."""
    label_table = (
        pairs.groupby(["anomaly_label", "anomaly_family"])["acn"].nunique().reset_index()
    )
    label_table.columns = ["anomaly_label", "anomaly_family", "report_count"]
    return label_table.sort_values(
        ["anomaly_family", "report_count", "anomaly_label"],
        ascending=[True, False, True],
    )


def build_family_summary(pairs, total_reports):
    """Count labels and reports per family.

    Reports are counted with nunique rather than by adding up the labels'
    counts: a report carrying two labels from one family belongs to it once.
    """
    summary = (
        pairs.groupby("anomaly_family")
        .agg(labels=("anomaly_label", "nunique"), reports=("acn", "nunique"))
        .sort_values("reports", ascending=False)
    )
    summary["percent_of_reports"] = summary["reports"] / total_reports * 100
    return summary


if __name__ == "__main__":
    engine = make_database_engine()

    # Read-only for the whole transaction, enforced by PostgreSQL itself.
    with engine.connect() as connection:
        connection.execute(text("SET TRANSACTION READ ONLY"))
        report_label_pairs = fetch_report_label_pairs(connection)
        total_reports = connection.execute(
            text(f"SELECT count(*) FROM {REPORTS_TABLE_NAME}")
        ).scalar()

    pairs = add_families(report_label_pairs)
    print(f"{len(pairs):,} report/label pairs from {total_reports:,} reports")
    print(f"every label mapped to one of {len(ANOMALY_FAMILIES)} families")

    label_table = build_label_table(pairs)
    OUTPUT_FILE.parent.mkdir(exist_ok=True)
    label_table.to_csv(OUTPUT_FILE, index=False, lineterminator="\n")
    print(f"wrote {OUTPUT_FILE} with {len(label_table):,} labels")

    family_summary = build_family_summary(pairs, total_reports)
    print()
    print("=== anomaly families ===")
    print(f"{'family':38s} {'labels':>6} {'reports':>8} {'% of reports':>13}")
    for family, row in family_summary.iterrows():
        print(
            f"{family:38s} {int(row.labels):>6} {int(row.reports):>8,} "
            f"{row.percent_of_reports:>12.1f}%"
        )
    print()
    print(
        f"{'TOTAL':38s} {int(family_summary['labels'].sum()):>6} "
        f"{pairs['acn'].nunique():>8,} reports with at least one anomaly"
    )
    print()
    print(
        "Family report counts add up to more than the report total, because a "
        "report can carry anomalies from several families."
    )
