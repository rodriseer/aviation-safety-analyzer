"""Compare each anomaly family's share of reports across 2023, 2024 and 2025.

Reads from PostgreSQL only; writes a results table and a chart.
"""

import textwrap
from pathlib import Path

import matplotlib
import pandas as pd
from sqlalchemy import text
from statsmodels.stats.proportion import proportion_confint, proportions_ztest

matplotlib.use("Agg")  # Write a file instead of opening a window.
import matplotlib.pyplot as plt  # noqa: E402  (must follow matplotlib.use)

from clean_asrs import ANOMALY_COLUMN, STUDY_YEARS, VALUE_SEPARATOR
from load_to_postgres import REPORTS_TABLE_NAME, make_database_engine, to_sql_column_name

PROJECT_FOLDER = Path(__file__).resolve().parent.parent
FAMILY_MAPPING_FILE = PROJECT_FOLDER / "reference" / "anomaly_families.csv"
RESULTS_FILE = PROJECT_FOLDER / "results" / "anomaly_family_shares_by_year.csv"
CHART_FILE = PROJECT_FOLDER / "charts" / "anomaly_family_shares_by_year.png"

ANOMALY_SQL_COLUMN = to_sql_column_name(ANOMALY_COLUMN)

# 95% confidence intervals, and a 5% significance level shared out between the
# families: testing 14 of them at 5% each would produce a false positive about
# half the time, so each test has to clear 0.05 divided by the number of
# families (the Bonferroni correction).
# The axis stops at a round number rather than wherever the widest interval
# happens to reach.
AXIS_MAXIMUM_PERCENT = 80

CONFIDENCE_LEVEL = 0.95
SIGNIFICANCE_LEVEL = 0.05

# ASRS changed how generously it tags anomalies partway through processing,
# around ACN 2,010,000: labels per report drop from about 3.3 to 2.8 among
# incidents from the same months (see check_coding_change.py). That break falls
# inside incident year 2023, so 2023 is part old coding and part new, and only
# 2024 and 2025 sit wholly after it. Trends therefore compare those two.
COMPARISON_YEARS = (2024, 2025)
FIRST_YEAR, LAST_YEAR = COMPARISON_YEARS
EARLIER_CODING_YEAR = 2023

# This family moves most at the coding step, so its change is shown but never
# called significant: the test cannot separate a real change from the change
# in tagging.
CODING_SENSITIVE_FAMILIES = ["Deviation / Discrepancy - Procedural"]

# The two compared years use one blue hue, light to dark, so they read in
# order (steps 450 and 650 of the sequential blue ramp, validated as an ordinal
# ramp on a white surface). 2023 is drawn in hollow grey: shown for context,
# not part of the comparison.
YEAR_COLORS = {2024: "#257de0", 2025: "#0f4a96"}
EARLIER_CODING_COLOR = "#9c9c9c"
YEAR_LABELS = {
    2023: "2023 (partly earlier coding)",
    2024: "2024",
    2025: "2025",
}
TEXT_PRIMARY = "#191919"
TEXT_SECONDARY = "#666666"
SURFACE = "#ffffff"
GRID_COLOR = "#e4e4e4"


def fetch_report_anomalies():
    """Read one row per report and anomaly label, straight from the database."""
    engine = make_database_engine()
    with engine.connect() as connection:
        # PostgreSQL itself refuses any write for the rest of this transaction.
        connection.execute(text("SET TRANSACTION READ ONLY"))
        reports = pd.read_sql(
            text(
                f"SELECT acn, incident_year, {ANOMALY_SQL_COLUMN} AS anomaly_cell "
                f"FROM {REPORTS_TABLE_NAME}"
            ),
            connection,
        )

    reports["anomaly_label"] = (
        reports["anomaly_cell"].fillna("").str.split(VALUE_SEPARATOR)
    )
    labels = reports.explode("anomaly_label")
    labels["anomaly_label"] = labels["anomaly_label"].str.strip()
    labels = labels[labels["anomaly_label"] != ""]
    return reports, labels[["acn", "incident_year", "anomaly_label"]]


def add_families(labels):
    """Attach each label's family, refusing to continue if any label is unmapped."""
    mapping = pd.read_csv(FAMILY_MAPPING_FILE)[["anomaly_label", "anomaly_family"]]
    labels = labels.merge(mapping, on="anomaly_label", how="left")

    unmapped = sorted(labels.loc[labels["anomaly_family"].isna(), "anomaly_label"].unique())
    if unmapped:
        raise ValueError(
            f"{len(unmapped)} anomaly labels are missing from {FAMILY_MAPPING_FILE.name}: "
            f"{unmapped}. Rerun build_anomaly_families.py."
        )

    # One row per report per family: a report mentioning two labels from the
    # same family counts once for that family.
    return labels.drop_duplicates(subset=["acn", "anomaly_family"])


