"""Investigate the anomaly label whose rise drove its whole family in 2025.

Three checks, reading from PostgreSQL only and writing nothing:
  1. is the rise a jump at one point in processing order, or spread out,
  2. what the reports in this bucket actually describe,
  3. which words are more common in its 2025 narratives than its 2024 ones.
"""

import re
import textwrap
from collections import Counter
from pathlib import Path

import matplotlib
import pandas as pd
from sqlalchemy import text

matplotlib.use("Agg")  # Write a file instead of opening a window.
import matplotlib.pyplot as plt  # noqa: E402  (must follow matplotlib.use)
from matplotlib.ticker import MultipleLocator  # noqa: E402

from build_anomaly_families import family_for_label
from clean_asrs import ANOMALY_COLUMN, STUDY_MONTHS, VALUE_SEPARATOR
from load_to_postgres import REPORTS_TABLE_NAME, make_database_engine, to_sql_column_name

PROJECT_FOLDER = Path(__file__).resolve().parent.parent
DOOR_SLIDE_CHART_FILE = PROJECT_FOLDER / "charts" / "door_slide_reports_by_month.png"

ANOMALY_SQL_COLUMN = to_sql_column_name(ANOMALY_COLUMN)
SYNOPSIS_COLUMN = "report_1_synopsis"
NARRATIVE_COLUMN = "report_1_narrative"

COMPARISON_YEARS = (2024, 2025)
FIRST_YEAR, LAST_YEAR = COMPARISON_YEARS

# The label under investigation, and the other rising family, carried along as
# a comparison: if both step at the same point in ACN order, the step is about
# ASRS's processing rather than about either kind of event.
LABEL_UNDER_TEST = "Flight Deck / Cabin / Aircraft Event Other / Unknown"
COMPARISON_FAMILY = "Deviation - Speed"

BIN_COUNT = 12

MONTH_NAMES = {
    1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr", 5: "May", 6: "Jun",
    7: "Jul", 8: "Aug", 9: "Sep", 10: "Oct", 11: "Nov", 12: "Dec",
}

# The subject the 2025 reports in this bucket turned out to describe. Matching
# the narrative instead of the anomaly label counts these events however ASRS
# tagged them, which is what separates a new kind of report from a new label.
DOOR_SLIDE_PHRASES = ["escape slide", "girt bar", "slide deploy"]
DOOR_SLIDE_PATTERN = re.compile(
    "|".join(re.escape(phrase) for phrase in DOOR_SLIDE_PHRASES), re.IGNORECASE
)

# One blue, dark enough to read as a line on white: step 650 of the same
# sequential ramp the trend chart uses.
LINE_COLOR = "#0f4a96"
TEXT_PRIMARY = "#191919"
TEXT_SECONDARY = "#666666"
SURFACE = "#ffffff"
GRID_COLOR = "#e4e4e4"

# Fixed, so the same reports come back on every run and anyone can check them.
RANDOM_SEED = 20251207
SAMPLE_SIZES = {2025: 15, 2024: 10}
NARRATIVE_PREVIEW_LENGTH = 300

# Words carrying no subject matter, removed before comparing the two years.
# Aviation words are deliberately kept: they are the signal, not the noise.
COMMON_WORDS = {
    "the", "and", "was", "that", "for", "with", "this", "had", "not", "but",
    "our", "were", "from", "they", "have", "has", "all", "would", "there",
    "when", "which", "been", "about", "then", "after", "out", "any", "into",
    "could", "did", "its", "him", "her", "his", "she", "who", "you", "your",
    "are", "will", "can", "also", "just", "than", "them", "their", "time",
    "told", "said", "due", "one", "two", "back", "down", "over", "off",
    "while", "being", "because", "what", "where", "how", "some", "more",
    "other", "only", "very", "upon", "once", "both", "each", "such", "may",
    "get", "got", "went", "made", "make", "take", "took", "see", "saw",
    "asked", "called", "started", "began", "did", "done", "still", "again",
    "did", "doing", "around", "since", "until", "between", "during", "after",
    "before", "however", "though", "well", "much", "many", "most", "like",
    "per", "nil", "none", "etc",
}
MINIMUM_WORD_COUNT = 10
WORD_PATTERN = re.compile(r"[a-z]{3,}")


def fetch_reports():
    """Read one row per report for the two compared years, with its text."""
    engine = make_database_engine()
    with engine.connect() as connection:
        # PostgreSQL itself refuses any write for the rest of this transaction.
        connection.execute(text("SET TRANSACTION READ ONLY"))
        reports = pd.read_sql(
            text(
                f"SELECT acn, incident_year, incident_month, "
                f"{ANOMALY_SQL_COLUMN} AS anomaly_cell, "
                f"{SYNOPSIS_COLUMN} AS synopsis, "
                f"{NARRATIVE_COLUMN} AS narrative "
                f"FROM {REPORTS_TABLE_NAME} "
                f"WHERE incident_year = ANY(:years)"
            ),
            connection,
            params={"years": list(COMPARISON_YEARS)},
        )
    return reports


