"""Break down the two anomaly families whose share of reports rose in 2025.

Answers three questions, reading from PostgreSQL only and writing nothing:
  1. which label inside Flight Deck / Cabin / Aircraft Event drove its rise,
  2. which flight phases the speed deviations happen in,
  3. whether either rise is spread across the months or comes from one spike.
"""

from pathlib import Path

import pandas as pd
from sqlalchemy import text

from clean_asrs import ANOMALY_COLUMN, STUDY_MONTHS, VALUE_SEPARATOR
from load_to_postgres import REPORTS_TABLE_NAME, make_database_engine, to_sql_column_name

PROJECT_FOLDER = Path(__file__).resolve().parent.parent
FAMILY_MAPPING_FILE = PROJECT_FOLDER / "reference" / "anomaly_families.csv"

ANOMALY_SQL_COLUMN = to_sql_column_name(ANOMALY_COLUMN)
FLIGHT_PHASE_SQL_COLUMN = "aircraft_1_flight_phase"

# The two years the trend analysis compares: both were tagged after the ASRS
# coding change, so they are the only pair that can be compared (see
# check_coding_change.py).
COMPARISON_YEARS = (2024, 2025)
FIRST_YEAR, LAST_YEAR = COMPARISON_YEARS

# The two families whose share of reports rose significantly between them.
LABEL_BREAKDOWN_FAMILY = "Flight Deck / Cabin / Aircraft Event"
PHASE_BREAKDOWN_FAMILY = "Deviation - Speed"
RISING_FAMILIES = [LABEL_BREAKDOWN_FAMILY, PHASE_BREAKDOWN_FAMILY]

MONTH_NAMES = {
    1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr", 5: "May",
    6: "Jun", 7: "Jul", 8: "Aug", 9: "Sep",
}

MISSING_VALUE_LABEL = "(none recorded)"


def fetch_reports():
    """Read one row per report, with the two multi-value cells left whole."""
    engine = make_database_engine()
    with engine.connect() as connection:
        # PostgreSQL itself refuses any write for the rest of this transaction.
        connection.execute(text("SET TRANSACTION READ ONLY"))
        reports = pd.read_sql(
            text(
                f"SELECT acn, incident_year, incident_month, "
                f"{ANOMALY_SQL_COLUMN} AS anomaly_cell, "
                f"{FLIGHT_PHASE_SQL_COLUMN} AS flight_phase_cell "
                f"FROM {REPORTS_TABLE_NAME} "
                # = ANY of an array, rather than IN, because the compared years
                # travel as one list parameter instead of being written into the
                # query text.
                f"WHERE incident_year = ANY(:years)"
            ),
            connection,
            params={"years": list(COMPARISON_YEARS)},
        )
    return reports


def split_cell_into_rows(reports, cell_column, value_column):
    """Turn one cell holding several values into one row per value.

    Reports whose cell is empty are kept, with a value of MISSING_VALUE_LABEL,
    so they are never silently dropped from a count.
    """
    split = reports.copy()
    split[value_column] = split[cell_column].fillna("").str.split(VALUE_SEPARATOR)
    split = split.explode(value_column)
    split[value_column] = split[value_column].str.strip()
    split.loc[split[value_column] == "", value_column] = MISSING_VALUE_LABEL
    return split.drop(columns=[cell_column])


def add_families(anomaly_rows):
    """Attach each anomaly label's family, refusing to continue if any is unmapped."""
    mapping = pd.read_csv(FAMILY_MAPPING_FILE)[["anomaly_label", "anomaly_family"]]
    labelled = anomaly_rows.merge(mapping, on="anomaly_label", how="left")

    unmapped = sorted(
        labelled.loc[
            labelled["anomaly_family"].isna()
            & (labelled["anomaly_label"] != MISSING_VALUE_LABEL),
            "anomaly_label",
        ].unique()
    )
    if unmapped:
        raise ValueError(
            f"{len(unmapped)} anomaly labels are missing from {FAMILY_MAPPING_FILE.name}: "
            f"{unmapped}. Rerun build_anomaly_families.py."
        )
    return labelled