def build_family_year_table(report_families, reports_per_year):
    """Build one row per family with each year's share, its interval, and a test."""
    rows = []
    families = sorted(report_families["anomaly_family"].unique())

    for family in families:
        family_rows = report_families[report_families["anomaly_family"] == family]
        row = {"anomaly_family": family}
        counts = {}

        for year in STUDY_YEARS:
            reports_in_year = reports_per_year[year]
            mentions = int((family_rows["incident_year"] == year).sum())
            counts[year] = mentions

            # Wilson intervals behave sensibly for small shares, where the
            # textbook interval can run below zero.
            interval_low, interval_high = proportion_confint(
                mentions, reports_in_year, alpha=1 - CONFIDENCE_LEVEL, method="wilson"
            )
            row[f"reports_{year}"] = mentions
            row[f"base_{year}"] = reports_in_year
            row[f"share_{year}"] = mentions / reports_in_year * 100
            row[f"ci_low_{year}"] = interval_low * 100
            row[f"ci_high_{year}"] = interval_high * 100

        # Two-proportion z-test, first study year against last.
        _z_statistic, p_value = proportions_ztest(
            count=[counts[FIRST_YEAR], counts[LAST_YEAR]],
            nobs=[reports_per_year[FIRST_YEAR], reports_per_year[LAST_YEAR]],
        )
        row["change_points"] = row[f"share_{LAST_YEAR}"] - row[f"share_{FIRST_YEAR}"]
        row["p_value"] = p_value
        rows.append(row)

    table = pd.DataFrame(rows)
    corrected_level = SIGNIFICANCE_LEVEL / len(table)
    table["significance_threshold"] = corrected_level
    table["coding_sensitive"] = table["anomaly_family"].isin(CODING_SENSITIVE_FAMILIES)

    # A coding-sensitive family can never be called significant, however small
    # its p-value: the test would be measuring ASRS's tagging, not aviation.
    table["significant"] = (table["p_value"] < corrected_level) & ~table["coding_sensitive"]
    return table.sort_values(f"share_{LAST_YEAR}", ascending=False)


def build_chart_title(table):
    """State the main finding in the title, worked out from the results."""
    significant = table[table["significant"]]
    if significant.empty:
        return (
            f"No anomaly family changed by more than chance from "
            f"{FIRST_YEAR} to {LAST_YEAR}"
        )

    return (
        f"Only {len(significant)} of {len(table)} anomaly families changed by more "
        f"than chance from {FIRST_YEAR} to {LAST_YEAR}"
    )


