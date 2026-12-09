"""SkyLens overview page: the findings, in the same words as the README.

This page reads nothing but the saved chart images, so it runs without the
database or any API key. Every number here was produced by the scripts in
src/ and is quoted from README.md rather than recomputed, so the page and the
README cannot drift apart.
"""

from pathlib import Path

import streamlit as st

PROJECT_FOLDER = Path(__file__).resolve().parent.parent
CHARTS_FOLDER = PROJECT_FOLDER / "charts"
REPOSITORY_URL = "https://github.com/rodriseer/aviation-safety-analyzer"

# The facts that describe the dataset itself, shown on every page.
DATASET_FACTS = [
    ("Reports", "12,317"),
    ("Months covered", "January to September"),
    ("Years", "2023, 2024, 2025"),
    ("Source", "NASA ASRS"),
]

# How wide a chart sits in the page: the first number is the chart, the second
# the empty space beside it. The saved charts are 2,400 to 2,600 pixels wide,
# so left to themselves they would dwarf the text they belong to.
CHART_COLUMNS = (3, 1)


def show_chart(file_name, caption):
    """Show a saved chart, or say plainly that it has not been built yet."""
    chart_file = CHARTS_FOLDER / file_name
    chart_column, _ = st.columns(CHART_COLUMNS)
    with chart_column:
        if chart_file.exists():
            st.image(str(chart_file), caption=caption, width="stretch")
        else:
            st.warning(
                f"{file_name} is not in charts/ yet. Run the analysis scripts "
                "listed in the README to build it."
            )


st.set_page_config(page_title="SkyLens", layout="wide")

with st.sidebar:
    st.header("The dataset")
    for label, value in DATASET_FACTS:
        st.metric(label, value)
    st.caption(
        "NASA Aviation Safety Reporting System reports, exported from ASRS "
        "Database Online on December 5, 2026."
    )
    st.markdown("[The code on GitHub](" + REPOSITORY_URL + ")")

st.title("SkyLens: Aviation Safety Analyzer")

st.markdown(
    "SkyLens cleans 12,317 NASA aviation safety reports, loads them into "
    "PostgreSQL running in Docker, and tests which kinds of problems changed "
    "between 2024 and 2025, checking for changes in how NASA tags reports "
    "before trusting any trend. The data is NASA Aviation Safety Reporting "
    "System (ASRS) reports with incident dates from January to September of "
    "2023, 2024, and 2025, exported from ASRS Database Online on "
    "December 5, 2026."
)

st.info(
    "**Question:** Which problems show up most in recent NASA aviation "
    "safety reports, and which changed between 2024 and 2025?"
)

st.header("Key findings")

st.markdown(
    "1. **Most problem types held steady.** Only 2 of 14 anomaly families "
    "changed by more than chance between 2024 and 2025 (two-proportion "
    "z-test, Bonferroni-corrected: p < 0.05/14)."
)
show_chart(
    "anomaly_family_shares_by_year.png",
    "Share of reports in each anomaly family, 2023 to 2025",
)

st.markdown(
    "2. **Reports about aircraft doors and escape slides rose about "
    "14-fold.** Cabin events rose from 5.7% to 8.2% of reports, but the "
    "whole rise was in NASA's \"Other / Unknown\" cabin label (57 reports in "
    "2024, 186 in 2025). Reading those reports showed one topic: escape "
    "slides deploying by accident, armed doors opened from outside, girt bars "
    "left attached. Narratives mentioning \"escape slide\", \"girt bar\" or "
    "\"slide deploy\" went from 5 of 4,165 reports (0.12%) in 2024 to 79 of "
    "4,685 (1.69%) in 2025, starting in February 2025."
)
show_chart(
    "door_slide_reports_by_month.png",
    "Reports mentioning escape slides by month",
)

st.markdown(
    "3. **Speed deviations rose from 2.5% to 3.8% of reports** (p = 0.0008) "
    "and were higher in 7 of 9 months. More of them happened near the ground "
    "(takeoff, climb, final approach) and fewer in cruise, but those groups "
    "are too small to test on their own."
)
show_chart(
    "speed_deviations_by_month.png",
    "Speed deviations as a share of each month's reports",
)

st.markdown(
    "ASRS data can't tell more events from more reporting. A rise can also "
    "mean more people chose to report a topic, or NASA chose to enter more of "
    "those reports into its database."
)

st.header("How I checked before trusting a trend")

st.markdown(
    "My first comparison, 2023 vs 2025, showed procedural problems falling "
    "from 74% to 53% of reports. Before publishing it, I sorted reports by "
    "ACN, NASA's report number, which is assigned roughly in the order "
    "reports are logged. Labels per report dropped from about 3.3 to about "
    "2.8 in mid-2023, even among incidents from the same months. NASA had "
    "changed how it tags reports, so most of that drop was not about safety. "
    "All comparisons use 2024 vs 2025, which average the same number of "
    "labels per report (2.76 and 2.74). This check also removed two false "
    "findings: ground incursions and track/heading deviations."
)
show_chart(
    "coding_change_check.png",
    "Anomaly labels per report in processing order",
)