def build_year_comparison(rows, value_column, bases_per_year):
    """Count reports per value per year, and turn the counts into shares.

    Reports are counted with nunique, so a report listing a value twice counts
    once. bases_per_year gives the denominator for each year.
    """
    table_rows = []
    for value in sorted(rows[value_column].unique()):
        value_rows = rows[rows[value_column] == value]
        row = {value_column: value}
        for year in COMPARISON_YEARS:
            reports = value_rows.loc[value_rows["incident_year"] == year, "acn"].nunique()
            row[f"reports_{year}"] = reports
            row[f"share_{year}"] = reports / bases_per_year[year] * 100
        row["change_points"] = row[f"share_{LAST_YEAR}"] - row[f"share_{FIRST_YEAR}"]
        table_rows.append(row)

    table = pd.DataFrame(table_rows)
    return table.sort_values(
        [f"reports_{LAST_YEAR}", value_column], ascending=[False, True]
    )


def print_year_comparison(table, value_column, heading_width, total_row=None):
    """Print one row per value: both years' counts and shares, and the change."""
    header = (
        f"{value_column:<{heading_width}} "
        f"{str(FIRST_YEAR) + ' reports':>13} {str(FIRST_YEAR) + ' share':>12} "
        f"{str(LAST_YEAR) + ' reports':>13} {str(LAST_YEAR) + ' share':>12} "
        f"{'change':>8}"
    )
    print(header)
    print("-" * len(header))

    for _index, row in table.iterrows():
        print(
            f"{str(row[value_column])[:heading_width]:<{heading_width}} "
            f"{row[f'reports_{FIRST_YEAR}']:>13,} {row[f'share_{FIRST_YEAR}']:>11.1f}% "
            f"{row[f'reports_{LAST_YEAR}']:>13,} {row[f'share_{LAST_YEAR}']:>11.1f}% "
            f"{row['change_points']:>+7.1f}p"
        )

    if total_row is not None:
        print("-" * len(header))
        print(
            f"{total_row[value_column][:heading_width]:<{heading_width}} "
            f"{total_row[f'reports_{FIRST_YEAR}']:>13,} "
            f"{total_row[f'share_{FIRST_YEAR}']:>11.1f}% "
            f"{total_row[f'reports_{LAST_YEAR}']:>13,} "
            f"{total_row[f'share_{LAST_YEAR}']:>11.1f}% "
            f"{total_row['change_points']:>+7.1f}p"
        )


def build_family_total_row(report_families, family, reports_per_year, value_column):
    """Build the family's own figures, counting each report once however many labels it has."""
    family_rows = report_families[report_families["anomaly_family"] == family]
    row = {value_column: "FAMILY (any label)"}
    for year in COMPARISON_YEARS:
        reports = family_rows.loc[family_rows["incident_year"] == year, "acn"].nunique()
        row[f"reports_{year}"] = reports
        row[f"share_{year}"] = reports / reports_per_year[year] * 100
    row["change_points"] = row[f"share_{LAST_YEAR}"] - row[f"share_{FIRST_YEAR}"]
    return row