def draw_chart(table):
    """Draw one row per family, a dot per year, with confidence interval bars."""
    chart_table = table.sort_values(f"share_{LAST_YEAR}")  # Largest ends up on top.
    family_count = len(chart_table)

    title = "\n".join(textwrap.wrap(build_chart_title(table), width=86))
    title_line_count = title.count("\n") + 1

    # Lay the figure out in inches and convert to fractions, so the title block
    # and footer always get the room they need whatever the title's length.
    figure_width = 13.0
    figure_height = 0.6 * family_count + 2.6
    # Room for the title, the subtitle and the legend row above the plot.
    title_block_inches = 0.34 * title_line_count + 1.3
    footer_inches = 0.5
    family_label_inches = 3.0
    value_column_inches = 1.7
    plot_width_inches = figure_width - family_label_inches - value_column_inches

    figure, axes = plt.subplots(figsize=(figure_width, figure_height))
    figure.patch.set_facecolor(SURFACE)
    axes.set_facecolor(SURFACE)
    figure.subplots_adjust(
        left=family_label_inches / figure_width,
        right=1 - value_column_inches / figure_width,
        top=1 - title_block_inches / figure_height,
        bottom=footer_inches / figure_height,
    )

    year_offsets = {year: offset for year, offset in zip(STUDY_YEARS, (-0.23, 0.0, 0.23))}

    for year in STUDY_YEARS:
        shares = chart_table[f"share_{year}"].to_numpy()
        positions = [
            row_position + year_offsets[year] for row_position in range(family_count)
        ]
        lower_errors = shares - chart_table[f"ci_low_{year}"].to_numpy()
        upper_errors = chart_table[f"ci_high_{year}"].to_numpy() - shares

        is_earlier_coding = year == EARLIER_CODING_YEAR
        year_color = EARLIER_CODING_COLOR if is_earlier_coding else YEAR_COLORS[year]

        axes.errorbar(
            shares,
            positions,
            xerr=[lower_errors, upper_errors],
            fmt="o",
            markersize=8,
            color=year_color,
            ecolor=year_color,
            # Hollow markers for the year that is only context, filled for the
            # two years actually compared.
            markerfacecolor="none" if is_earlier_coding else year_color,
            markeredgewidth=1.8 if is_earlier_coding else 0,
            elinewidth=2,
            capsize=0,
            linestyle="none",
            label=YEAR_LABELS[year],
            zorder=3,
        )

    # The 2025 figure for each family, plus the change where it is significant,
    # in a column of their own to the right of the plot. Being outside the axes
    # means the axis can stop at a round number instead of being stretched to
    # make room for text.
    value_column_x = 1.0 + 0.2 / plot_width_inches
    for row_position, (_index, row) in enumerate(chart_table.iterrows()):
        value_text = f"{row[f'share_{LAST_YEAR}']:.1f}%"
        if row["significant"]:
            value_text = f"{value_text}  ({row['change_points']:+.1f} pts)"
        axes.text(
            value_column_x,
            row_position,
            value_text,
            # x in axes fractions, y in data coordinates, so the labels line up
            # with their rows whatever the axis shows.
            transform=axes.get_yaxis_transform(),
            va="center",
            ha="left",
            fontsize=9.5,
            color=TEXT_SECONDARY,
        )
    axes.text(
        value_column_x,
        1.012,
        str(LAST_YEAR),
        transform=axes.transAxes,
        va="bottom",
        ha="left",
        fontsize=10,
        color=TEXT_PRIMARY,
    )

    # The family that is shown but not compared says so under its name, so the
    # row cannot be read as a tested result.
    row_labels = [
        f"{family}\n(coding-sensitive, not compared)" if is_coding_sensitive else family
        for family, is_coding_sensitive in zip(
            chart_table["anomaly_family"], chart_table["coding_sensitive"]
        )
    ]
    axes.set_yticks(range(family_count))
    axes.set_yticklabels(row_labels, fontsize=10.5, color=TEXT_PRIMARY)
    axes.set_ylim(-0.7, family_count - 0.3)
    axes.set_xlim(0, AXIS_MAXIMUM_PERCENT)
    axes.set_xlabel("Share of that year's reports", fontsize=10, color=TEXT_SECONDARY)
    axes.xaxis.set_major_formatter(lambda value, _position: f"{value:.0f}%")
    axes.tick_params(axis="x", colors=TEXT_SECONDARY, labelsize=9.5)
    axes.tick_params(axis="y", length=0)

    axes.grid(axis="x", color=GRID_COLOR, linewidth=1, zorder=0)
    axes.set_axisbelow(True)
    for side in ("top", "right", "left"):
        axes.spines[side].set_visible(False)
    axes.spines["bottom"].set_color(GRID_COLOR)

    # Above the plot, in one row: inside the axes it would sit on top of the
    # value labels of the smallest families.
    legend = axes.legend(
        loc="lower left",
        bbox_to_anchor=(0, 1.012),
        ncol=len(STUDY_YEARS),
        frameon=False,
        fontsize=10,
        labelcolor=TEXT_PRIMARY,
        handletextpad=0.4,
        columnspacing=2.2,
    )
    legend.set_in_layout(False)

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
        "Share of reports mentioning each family; reports can mention several, "
        "so shares sum to more than 100%",
        ha="left",
        va="top",
        fontsize=10.5,
        color=TEXT_SECONDARY,
    )
    figure.text(
        text_left,
        0.16 / figure_height,
        "Source: NASA ASRS, Jan to Sep of each year",
        ha="left",
        va="center",
        fontsize=9,
        color=TEXT_SECONDARY,
    )

    CHART_FILE.parent.mkdir(exist_ok=True)
    figure.savefig(CHART_FILE, dpi=200, facecolor=SURFACE)
    plt.close(figure)


def print_results(table):
    """Print the table the analysis is built on."""
    header = (
        f"{'family':38s} {'2023*':>7} {'2024':>7} {'2025':>7} "
        f"{'change':>8} {'p value':>10} {'significant':>13}"
    )
    print(header)
    print("-" * len(header))
    for _index, row in table.iterrows():
        if row["coding_sensitive"]:
            verdict = "no (coding)"
        else:
            verdict = "yes" if row["significant"] else "no"
        print(
            f"{row['anomaly_family']:38s} "
            f"{row['share_2023']:>6.1f}% {row['share_2024']:>6.1f}% {row['share_2025']:>6.1f}% "
            f"{row['change_points']:>+7.1f}p {row['p_value']:>10.2e} "
            f"{verdict:>13}"
        )
    print("-" * len(header))
    print(
        f"change and p value compare {FIRST_YEAR} with {LAST_YEAR}; significant means "
        f"p < {table['significance_threshold'].iloc[0]:.5f} "
        f"(0.05 shared between {len(table)} families)"
    )
    print(
        "* 2023 is shown for context only. ASRS tagged anomalies more generously "
        "before a change partway through 2023's processing, so 2023 is not comparable."
    )
    print(
        "'no (coding)' marks a family whose share moves at that coding change, so a "
        "test cannot tell a real change from a change in tagging."
    )


if __name__ == "__main__":
    reports, labels = fetch_report_anomalies()
    report_families = add_families(labels)

    reports_per_year = reports.groupby("incident_year")["acn"].nunique().to_dict()
    print("reports per year (the base of every share):")
    for year in STUDY_YEARS:
        print(f"  {year}: {reports_per_year[year]:,}")
    print(
        f"  total {sum(reports_per_year.values()):,} reports, "
        f"{len(report_families):,} report/family pairs"
    )
    print()

    table = build_family_year_table(report_families, reports_per_year)
    print_results(table)

    RESULTS_FILE.parent.mkdir(exist_ok=True)
    table.to_csv(RESULTS_FILE, index=False, lineterminator="\n")
    draw_chart(table)
    print()
    print(f"wrote {RESULTS_FILE}")
    print(f"wrote {CHART_FILE}")
