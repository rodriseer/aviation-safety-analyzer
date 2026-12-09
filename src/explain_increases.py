"""Break down the two anomaly families whose share of reports rose in 2025.

Answers three questions, reading from PostgreSQL only and writing nothing:
  1. which label inside Flight Deck / Cabin / Aircraft Event drove its rise,
  2. which flight phases the speed deviations happen in,
  3. whether either rise is spread across the months or comes from one spike.
"""

import textwrap
from pathlib import Path

import matplotlib
import pandas as pd
from sqlalchemy import text

matplotlib.use("Agg")  # Write a file instead of opening a window.
import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator

from clean_asrs import ANOMALY_COLUMN, STUDY_MONTHS, VALUE_SEPARATOR
from load_to_postgres import REPORTS_TABLE_NAME, make_database_engine, to_sql_column_name

# Imported rather than copied, so this chart cannot drift away from the
# trend chart's colors.
from analyze_anomaly_trends import (
    GRID_COLOR,
    SURFACE,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    YEAR_COLORS,
)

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

SPEED_CHART_FILE = PROJECT_FOLDER / "charts" / "speed_deviations_by_month.png"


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


def build_month_share_table(report_families, family, reports_per_year_month):
    """One row per month per year: reports with the label, and their share.

    Built once and used by both the printed table and the chart, so the two
    can never disagree.
    """
    family_rows = report_families[report_families["anomaly_family"] == family]
    rows = []
    for year in COMPARISON_YEARS:
        for month in STUDY_MONTHS:
            in_month = family_rows[
                (family_rows["incident_year"] == year)
                & (family_rows["incident_month"] == month)
            ]
            reports_with_label = in_month["acn"].nunique()
            reports_that_month = reports_per_year_month[(year, month)]
            rows.append(
                {
                    "year": year,
                    "month": month,
                    "reports": reports_with_label,
                    "base": reports_that_month,
                    "share": reports_with_label / reports_that_month * 100,
                }
            )
    return pd.DataFrame(rows)


def print_month_comparison(month_table):
    """Print the family's share of each month's reports, for both years."""
    by_year_month = {(row.year, row.month): row for row in month_table.itertuples()}
    header = (
        f"{'month':<7} "
        f"{str(FIRST_YEAR) + ' reports':>13} {str(FIRST_YEAR) + ' share':>12} "
        f"{str(LAST_YEAR) + ' reports':>13} {str(LAST_YEAR) + ' share':>12} "
        f"{'change':>8}"
    )
    print(header)
    print("-" * len(header))

    for month in STUDY_MONTHS:
        counts = {year: by_year_month[(year, month)].reports for year in COMPARISON_YEARS}
        shares = {year: by_year_month[(year, month)].share for year in COMPARISON_YEARS}
        print(
            f"{MONTH_NAMES[month]:<7} "
            f"{counts[FIRST_YEAR]:>13,} {shares[FIRST_YEAR]:>11.1f}% "
            f"{counts[LAST_YEAR]:>13,} {shares[LAST_YEAR]:>11.1f}% "
            f"{shares[LAST_YEAR] - shares[FIRST_YEAR]:>+7.1f}p"
        )


def build_speed_chart_title(month_table):
    """State the finding in the title, computed from the table being drawn."""
    year_shares = {}
    for year in COMPARISON_YEARS:
        in_year = month_table[month_table["year"] == year]
        year_shares[year] = in_year["reports"].sum() / in_year["base"].sum() * 100

    higher_months = 0
    for month in STUDY_MONTHS:
        shares = {
            year: month_table.loc[
                (month_table["year"] == year) & (month_table["month"] == month),
                "share",
            ].iloc[0]
            for year in COMPARISON_YEARS
        }
        if shares[LAST_YEAR] > shares[FIRST_YEAR]:
            higher_months += 1

    return (
        f"Speed deviations rose from {year_shares[FIRST_YEAR]:.1f}% to "
        f"{year_shares[LAST_YEAR]:.1f}% of reports, and were higher in "
        f"{higher_months} of {len(STUDY_MONTHS)} months"
    )


