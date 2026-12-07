"""Check whether the fall in anomaly labels is a step in processing order.

ACNs are handed out roughly in the order NASA logs reports, so sorting by ACN
and cutting the result into equal-size bins gives a processing clock that is
independent of when the incident happened. A coding change shows up as a step
at one point in that order; a real change in aviation shows up as a slide
spread across many bins.

Reads from PostgreSQL only.
"""

from pathlib import Path

import matplotlib
import pandas as pd
from sqlalchemy import text

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from build_anomaly_families import family_for_label
from clean_asrs import ANOMALY_COLUMN, DATE_COLUMN, VALUE_SEPARATOR
from load_to_postgres import REPORTS_TABLE_NAME, make_database_engine, to_sql_column_name

PROJECT_FOLDER = Path(__file__).resolve().parent.parent
CHART_FILE = PROJECT_FOLDER / "charts" / "coding_change_check.png"

ANOMALY_SQL_COLUMN = to_sql_column_name(ANOMALY_COLUMN)
DATE_SQL_COLUMN = to_sql_column_name(DATE_COLUMN)

PROCEDURAL_FAMILY = "Deviation / Discrepancy - Procedural"
BIN_COUNT = 24

SERIES_COLOR = "#257de0"
TEXT_PRIMARY = "#191919"
TEXT_SECONDARY = "#666666"
SURFACE = "#ffffff"
GRID_COLOR = "#e4e4e4"


def fetch_reports():
    """Read one row per report, with its anomaly labels already counted."""
    engine = make_database_engine()
    with engine.connect() as connection:
        connection.execute(text("SET TRANSACTION READ ONLY"))
        reports = pd.read_sql(
            text(
                f"SELECT acn, incident_year, {DATE_SQL_COLUMN} AS incident_date, "
                f"{ANOMALY_SQL_COLUMN} AS anomaly_cell FROM {REPORTS_TABLE_NAME}"
            ),
            connection,
        )

    def labels_of(cell):
        if not isinstance(cell, str):
            return []
        return [part.strip() for part in cell.split(VALUE_SEPARATOR) if part.strip()]

    reports["anomaly_labels"] = reports["anomaly_cell"].map(labels_of)
    reports["label_count"] = reports["anomaly_labels"].map(len)
    reports["procedural_labels"] = reports["anomaly_labels"].map(
        lambda labels: sum(family_for_label(label) == PROCEDURAL_FAMILY for label in labels)
    )
    reports["mentions_procedural"] = reports["procedural_labels"] > 0
    return reports.sort_values("acn").reset_index(drop=True)


def summarise(group):
    """Summarise one group of reports."""
    return pd.Series(
        {
            "first_acn": int(group["acn"].min()),
            "last_acn": int(group["acn"].max()),
            "first_date": int(group["incident_date"].min()),
            "last_date": int(group["incident_date"].max()),
            "reports": len(group),
            "labels_per_report": group["label_count"].mean(),
            "procedural_pct_of_reports": group["mentions_procedural"].mean() * 100,
            "procedural_pct_of_labels": (
                group["procedural_labels"].sum() / group["label_count"].sum() * 100
            ),
        }
    )


def build_bin_table(reports):
    """Cut the reports into equal-size bins in ACN order and summarise each."""
    reports = reports.copy()
    reports["acn_bin"] = pd.qcut(
        reports["acn"].rank(method="first"), BIN_COUNT, labels=range(1, BIN_COUNT + 1)
    )
    return reports.groupby("acn_bin", observed=True).apply(
        summarise, include_groups=False
    )


def print_bin_table(bin_table):
    header = (
        f"{'bin':>3} {'ACN range':>19} {'incident dates':>17} {'reports':>8} "
        f"{'labels/report':>14} {'proc % reports':>15} {'proc % labels':>14}"
    )
    print(header)
    print("-" * len(header))
    for bin_number, row in bin_table.iterrows():
        acn_range = f"{int(row['first_acn'])}-{int(row['last_acn'])}"
        date_range = f"{int(row['first_date'])}-{int(row['last_date'])}"
        print(
            f"{bin_number:>3} {acn_range:>19} {date_range:>17} {int(row['reports']):>8} "
            f"{row['labels_per_report']:>14.2f} {row['procedural_pct_of_reports']:>14.1f}% "
            f"{row['procedural_pct_of_labels']:>13.1f}%"
        )