def find_reports_with(reports, label=None, family=None):
    """Return the set of ACNs whose anomaly cell carries a label or family."""
    found = set()
    for acn, cell in zip(reports["acn"], reports["anomaly_cell"]):
        if not isinstance(cell, str):
            continue
        for raw_label in cell.split(VALUE_SEPARATOR):
            stripped = raw_label.strip()
            if not stripped:
                continue
            if label is not None and stripped == label:
                found.add(acn)
            if family is not None and family_for_label(stripped) == family:
                found.add(acn)
    return found


def describe_date_range(bin_reports):
    """Return the earliest and latest incident month in a bin, as text."""
    months = bin_reports["incident_year"] * 100 + bin_reports["incident_month"]
    earliest, latest = int(months.min()), int(months.max())
    return f"{earliest // 100}-{earliest % 100:02d} to {latest // 100}-{latest % 100:02d}"


def print_processing_order_check(reports, label_acns, family_acns):
    """Cut the reports into equal bins in ACN order and show each bin's shares.

    ACNs are handed out roughly in the order NASA processes reports, so ACN
    order is a clock for the processing itself, independent of when the
    incidents happened. A share that steps at one bin is about the processing.
    """
    ordered = reports.copy()
    ordered["has_label"] = ordered["acn"].isin(label_acns)
    ordered["has_family"] = ordered["acn"].isin(family_acns)
    # Rank first, so equal-size bins are guaranteed even with repeated values.
    ordered["acn_bin"] = pd.qcut(
        ordered["acn"].rank(method="first"), BIN_COUNT, labels=False
    )

    header = (
        f"{'bin':>3} {'ACN range':>21} {'reports':>8} {'incident months':>20} "
        f"{'Other / Unknown':>16} {COMPARISON_FAMILY:>18}"
    )
    print(header)
    print("-" * len(header))

    for bin_number in range(BIN_COUNT):
        bin_reports = ordered[ordered["acn_bin"] == bin_number]
        report_count = len(bin_reports)
        label_share = bin_reports["has_label"].sum() / report_count * 100
        family_share = bin_reports["has_family"].sum() / report_count * 100
        acn_range = f"{int(bin_reports['acn'].min()):,}-{int(bin_reports['acn'].max()):,}"
        print(
            f"{bin_number + 1:>3} {acn_range:>21} {report_count:>8,} "
            f"{describe_date_range(bin_reports):>20} "
            f"{label_share:>15.1f}% {family_share:>17.1f}%"
        )

    print("-" * len(header))
    print(
        "Bins hold the same number of reports, in ACN order. Incident months "
        "overlap between bins because reports are filed and processed at "
        "different speeds."
    )


def report_text(row):
    """Return the synopsis, or the start of the narrative when there is none."""
    synopsis = row["synopsis"]
    if isinstance(synopsis, str) and synopsis.strip():
        return "synopsis", " ".join(synopsis.split())
    narrative = row["narrative"]
    if isinstance(narrative, str) and narrative.strip():
        preview = " ".join(narrative.split())[:NARRATIVE_PREVIEW_LENGTH]
        return "narrative", preview
    return "none", "(no synopsis and no narrative)"


def print_samples(label_reports):
    """Print a reproducible random sample of the bucket's reports, per year."""
    for year, sample_size in SAMPLE_SIZES.items():
        year_reports = label_reports[label_reports["incident_year"] == year]
        sample = year_reports.sample(
            n=min(sample_size, len(year_reports)), random_state=RANDOM_SEED
        ).sort_values("acn")

        print()
        print(f"--- {len(sample)} random {year} reports (seed {RANDOM_SEED}) ---")
        for _index, row in sample.iterrows():
            source, body = report_text(row)
            print()
            print(
                f"ACN {int(row['acn']):,}  "
                f"{int(row['incident_year'])}-{int(row['incident_month']):02d}  "
                f"[{source}]"
            )
            print(textwrap.fill(body, width=96, initial_indent="  ", subsequent_indent="  "))


def count_words(narratives):
    """Count words across a set of narratives, dropping the common ones."""
    counter = Counter()
    for narrative in narratives:
        if not isinstance(narrative, str):
            continue
        for word in WORD_PATTERN.findall(narrative.lower()):
            if word not in COMMON_WORDS:
                counter[word] += 1
    return counter