def draw_speed_chart(month_table):
    """Draw each year's monthly share as its own line, in the trend colors."""
    title = "\n".join(textwrap.wrap(build_speed_chart_title(month_table), width=84))
    title_line_count = title.count("\n") + 1

    # Laid out in inches, so the title block always gets the room it needs and
    # the year labels at the right-hand end always have somewhere to sit.
    figure_width = 12.0
    figure_height = 6.2
    title_block_inches = 0.34 * title_line_count + 0.95
    footer_inches = 1.0
    year_label_inches = 1.15

    figure, axes = plt.subplots(figsize=(figure_width, figure_height))
    figure.patch.set_facecolor(SURFACE)
    axes.set_facecolor(SURFACE)
    figure.subplots_adjust(
        left=0.75 / figure_width,
        right=1 - year_label_inches / figure_width,
        top=1 - title_block_inches / figure_height,
        bottom=footer_inches / figure_height,
    )

    positions = list(range(len(STUDY_MONTHS)))
    for year in COMPARISON_YEARS:
        in_year = month_table[month_table["year"] == year].sort_values("month")
        shares = in_year["share"].to_numpy(dtype=float)
        axes.plot(
            positions,
            shares,
            color=YEAR_COLORS[year],
            linewidth=2,
            marker="o",
            markersize=8,
            zorder=3,
        )
        # The year is written at the end of its own line, which identifies it
        # by name rather than by color alone.
        axes.annotate(
            str(year),
            xy=(positions[-1], shares[-1]),
            xytext=(12, 0),
            textcoords="offset points",
            ha="left",
            va="center",
            fontsize=11.5,
            color=YEAR_COLORS[year],
            weight="bold",
            annotation_clip=False,
        )

    axes.set_xticks(positions)
    axes.set_xticklabels(
        [MONTH_NAMES[month] for month in STUDY_MONTHS],
        fontsize=9.5,
        color=TEXT_SECONDARY,
    )
    axes.set_ylim(0, month_table["share"].max() * 1.25)
    axes.set_xlim(-0.4, len(STUDY_MONTHS) - 0.6)
    axes.set_ylabel("Share of that month's reports", fontsize=10, color=TEXT_SECONDARY)
    # A tick on every whole percent: left to itself matplotlib puts them on
    # half percents, which this formatter would round to repeated labels.
    axes.yaxis.set_major_locator(MultipleLocator(1))
    axes.yaxis.set_major_formatter(lambda value, _position: f"{value:.0f}%")
    axes.tick_params(axis="y", colors=TEXT_SECONDARY, labelsize=9.5)
    axes.tick_params(axis="x", length=0)

    axes.grid(axis="y", color=GRID_COLOR, linewidth=1, zorder=0)
    axes.set_axisbelow(True)
    for side in ("top", "right", "left"):
        axes.spines[side].set_visible(False)
    axes.spines["bottom"].set_color(GRID_COLOR)

    text_left = 0.3 / figure_width
    figure.text(
        text_left,
        1 - 0.33 / figure_height,
        title,
        ha="left",
        va="top",
        fontsize=14.5,
        color=TEXT_PRIMARY,
        weight="bold",
    )
    figure.text(
        text_left,
        1 - (0.33 + 0.33 * title_line_count + 0.1) / figure_height,
        f"Share of each month's reports carrying a {PHASE_BREAKDOWN_FAMILY} label",
        ha="left",
        va="top",
        fontsize=10.5,
        color=TEXT_SECONDARY,
    )
    figure.text(
        text_left,
        0.3 / figure_height,
        "Source: NASA ASRS, Jan to Sep of each year",
        ha="left",
        va="center",
        fontsize=9,
        color=TEXT_SECONDARY,
    )

    SPEED_CHART_FILE.parent.mkdir(exist_ok=True)
    figure.savefig(SPEED_CHART_FILE, dpi=200, facecolor=SURFACE)
    plt.close(figure)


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
    month_tables = {}
    for family in RISING_FAMILIES:
        print()
        print(f"{family}, share of that month's reports")
        month_tables[family] = build_month_share_table(
            report_families, family, reports_per_year_month
        )
        print_month_comparison(month_tables[family])

    print()
    draw_speed_chart(month_tables[PHASE_BREAKDOWN_FAMILY])
    print(f"saved {SPEED_CHART_FILE}")