def print_median_split(reports, year):
    """Compare the earlier and later half of one incident year, split at its median ACN."""
    year_reports = reports[reports["incident_year"] == year]
    median_acn = year_reports["acn"].median()
    halves = {
        "earlier half": year_reports[year_reports["acn"] <= median_acn],
        "later half": year_reports[year_reports["acn"] > median_acn],
    }

    print(f"incident year {year}: {len(year_reports):,} reports, median ACN {int(median_acn):,}")
    print(
        f"  {'half':14} {'reports':>8} {'labels/report':>14} "
        f"{'proc % reports':>15} {'proc % labels':>14}"
    )
    summaries = {}
    for half_name, half in halves.items():
        summary = summarise(half)
        summaries[half_name] = summary
        print(
            f"  {half_name:14} {int(summary['reports']):>8} "
            f"{summary['labels_per_report']:>14.2f} "
            f"{summary['procedural_pct_of_reports']:>14.1f}% "
            f"{summary['procedural_pct_of_labels']:>13.1f}%"
        )
    earlier, later = summaries["earlier half"], summaries["later half"]
    print(
        f"  change        {'':>8} "
        f"{later['labels_per_report'] - earlier['labels_per_report']:>+14.2f} "
        f"{later['procedural_pct_of_reports'] - earlier['procedural_pct_of_reports']:>+14.1f}p "
        f"{later['procedural_pct_of_labels'] - earlier['procedural_pct_of_labels']:>+13.1f}p"
    )


def draw_chart(bin_table):
    """Plot labels per report against ACN bin, to show a step or a slide."""
    figure_width, figure_height = 12.0, 6.6
    figure, axes = plt.subplots(figsize=(figure_width, figure_height))
    figure.patch.set_facecolor(SURFACE)
    axes.set_facecolor(SURFACE)
    figure.subplots_adjust(left=0.07, right=0.985, top=0.80, bottom=0.14)

    bin_numbers = list(bin_table.index)
    axes.plot(
        bin_numbers,
        bin_table["labels_per_report"],
        color=SERIES_COLOR,
        linewidth=2,
        marker="o",
        markersize=8,
        zorder=3,
    )

    # Mark where the incident dates in a bin first reach each later year, to
    # show how processing order lines up with incident year.
    for year in (2024, 2025):
        crossing = bin_table[bin_table["last_date"] >= year * 100]
        if not crossing.empty:
            first_bin = crossing.index[0]
            axes.axvline(
                first_bin - 0.5, color=TEXT_SECONDARY, linewidth=1, linestyle="--", zorder=2
            )
            axes.text(
                first_bin - 0.4,
                axes.get_ylim()[1],
                f" first bin reaching {year} incidents",
                color=TEXT_SECONDARY,
                fontsize=9,
                va="top",
            )

    axes.set_xlabel(
        f"Reports in ACN order, cut into {BIN_COUNT} equal-size bins (oldest first)",
        fontsize=10,
        color=TEXT_SECONDARY,
    )
    axes.set_ylabel("Anomaly labels per report", fontsize=10, color=TEXT_SECONDARY)
    axes.set_xticks(bin_numbers)
    axes.tick_params(colors=TEXT_SECONDARY, labelsize=9.5)
    axes.grid(axis="y", color=GRID_COLOR, linewidth=1, zorder=0)
    axes.set_axisbelow(True)
    for side in ("top", "right"):
        axes.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        axes.spines[side].set_color(GRID_COLOR)

    figure.text(
        0.07,
        0.955,
        "Anomaly labels per report, in the order NASA processed them",
        ha="left",
        va="top",
        fontsize=14.5,
        color=TEXT_PRIMARY,
        weight="bold",
    )
    figure.text(
        0.07,
        0.895,
        "A step at one bin points to a change in how reports are coded; "
        "a gradual slide points to a change in what is reported",
        ha="left",
        va="top",
        fontsize=10.5,
        color=TEXT_SECONDARY,
    )
    figure.text(
        0.07,
        0.03,
        "Source: NASA ASRS, Jan to Sep of 2023, 2024 and 2025",
        ha="left",
        va="center",
        fontsize=9,
        color=TEXT_SECONDARY,
    )

    CHART_FILE.parent.mkdir(exist_ok=True)
    figure.savefig(CHART_FILE, dpi=200, facecolor=SURFACE)
    plt.close(figure)


if __name__ == "__main__":
    reports = fetch_reports()
    print(f"{len(reports):,} reports, ACN {reports['acn'].min():,} to {reports['acn'].max():,}")
    print()

    bin_table = build_bin_table(reports)
    print(f"=== {BIN_COUNT} equal-size bins in ACN order ===")
    print_bin_table(bin_table)
    print()

    print("=== median ACN split within one incident year ===")
    for year in (2023, 2024):
        print_median_split(reports, year)
        print()

    draw_chart(bin_table)
    print(f"wrote {CHART_FILE}")