def print_over_represented_words(label_reports):
    """List the words most over-represented in the later year's narratives.

    Counts are turned into a rate per 10,000 words first: the two years hold
    different numbers of reports, so raw counts would favour the bigger year
    for every word.
    """
    counters = {}
    totals = {}
    for year in COMPARISON_YEARS:
        # "narrative" is the alias the query gives NARRATIVE_COLUMN.
        narratives = label_reports.loc[
            label_reports["incident_year"] == year, "narrative"
        ]
        counters[year] = count_words(narratives)
        totals[year] = sum(counters[year].values())

    print(
        f"word totals after removing common words: "
        f"{FIRST_YEAR} {totals[FIRST_YEAR]:,}, {LAST_YEAR} {totals[LAST_YEAR]:,}"
    )
    print()

    rows = []
    for word, later_count in counters[LAST_YEAR].items():
        if later_count < MINIMUM_WORD_COUNT:
            continue  # Too rare to tell a pattern from chance.
        earlier_count = counters[FIRST_YEAR][word]
        later_rate = later_count / totals[LAST_YEAR] * 10_000
        earlier_rate = earlier_count / totals[FIRST_YEAR] * 10_000
        rows.append(
            {
                "word": word,
                f"count_{FIRST_YEAR}": earlier_count,
                f"count_{LAST_YEAR}": later_count,
                f"rate_{FIRST_YEAR}": earlier_rate,
                f"rate_{LAST_YEAR}": later_rate,
                "rate_difference": later_rate - earlier_rate,
            }
        )

    table = pd.DataFrame(rows).sort_values("rate_difference", ascending=False).head(20)
    header = (
        f"{'word':<18} {str(FIRST_YEAR) + ' uses':>10} {str(LAST_YEAR) + ' uses':>10} "
        f"{str(FIRST_YEAR) + ' rate':>10} {str(LAST_YEAR) + ' rate':>10} {'change':>8}"
    )
    print(header)
    print("-" * len(header))
    for _index, row in table.iterrows():
        print(
            f"{row['word']:<18} {row[f'count_{FIRST_YEAR}']:>10,} "
            f"{row[f'count_{LAST_YEAR}']:>10,} "
            f"{row[f'rate_{FIRST_YEAR}']:>10.1f} {row[f'rate_{LAST_YEAR}']:>10.1f} "
            f"{row['rate_difference']:>+8.1f}"
        )
    print("-" * len(header))
    print(
        f"rate is uses per 10,000 words of that year's narratives; only words "
        f"used at least {MINIMUM_WORD_COUNT} times in {LAST_YEAR} are listed."
    )


def add_door_slide_flag(reports):
    """Flag every report whose narrative mentions one of the phrases."""
    flagged = reports.copy()
    flagged["mentions_door_slide"] = (
        flagged["narrative"].fillna("").str.contains(DOOR_SLIDE_PATTERN)
    )
    return flagged


def build_door_slide_month_table(reports):
    """Count the flagged reports in every month of the two years.

    Months the export does not cover (October to December) are kept as rows
    with no reports, so the gap stays visible instead of closing silently.
    """
    rows = []
    for year in COMPARISON_YEARS:
        for month in range(1, 13):
            if year == LAST_YEAR and month > max(STUDY_MONTHS):
                continue
            month_reports = reports[
                (reports["incident_year"] == year) & (reports["incident_month"] == month)
            ]
            report_count = len(month_reports)
            mentions = int(month_reports["mentions_door_slide"].sum())
            rows.append(
                {
                    "year": year,
                    "month": month,
                    "reports": report_count,
                    "mentions": mentions,
                    "share": mentions / report_count * 100
                    if report_count
                    else float("nan"),
                }
            )
    return pd.DataFrame(rows)


def print_door_slide_counts(reports, month_table):
    """Print the yearly counts and the month-by-month series behind the chart."""
    print(f"phrases matched in the narrative, case ignored: {DOOR_SLIDE_PHRASES}")
    print()

    year_shares = {}
    for year in COMPARISON_YEARS:
        year_reports = reports[reports["incident_year"] == year]
        flagged = year_reports[year_reports["mentions_door_slide"]]
        with_label = flagged["acn"].isin(find_reports_with(flagged, label=LABEL_UNDER_TEST))
        year_shares[year] = len(flagged) / len(year_reports) * 100
        print(
            f"  {year}: {len(flagged):>4} of {len(year_reports):,} reports "
            f"({year_shares[year]:.2f}%); {int(with_label.sum()):>4} of them carry "
            f"Other / Unknown ({with_label.mean() * 100:.0f}%)"
        )

    print()
    header = f"{'month':<9} {'reports':>8} {'mentions':>9} {'share':>14}"
    print(header)
    print("-" * len(header))
    for row in month_table.itertuples():
        month_label = f"{MONTH_NAMES[row.month]} {row.year}"
        if row.reports == 0:
            print(f"{month_label:<9} {0:>8} {0:>9} {'not in export':>14}")
            continue
        print(
            f"{month_label:<9} {row.reports:>8,} {row.mentions:>9,} "
            f"{row.share:>13.1f}%"
        )
    return year_shares