def print_month_comparison(report_families, family, reports_per_year_month):
    """Print the family's share of each month's reports, for both years."""
    family_rows = report_families[report_families["anomaly_family"] == family]
    header = (
        f"{'month':<7} "
        f"{str(FIRST_YEAR) + ' reports':>13} {str(FIRST_YEAR) + ' share':>12} "
        f"{str(LAST_YEAR) + ' reports':>13} {str(LAST_YEAR) + ' share':>12} "
        f"{'change':>8}"
    )
    print(header)
    print("-" * len(header))

    for month in STUDY_MONTHS:
        month_rows = family_rows[family_rows["incident_month"] == month]
        counts = {}
        shares = {}
        for year in COMPARISON_YEARS:
            counts[year] = month_rows.loc[
                month_rows["incident_year"] == year, "acn"
            ].nunique()
            shares[year] = counts[year] / reports_per_year_month[(year, month)] * 100
        print(
            f"{MONTH_NAMES[month]:<7} "
            f"{counts[FIRST_YEAR]:>13,} {shares[FIRST_YEAR]:>11.1f}% "
            f"{counts[LAST_YEAR]:>13,} {shares[LAST_YEAR]:>11.1f}% "
            f"{shares[LAST_YEAR] - shares[FIRST_YEAR]:>+7.1f}p"
        )


if __name__ == "__main__":
    reports = fetch_reports()

    reports_per_year = reports.groupby("incident_year")["acn"].nunique().to_dict()
    reports_per_year_month = (
        reports.groupby(["incident_year", "incident_month"])["acn"].nunique().to_dict()
    )

    print("reports per year (the base of the shares below):")
    for year in COMPARISON_YEARS:
        print(f"  {year}: {reports_per_year[year]:,}")
    print()

    anomaly_rows = add_families(
        split_cell_into_rows(reports, "anomaly_cell", "anomaly_label")
    )
    # One row per report per family: a report naming two labels from the same
    # family belongs to that family once.
    report_families = anomaly_rows.drop_duplicates(subset=["acn", "anomaly_family"])

    print(f"=== 1. labels inside {LABEL_BREAKDOWN_FAMILY} ===")
    print("share of all reports that year")
    print()
    family_labels = anomaly_rows[
        anomaly_rows["anomaly_family"] == LABEL_BREAKDOWN_FAMILY
    ].copy()
    # Every label in a family starts with the family's own name, which the
    # heading above already gives: drop it so the part that differs is readable.
    family_labels["label_in_family"] = (
        family_labels["anomaly_label"]
        .str.removeprefix(LABEL_BREAKDOWN_FAMILY)
        .str.strip()
    )
    label_table = build_year_comparison(
        family_labels, "label_in_family", reports_per_year
    )
    print_year_comparison(
        label_table,
        "label_in_family",
        heading_width=34,
        total_row=build_family_total_row(
            report_families, LABEL_BREAKDOWN_FAMILY, reports_per_year, "label_in_family"
        ),
    )
    print()
    print(
        "The labels add up to a little more than the family row: a report can "
        "carry two labels from the same family, and the family row counts it once."
    )
    print()

    print(f"=== 2. flight phase of reports with {PHASE_BREAKDOWN_FAMILY} ===")
    speed_reports = report_families.loc[
        report_families["anomaly_family"] == PHASE_BREAKDOWN_FAMILY, "acn"
    ]
    speed_only = reports[reports["acn"].isin(speed_reports)]
    speed_per_year = speed_only.groupby("incident_year")["acn"].nunique().to_dict()
    print(
        f"share of the speed-deviation reports in that year "
        f"({FIRST_YEAR}: {speed_per_year[FIRST_YEAR]:,}, "
        f"{LAST_YEAR}: {speed_per_year[LAST_YEAR]:,})"
    )
    print()
    phase_rows = split_cell_into_rows(
        speed_only, "flight_phase_cell", "flight_phase"
    )
    phase_table = build_year_comparison(phase_rows, "flight_phase", speed_per_year)
    print_year_comparison(phase_table, "flight_phase", heading_width=28)
    print()
    print(
        "A report can name several phases, so the shares add up to more than 100%. "
        f"{MISSING_VALUE_LABEL} counts reports with an empty flight phase column."
    )
    print()

    print("=== 3. share by incident month ===")
    for family in RISING_FAMILIES:
        print()
        print(f"{family}, share of that month's reports")
        print_month_comparison(report_families, family, reports_per_year_month)