def build_door_slide_title(year_shares):
    """State the finding in the title, worked out from the counts."""
    earlier, later = year_shares[FIRST_YEAR], year_shares[LAST_YEAR]
    return (
        f"Reports mentioning an escape slide or door girt bar were "
        f"{later / earlier:.0f} times more common in {LAST_YEAR} than in "
        f"{FIRST_YEAR}: {earlier:.1f}% of reports, then {later:.1f}%"
    )


def draw_door_slide_chart(month_table, year_shares):
    """Draw the monthly share as one line, with the gap in the export left open."""
    shares = month_table["share"].to_numpy(dtype=float)
    positions = list(range(len(month_table)))

    title = "\n".join(textwrap.wrap(build_door_slide_title(year_shares), width=84))
    title_line_count = title.count("\n") + 1

    # Laid out in inches, so the title block always gets the room it needs.
    figure_width = 12.0
    figure_height = 6.2
    title_block_inches = 0.34 * title_line_count + 0.95
    footer_inches = 1.0

    figure, axes = plt.subplots(figsize=(figure_width, figure_height))
    figure.patch.set_facecolor(SURFACE)
    axes.set_facecolor(SURFACE)
    figure.subplots_adjust(
        left=0.75 / figure_width,
        right=0.985,
        top=1 - title_block_inches / figure_height,
        bottom=footer_inches / figure_height,
    )

    # The uncovered months are NaN, which breaks the line there instead of
    # drawing straight through a gap the data does not cover.
    axes.plot(
        positions,
        shares,
        color=LINE_COLOR,
        linewidth=2,
        marker="o",
        markersize=8,
        zorder=3,
    )

    # One direct label, on the highest month.
    peak_position = int(month_table["share"].idxmax())
    peak = month_table.loc[peak_position]
    axes.annotate(
        f"{MONTH_NAMES[int(peak['month'])]} {int(peak['year'])}: {peak['share']:.1f}%",
        xy=(peak_position, peak["share"]),
        xytext=(0, 14),
        textcoords="offset points",
        ha="center",
        fontsize=10,
        color=TEXT_PRIMARY,
    )

    axes.set_xticks(positions)
    axes.set_xticklabels(
        [
            f"{MONTH_NAMES[row.month]}"
            + (f"\n{row.year}" if row.month == 1 else "")
            for row in month_table.itertuples()
        ],
        fontsize=9,
        color=TEXT_SECONDARY,
    )
    axes.set_ylim(0, pd.Series(shares).max() * 1.3)
    axes.set_xlim(-0.6, len(month_table) - 0.4)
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
        'Narratives mentioning "escape slide", "girt bar" or "slide deploy"; '
        "the export covers January to September, so late 2024 is blank",
        ha="left",
        va="top",
        fontsize=10.5,
        color=TEXT_SECONDARY,
    )
    figure.text(
        text_left,
        0.3 / figure_height,
        "Source: NASA ASRS. Keyword match in report narratives.",
        ha="left",
        va="center",
        fontsize=9,
        color=TEXT_SECONDARY,
    )

    DOOR_SLIDE_CHART_FILE.parent.mkdir(exist_ok=True)
    figure.savefig(DOOR_SLIDE_CHART_FILE, dpi=200, facecolor=SURFACE)
    plt.close(figure)


if __name__ == "__main__":
    reports = add_door_slide_flag(fetch_reports())
    label_acns = find_reports_with(reports, label=LABEL_UNDER_TEST)
    family_acns = find_reports_with(reports, family=COMPARISON_FAMILY)

    print(f"{len(reports):,} reports from {FIRST_YEAR} and {LAST_YEAR}")
    print(f"{len(label_acns):,} carry {LABEL_UNDER_TEST!r}")
    print(f"{len(family_acns):,} carry a {COMPARISON_FAMILY} anomaly")
    print()

    print("=== 1. processing-order check (ACN order) ===")
    print_processing_order_check(reports, label_acns, family_acns)
    print()

    label_reports = reports[reports["acn"].isin(label_acns)]
    missing_text = label_reports["synopsis"].isna() & label_reports["narrative"].isna()
    print("=== 2. what the bucket contains ===")
    print(
        f"{len(label_reports):,} reports carry the label; "
        f"{int(missing_text.sum())} have neither synopsis nor narrative"
    )
    print_samples(label_reports)
    print()

    print("=== 3. words over-represented in 2025 narratives ===")
    print_over_represented_words(label_reports)
    print()

    print("=== 4. reports mentioning doors and escape slides ===")
    month_table = build_door_slide_month_table(reports)
    year_shares = print_door_slide_counts(reports, month_table)
    draw_door_slide_chart(month_table, year_shares)
    print()
    print(f"wrote {DOOR_SLIDE_CHART_FILE}")
