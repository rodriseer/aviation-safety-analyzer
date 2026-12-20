"""Write the JSON the Next.js site reads, from results already on disk.

Four files land in web/data/:

  families.json       one entry per anomaly family: how its share moved, what
                      the family means in plain English, and the five reports
                      picked for it with the ideas the judge let through
  escape_slides.json  the keyword counts behind the escape slide finding, by
                      month and by year, with its five reports
  ai_check.json       every graded idea's verdicts, what they add up to, and
                      the two models compared on the same ten reports
  site_summary.json   the size of the data, the study window, the classifier
                      against its baseline, and which models did the work
  co_occurrence.json  the 14 by 14 grid of how often two families are named
                      in the same report

Nothing is computed here that another script already computes. The shares come
from the trends table, the escape slide matching from inspect_other_unknown,
the strict rule from the judge, and the file names from the dataset table, so
a number on the site cannot drift away from the number in the results folder.

Reads the database and results/; writes only to web/data/.
"""

import csv
import json
import re
from pathlib import Path

import pandas as pd
from sqlalchemy import text

from clean_asrs import STUDY_MONTHS, STUDY_YEARS
from generate_prevention_ideas import DATASETS, RESULTS_FOLDER

# The escape slide question belongs to inspect_other_unknown, so the matching,
# the monthly table and the two compared years all come from there. fetch_reports
# is renamed on the way in: find_similar_reports has a different function of the
# same name, and the two are easy to confuse.
from inspect_other_unknown import (
    COMPARISON_YEARS,
    DOOR_SLIDE_PHRASES,
    LABEL_UNDER_TEST,
    add_door_slide_flag,
    build_door_slide_month_table,
    fetch_reports as fetch_reports_for_slide_check,
    find_reports_with,
)
# explain_increases is the script that already splits a flight phase cell and
# attaches each anomaly label's family. Importing its helpers rather than
# writing them again is what keeps the site's phase counts identical to the
# analysis's own. It costs a few seconds, because it loads matplotlib to draw
# its chart, which nothing here uses.
from statsmodels.stats.proportion import proportion_confint, proportions_ztest

from analyze_anomaly_trends import CONFIDENCE_LEVEL, SIGNIFICANCE_LEVEL
from check_coding_change import fetch_reports as fetch_reports_for_coding_check
from profile_components import PART_ORDER, part_for
from explain_increases import (
    ANOMALY_SQL_COLUMN,
    FLIGHT_PHASE_SQL_COLUMN,
    MISSING_VALUE_LABEL,
    add_families,
    split_cell_into_rows,
)
from judge_prevention_ideas import MODEL as JUDGE_MODEL
from judge_prevention_ideas import is_strictly_good, paths_for
from load_to_postgres import REPORTS_TABLE_NAME, make_database_engine

PROJECT_FOLDER = Path(__file__).resolve().parent.parent
WEB_DATA_FOLDER = PROJECT_FOLDER / "web" / "data"
PLAIN_LANGUAGE_FILE = PROJECT_FOLDER / "reference" / "family_plain_language.csv"
ANOMALY_FAMILIES_FILE = PROJECT_FOLDER / "reference" / "anomaly_families.csv"
REPORTER_ROLES_FILE = PROJECT_FOLDER / "reference" / "reporter_roles.csv"
FLIGHT_PHASES_FILE = PROJECT_FOLDER / "reference" / "flight_phases.csv"
FAMILY_SHARES_FILE = RESULTS_FOLDER / "anomaly_family_shares_by_year.csv"
CLASSIFIER_METRICS_FILE = RESULTS_FOLDER / "classifier_metrics.json"

# Which run supplies which part of the site. The ten-report runs are the two
# models asked the same questions; the by-family run is the main study.
FAMILY_DATASET = "by-family"
LATER_MODEL_DATASET = "sample-opus"
EARLIER_MODEL_DATASET = "sample"

# The group name generate_prevention_ideas gives the five reports it drew for
# the escape slide question.
ESCAPE_SLIDE_GROUP = "escape slide"

# Every family must appear in all three places, or some page would be built
# from a family one of them has never heard of.
EXPECTED_FAMILY_COUNT = 14

# NASA gives a family this sub-label when it has no sub-divisions at all.
# Printing "Includes: All Types" would tell a reader nothing, so families
# whose only sub-label is this one get no "Includes" line.
EMPTY_SUB_LABEL = "All Types"

# What the review sheet's short list names are called on the site. "similar"
# is too terse to read as a source on a page.
SOURCE_LABELS = {"reporter": "reporter", "similar": "similar report"}

# Percentages are rounded for the site; p values and the classifier's scores
# are not, because rounding 5.6e-07 to two decimals would print it as 0.
SHARE_DECIMALS = 2

# Who reported it: ASRS records the first reporter's job here.
PERSON_FUNCTION_SQL_COLUMN = "person_1_function"

# The part a report says was involved, and NASA's own one-line summary.
PART_SQL_COLUMN = "component_aircraft_component"
SYNOPSIS_SQL_COLUMN = "report_1_synopsis"

# How many of a part's own component values, linked problem types and
# example reports the aircraft panel shows.
TOP_VALUES_PER_PART = 5
LINKED_PROBLEMS_PER_PART = 2
EXAMPLES_PER_PART = 2

# Why the aircraft drawing divides by reports that named a part. Carried into
# the JSON so the page can say it rather than assert it.
PART_DENOMINATOR_NOTE = (
    "Shares are of reports that named an aircraft part, not of all reports. "
    "The part columns are filled in on about 42% of 2024 reports and 45% of "
    "2025 reports, so dividing by all reports would turn that rise in "
    "paperwork into a rise in every part. A report can name more than one "
    "part, so these shares add up to more than 100%."
)

# How many other families the "often named with" list keeps.
OFTEN_WITH_COUNT = 3

# What the overall role and phase breakdowns are called in error messages.
# They are built by the same function as the per-family ones, which names a
# family when it refuses a value, so they need something to be called.
ALL_REPORTS_LABEL = "all reports"

# What the overall breakdowns are for: a problem page draws each role's bar
# against the share for every report, so a reader can see how the people who
# report one problem differ from the people who report anything at all.
OVERALL_NOTE = (
    "The same shares across every report in the compared years, so one "
    "problem's groups can be read against the whole dataset."
)

# The family the export prints in full at the end, so the months and phases
# can be read straight off against the figures quoted in README.md.
CHECK_FAMILY = "Deviation - Speed"

# ASRS lets one report name several flight phases and several reporter
# functions, and a report can carry labels from several anomaly families. Each
# report is counted once per group, but it can land in more than one group, so
# a set of these shares can add up to more than 100%. It is not a rounding
# error and it should not be "fixed" by scaling the shares down.
#
# This sentence is carried into the JSON as well, so the site can repeat it to
# a reader who notices the same thing.
MULTI_VALUE_NOTE = (
    "A report can name more than one of these, so a report is counted once in "
    "each group it names and these shares can add up to more than 100%."
)

# Reports that recorded nothing are left out of the shares, so the groups can
# be compared with each other, and counted separately as not_recorded.
NOT_RECORDED_NOTE = (
    "Reports that recorded nothing here are left out of the shares and counted "
    "as not_recorded."
)


def check_share(value, description):
    """Refuse a percentage that cannot be one, naming where it came from."""
    if value is None or pd.isna(value):
        return  # A month outside the export has no share, which is not a bad one.
    if not 0 <= value <= 100:
        raise ValueError(
            f"{description} is {value}, which is not a percentage between 0 "
            "and 100. The results file it came from is wrong, so nothing was "
            "exported."
        )


def round_share(value):
    """Round a percentage for the site, keeping a missing one missing."""
    if value is None or pd.isna(value):
        return None
    return round(float(value), SHARE_DECIMALS)


def load_plain_language():
    """Read the plain English name and meaning written for each family."""
    if not PLAIN_LANGUAGE_FILE.exists():
        raise ValueError(f"{PLAIN_LANGUAGE_FILE} does not exist.")
    with open(PLAIN_LANGUAGE_FILE, encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    return {
        row["family"]: {"plain_name": row["plain_name"], "means": row["means"]}
        for row in rows
    }


def load_sub_labels():
    """Read the sub-labels NASA divides each family into.

    anomaly_families.csv maps every anomaly label to its family, so a label
    starts with its family's name: "Ground Incursion Runway" belongs to
    "Ground Incursion". Cutting that prefix off leaves the part that says
    what the sub-label actually is ("Runway").

    The labels come back most common first, because report_count says how
    many reports carry each one, and a reader skimming an "Includes" line
    should meet the usual cases before the rare ones.
    """
    if not ANOMALY_FAMILIES_FILE.exists():
        raise ValueError(f"{ANOMALY_FAMILIES_FILE} does not exist.")
    with open(ANOMALY_FAMILIES_FILE, encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))

    sub_labels = {}
    for row in rows:
        family = row["anomaly_family"]
        label = row["anomaly_label"]
        if not label.startswith(family):
            raise ValueError(
                f"{ANOMALY_FAMILIES_FILE.name} maps {label!r} to family "
                f"{family!r}, but the label does not start with the family "
                "name, so the sub-label cannot be read off it."
            )
        sub_label = label[len(family):].strip()
        if sub_label == EMPTY_SUB_LABEL:
            # Keep the family, drop the label: the family still has to appear
            # in the check below even when it has nothing to list.
            sub_labels.setdefault(family, [])
            continue
        sub_labels.setdefault(family, []).append(
            (int(row["report_count"]), sub_label)
        )

    return {
        family: [label for _, label in sorted(labels, reverse=True)]
        for family, labels in sub_labels.items()
    }


def load_family_shares():
    """Read each family's two compared years out of the trends table."""
    if not FAMILY_SHARES_FILE.exists():
        raise ValueError(
            f"{FAMILY_SHARES_FILE} does not exist. Run analyze_anomaly_trends.py first."
        )
    table = pd.read_csv(FAMILY_SHARES_FILE)

    shares = {}
    for row in table.to_dict("records"):
        family = row["anomaly_family"]
        entry = {}
        for year in COMPARISON_YEARS:
            for column in (f"share_{year}", f"ci_low_{year}", f"ci_high_{year}"):
                check_share(row[column], f"{column} of {family}")
                entry[column] = round_share(row[column])
        entry["change_points"] = round_share(row["change_points"])
        # Not rounded: see SHARE_DECIMALS.
        entry["p_value"] = float(row["p_value"])
        entry["significant"] = bool(row["significant"])
        entry["coding_sensitive"] = bool(row["coding_sensitive"])
        shares[family] = entry
    return shares


def load_ideas_run(dataset):
    """Read what the generator wrote for one run."""
    ideas_file = RESULTS_FOLDER / DATASETS[dataset]["ideas"]
    if not ideas_file.exists():
        raise ValueError(
            f"{ideas_file} does not exist. Run "
            f"'python src/generate_prevention_ideas.py' for {dataset} first."
        )
    return json.loads(ideas_file.read_text(encoding="utf-8"))


def parse_cited_acns(cited, row_number, judged_file):
    """Turn a row's "1,977,439; 1,994,996" into [1977439, 1994996].

    The site links each idea to the reports it came from, so an ACN that is
    not a number would become a dead link. It stops the export instead.
    """
    acns = []
    for piece in str(cited).split(";"):
        cleaned = piece.strip().replace(",", "")
        if not cleaned:
            continue
        if not cleaned.isdigit():
            raise ValueError(
                f"row {row_number} of {judged_file} cites {piece.strip()!r}, "
                "which is not a number. Every cited ACN has to be one."
            )
        acns.append(int(cleaned))
    return acns


def load_judged_ideas(dataset):
    """Read one run's graded ideas, in order and grouped by the report each is for."""
    judged_file = paths_for(dataset)["judged"]
    if not judged_file.exists():
        raise ValueError(
            f"{judged_file} does not exist. Run "
            f"'python src/judge_prevention_ideas.py judge {dataset}' first."
        )
    with open(judged_file, encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))

    by_acn = {}
    for row in rows:
        row["cited_acn_numbers"] = parse_cited_acns(
            row["cited_acns"], row["row_number"], judged_file
        )
        by_acn.setdefault(int(row["query_acn"]), []).append(row)
    return rows, by_acn


def idea_entry(row):
    """One idea as a page shows it: the text, where it came from, what it cites."""
    return {
        "idea": row["idea"],
        "source": SOURCE_LABELS[row["list"]],
        "cited_acns": row["cited_acn_numbers"],
    }


def split_ideas(rows):
    """Split one report's graded ideas into fixes, causes and a hidden count.

    fixes and causes are the two halves of the judge's own strict rule, split
    by whether the idea says what to do differently: a fix does, a cause only
    names what went wrong. Everything the judge did not pass is counted but
    not shown, so a page can say how much was held back without printing it.
    """
    fixes = []
    causes = []
    hidden = 0
    for row in rows:
        if not is_strictly_good(row):
            hidden += 1
        elif row.get("actionable") == "yes":
            fixes.append(idea_entry(row))
        else:
            causes.append(idea_entry(row))
    return {"fixes": fixes, "causes": causes, "hidden": hidden}


def report_entry(record, ideas_by_acn):
    """One picked report: what happened, and what the judge let through for it."""
    answer = record.get("answer") or {}
    entry = {
        "acn": int(record["acn"]),
        "incident_date": record["incident_date"],
        "summary": answer.get("summary", ""),
    }
    # A report whose ideas were all rejected, or that produced none at all,
    # still belongs on the page: empty lists are part of the picture.
    entry.update(split_ideas(ideas_by_acn.get(int(record["acn"]), [])))
    return entry


def load_reporter_roles():
    """Read the plain role each ASRS reporter function belongs to.

    ASRS records the reporter's job as free text drawn from a long list: 83
    different values across the two compared years, from "Pilot Flying" to
    "Student Pillot". reporter_roles.csv maps every one of them to one of
    seven plain roles.

    Two of those decisions were checked against the data rather than guessed:

      * "Instructor" (1,025 reports) and "Trainee" (122) exist for both pilots
        and controllers. Their location column puts 96.0% and 96.7% of them in
        an aircraft, and only 1.5% and 1.6% in an ATC facility, so both map to
        Pilot.
      * "Inspector" (18 reports) could be a company inspector or a government
        one. None of the 18 reports comes from a government or FAA
        organization: 9 are Air Carrier and 3 Contracted Service, and 17 of
        the 18 sit in a hangar, a repair facility or on the ramp. So it maps
        to Maintenance.

    The roles come back in the order the site should show them, commonest
    first, worked out from the counts in the file rather than typed in.
    """
    if not REPORTER_ROLES_FILE.exists():
        raise ValueError(f"{REPORTER_ROLES_FILE} does not exist.")
    with open(REPORTER_ROLES_FILE, encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))

    by_value = {row["function_value"]: row["plain_role"] for row in rows}

    reports_per_role = {}
    for row in rows:
        reports_per_role[row["plain_role"]] = reports_per_role.get(
            row["plain_role"], 0
        ) + int(row["report_count"])
    order = sorted(reports_per_role, key=lambda role: (-reports_per_role[role], role))

    return by_value, order


def load_flight_phases():
    """Read the phase group each raw flight phase value belongs to.

    The groups come back in flight order (parked, taxi, takeoff, climb,
    cruise, descent, approach, landing, drone operations, other), which the
    file carries as sort_order so the order is data rather than code.
    """
    if not FLIGHT_PHASES_FILE.exists():
        raise ValueError(f"{FLIGHT_PHASES_FILE} does not exist.")
    with open(FLIGHT_PHASES_FILE, encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))

    by_value = {row["flight_phase_value"]: row["phase_group"] for row in rows}

    order_of_group = {}
    for row in rows:
        group = row["phase_group"]
        position = int(row["sort_order"])
        if order_of_group.setdefault(group, position) != position:
            raise ValueError(
                f"{FLIGHT_PHASES_FILE.name} gives {group!r} two different "
                "sort_order values, so the phases cannot be put in order."
            )
    order = sorted(order_of_group, key=lambda group: order_of_group[group])

    return by_value, order


def make_slug(plain_name):
    """Turn a plain name into an id for a URL: "Wrong speed" -> "wrong-speed"."""
    slug = re.sub(r"[^a-z0-9]+", "-", plain_name.lower()).strip("-")
    if not slug:
        raise ValueError(
            f"{plain_name!r} has no letters or digits in it, so it cannot "
            "become an id for a web address."
        )
    return slug


def build_slugs(plain_language):
    """One id per family, refusing to continue if two families share one.

    Two families with the same id would give the site two different pages at
    the same address, and whichever loaded second would win.
    """
    slugs = {
        family: make_slug(info["plain_name"])
        for family, info in plain_language.items()
    }

    families_by_slug = {}
    for family, slug in sorted(slugs.items()):
        if slug in families_by_slug:
            raise ValueError(
                f"{family!r} and {families_by_slug[slug]!r} both turn into the "
                f"id {slug!r}. Change one of their plain names in "
                f"{PLAIN_LANGUAGE_FILE.name}."
            )
        families_by_slug[slug] = family

    return slugs


def fetch_report_attributes():
    """Read one row per report of the two compared years.

    The multi-value cells are left whole, for split_cell_into_rows to open
    up, so the splitting matches the analysis exactly. The synopsis comes
    along in the same read: it is NASA's own one-line summary of a report,
    and the aircraft panel quotes two of them per part.
    """
    engine = make_database_engine()
    with engine.connect() as connection:
        # PostgreSQL itself refuses any write for the rest of this transaction.
        connection.execute(text("SET TRANSACTION READ ONLY"))
        return pd.read_sql(
            text(
                f"SELECT acn, incident_year, incident_month, "
                f"{ANOMALY_SQL_COLUMN} AS anomaly_cell, "
                f"{FLIGHT_PHASE_SQL_COLUMN} AS phase_cell, "
                f"{PERSON_FUNCTION_SQL_COLUMN} AS function_cell, "
                f"{PART_SQL_COLUMN} AS component_cell, "
                f"{SYNOPSIS_SQL_COLUMN} AS synopsis "
                f"FROM {REPORTS_TABLE_NAME} "
                # = ANY of an array, rather than IN, so the two years travel
                # as one parameter instead of being written into the query.
                f"WHERE incident_year = ANY(:years)"
            ),
            connection,
            params={"years": list(COMPARISON_YEARS)},
        )


def build_report_families(reports):
    """One row per report per family it belongs to.

    A report naming two labels from the same family belongs to that family
    once, so every count built on this frame counts reports, not labels.
    """
    anomaly_rows = add_families(
        split_cell_into_rows(reports, "anomaly_cell", "anomaly_label")
    )
    return anomaly_rows.drop_duplicates(subset=["acn", "anomaly_family"])


def check_months_complete(family, monthly):
    """Refuse a family missing a month, which would leave a hole in a chart."""
    expected = {
        (year, month) for year in COMPARISON_YEARS for month in STUDY_MONTHS
    }
    present = {(row["year"], row["month"]) for row in monthly}
    if present != expected:
        missing = sorted(expected - present)
        extra = sorted(present - expected)
        raise ValueError(
            f"the monthly table for {family!r} does not cover the study "
            f"window exactly. Missing: {missing}. Unexpected: {extra}."
        )


def build_monthly(report_families, family, reports_per_year_month):
    """This family's reports, every month's reports, and the share, per month."""
    in_family = report_families[report_families["anomaly_family"] == family]

    monthly = []
    for year in COMPARISON_YEARS:
        for month in STUDY_MONTHS:
            in_month = in_family[
                (in_family["incident_year"] == year)
                & (in_family["incident_month"] == month)
            ]
            reports = in_month["acn"].nunique()
            all_reports = reports_per_year_month[(year, month)]
            share = reports / all_reports * 100
            check_share(share, f"{family!r} in {year}-{month:02d}")
            monthly.append(
                {
                    "year": int(year),
                    "month": int(month),
                    "reports": int(reports),
                    "all_reports": int(all_reports),
                    "share": round_share(share),
                }
            )
    return monthly


def build_breakdown(
    reports, family, family_acns, cell_column, value_column, mapping, order,
    group_key, reference_name,
):
    """Share of one family's reports in each group, for both years.

    The denominator is the family's reports that recorded something, not all
    of its reports, so the groups can be compared with each other. The reports
    that recorded nothing are counted as not_recorded instead of vanishing.
    """
    in_family = reports[reports["acn"].isin(family_acns)]
    rows = split_cell_into_rows(in_family, cell_column, value_column)

    unmapped = sorted(
        set(rows[value_column]) - set(mapping) - {MISSING_VALUE_LABEL}
    )
    if unmapped:
        raise ValueError(
            f"{reference_name} has never heard of {unmapped}, found on reports "
            f"for {family!r}. Add them to that file, or nothing is exported."
        )

    rows = rows.assign(group=rows[value_column].map(mapping))
    recorded = rows[rows[value_column] != MISSING_VALUE_LABEL]

    years = []
    for year in COMPARISON_YEARS:
        year_reports = in_family.loc[
            in_family["incident_year"] == year, "acn"
        ].nunique()
        in_year = recorded[recorded["incident_year"] == year]
        with_a_value = in_year["acn"].nunique()

        groups = []
        for group in order:
            group_reports = in_year.loc[in_year["group"] == group, "acn"].nunique()
            share = group_reports / with_a_value * 100 if with_a_value else None
            check_share(share, f"{group!r} of {family!r} in {year}")
            groups.append(
                {
                    group_key: group,
                    "reports": int(group_reports),
                    "share": round_share(share),
                }
            )

        years.append(
            {
                "year": int(year),
                "reports": int(year_reports),
                "reports_counted": int(with_a_value),
                "not_recorded": int(year_reports - with_a_value),
                "groups": groups,
            }
        )

    return {"note": f"{MULTI_VALUE_NOTE} {NOT_RECORDED_NOTE}", "order": list(order), "years": years}


def build_often_with(report_families, family, plain_language, slugs):
    """The families most often named in the same report as this one.

    Read as: of the reports carrying this family, this percent also carry that
    one. Both compared years together, because this says how two kinds of
    problem go together rather than how either one moved.
    """
    family_acns = set(
        report_families.loc[report_families["anomaly_family"] == family, "acn"]
    )
    if not family_acns:
        return []

    others = report_families[
        report_families["acn"].isin(family_acns)
        & (report_families["anomaly_family"] != family)
    ]
    counts = others.groupby("anomaly_family")["acn"].nunique()

    entries = []
    for other, reports in counts.items():
        share = reports / len(family_acns) * 100
        check_share(share, f"{other!r} alongside {family!r}")
        entries.append(
            {
                "family": other,
                "plain_name": plain_language[other]["plain_name"],
                "slug": slugs[other],
                "reports": int(reports),
                "share": round_share(share),
            }
        )

    entries.sort(key=lambda entry: (-entry["reports"], entry["family"]))
    return entries[:OFTEN_WITH_COUNT]


def build_co_occurrence(report_families, plain_language, slugs):
    """The whole 14 by 14 grid of how often two families share a report.

    Every cell is the share of the ROW family's reports that also carry the
    column family, with the counts behind it. The grid is deliberately not
    symmetric: a small family can sit inside a large one most of the time
    while barely denting the large one's share.
    """
    acns_by_family = {
        family: set(
            report_families.loc[report_families["anomaly_family"] == family, "acn"]
        )
        for family in sorted(plain_language)
    }

    rows = []
    for row_family in sorted(plain_language):
        row_acns = acns_by_family[row_family]
        cells = []
        for column_family in sorted(plain_language):
            both = len(row_acns & acns_by_family[column_family])
            share = both / len(row_acns) * 100 if row_acns else None
            check_share(share, f"{column_family!r} alongside {row_family!r}")
            cells.append(
                {
                    "family": column_family,
                    "slug": slugs[column_family],
                    "both": int(both),
                    "share": round_share(share),
                }
            )
        rows.append(
            {
                "family": row_family,
                "plain_name": plain_language[row_family]["plain_name"],
                "slug": slugs[row_family],
                "reports": len(row_acns),
                "cells": cells,
            }
        )

    return {
        "note": (
            "Each cell is the share of the row family's reports that also "
            f"carry the column family. {MULTI_VALUE_NOTE} The grid is not "
            "symmetric: a small family can sit inside a large one most of the "
            "time while barely moving the large one's share."
        ),
        "compared_years": [int(year) for year in COMPARISON_YEARS],
        "rows": rows,
    }


def build_family_views(reports, report_families, plain_language, slugs, roles, phases):
    """The four new views, per family: id, months, phases, roles, neighbours."""
    role_by_value, role_order = roles
    phase_by_value, phase_order = phases

    reports_per_year_month = (
        reports.groupby(["incident_year", "incident_month"])["acn"].nunique().to_dict()
    )

    views = {}
    for family in sorted(plain_language):
        family_acns = set(
            report_families.loc[report_families["anomaly_family"] == family, "acn"]
        )
        monthly = build_monthly(report_families, family, reports_per_year_month)
        check_months_complete(family, monthly)

        views[family] = {
            "slug": slugs[family],
            "monthly": monthly,
            "phases": build_breakdown(
                reports, family, family_acns, "phase_cell", "flight_phase",
                phase_by_value, phase_order, "phase", FLIGHT_PHASES_FILE.name,
            ),
            "reporter_roles": build_breakdown(
                reports, family, family_acns, "function_cell", "reporter_function",
                role_by_value, role_order, "role", REPORTER_ROLES_FILE.name,
            ),
            "often_with": build_often_with(
                report_families, family, plain_language, slugs
            ),
        }
    return views


def build_overall_breakdowns(reports, roles, phases):
    """The same role and phase shares, but across every report, not one family.

    This runs build_breakdown with every report's acn in place of one
    family's. Using the same function, and not a second count written beside
    it, is the point: the overall share a bar is measured against cannot
    drift away from the per-family share the bar itself shows.
    """
    role_by_value, role_order = roles
    phase_by_value, phase_order = phases
    every_acn = set(reports["acn"])

    overall = {
        "note": OVERALL_NOTE,
        "reporter_roles": build_breakdown(
            reports, ALL_REPORTS_LABEL, every_acn, "function_cell",
            "reporter_function", role_by_value, role_order, "role",
            REPORTER_ROLES_FILE.name,
        ),
        "phases": build_breakdown(
            reports, ALL_REPORTS_LABEL, every_acn, "phase_cell",
            "flight_phase", phase_by_value, phase_order, "phase",
            FLIGHT_PHASES_FILE.name,
        ),
    }
    check_overall_breakdowns(overall)
    return overall


def check_overall_breakdowns(overall):
    """Refuse to export overall shares the site could not line up by name.

    Each bar on a problem page is drawn against the overall share with the
    same name, so a missing year or a renamed group would quietly draw the
    marker in the wrong place instead of failing.
    """
    for view, key in (("reporter_roles", "role"), ("phases", "phase")):
        breakdown = overall[view]
        years = [year["year"] for year in breakdown["years"]]
        if years != [int(year) for year in COMPARISON_YEARS]:
            raise ValueError(
                f"overall {view} covers {years}, not {list(COMPARISON_YEARS)}"
            )
        for year in breakdown["years"]:
            names = [group[key] for group in year["groups"]]
            if names != breakdown["order"]:
                raise ValueError(
                    f"overall {view} for {year['year']} lists {names}, which is "
                    f"not the order {breakdown['order']}"
                )
            if year["reports_counted"] == 0:
                raise ValueError(
                    f"overall {view} for {year['year']} counted no reports, so "
                    f"every share would be empty"
                )


def check_family_lists(shares, plain_language, sub_labels):
    """Refuse to export unless all three reference files name the same 14 families.

    These three are the authoritative lists: the trends table says how each
    family moved, the plain-language file says what it means, and the anomaly
    file says which sub-labels it covers. Counting to 14 is not enough on its
    own, because a family misspelled in one of them would still count and
    would then be exported with the others' values missing.
    """
    sources = {
        FAMILY_SHARES_FILE.name: set(shares),
        PLAIN_LANGUAGE_FILE.name: set(plain_language),
        ANOMALY_FAMILIES_FILE.name: set(sub_labels),
    }
    for name, families in sources.items():
        if len(families) != EXPECTED_FAMILY_COUNT:
            raise ValueError(
                f"{name} names {len(families)} families, not "
                f"{EXPECTED_FAMILY_COUNT}: {sorted(families)}"
            )

    # Reported as what each file is MISSING rather than what it has extra, so
    # the message points at the file to fix.
    every_family = set.union(*sources.values())
    missing = {
        name: sorted(every_family - families)
        for name, families in sources.items()
        if every_family - families
    }
    if missing:
        raise ValueError(
            "the two reference files do not name the same families, so they "
            f"cannot be joined. Missing: {missing}"
        )


def build_families(run, ideas_by_acn, shares, plain_language, sub_labels, views):
    """Build one entry per family: its trend, its meaning, and its five reports."""
    check_family_lists(shares, plain_language, sub_labels)

    records_by_family = {}
    for record in run["reports"]:
        records_by_family.setdefault(record["family"], []).append(record)

    # Checked against the reference list rather than against the run's own
    # families, so a family the run never reached is reported as having no
    # reports instead of quietly disappearing from the site.
    unknown = sorted(set(records_by_family) - set(plain_language))
    if unknown:
        raise ValueError(
            f"{DATASETS[FAMILY_DATASET]['ideas']} picked reports for families "
            f"that {PLAIN_LANGUAGE_FILE.name} has never heard of: {unknown}"
        )

    families = []
    for family in sorted(plain_language):
        records = records_by_family.get(family, [])
        if not records:
            raise ValueError(
                f"no reports were picked for {family!r} in "
                f"{DATASETS[FAMILY_DATASET]['ideas']}, so the site would have "
                "an empty page for it."
            )
        families.append(
            {
                "family": family,
                "slug": views[family]["slug"],
                "plain_name": plain_language[family]["plain_name"],
                "means": plain_language[family]["means"],
                "sub_labels": sub_labels[family],
                **shares[family],
                "monthly": views[family]["monthly"],
                "phases": views[family]["phases"],
                "reporter_roles": views[family]["reporter_roles"],
                "often_with": views[family]["often_with"],
                "reports": [report_entry(record, ideas_by_acn) for record in records],
            }
        )
    return families


# The escape slide section shows the same rise measured three ways. These are
# the counts the README states for each one. They are asserted rather than
# trusted: if the data stops matching the write-up, the export stops instead
# of quietly publishing a number the README contradicts.
README_MEASURE_COUNTS = {
    "narratives": {2024: 5, 2025: 79},
    "other_unknown": {2024: 57, 2025: 186},
    "doors_part": {2024: 56, 2025: 190},
}

# The part whose own row already holds the third measurement.
DOORS_PART_SLUG = "doors-and-escape-slides"


def wilson_range(count, total):
    """The 95% Wilson interval for a count out of a total, as percentages."""
    low, high = proportion_confint(
        count,
        total,
        alpha=1 - CONFIDENCE_LEVEL,
        method="wilson",
    )
    return round_share(low * 100), round_share(high * 100)


def measure_entry(key, name, what_of, counts, totals):
    """One of the three measurements, with its ranges and its test."""
    years = []
    for year in COMPARISON_YEARS:
        year = int(year)
        count, total = counts[year], totals[year]
        share = count / total * 100
        check_share(share, f"{key} in {year}")
        low, high = wilson_range(count, total)
        years.append(
            {
                "year": year,
                "reports": count,
                "of_reports": total,
                "share": round_share(share),
                "ci_low": low,
                "ci_high": high,
            }
        )

    _z, p_value = proportions_ztest(
        [counts[int(year)] for year in COMPARISON_YEARS],
        [totals[int(year)] for year in COMPARISON_YEARS],
    )

    return {
        "key": key,
        "name": name,
        "what_of": what_of,
        "years": years,
        "p_value": float(p_value),
        "significant": bool(p_value < SIGNIFICANCE_LEVEL),
    }


def check_measures_match_readme(measures):
    """Stop the export if a measurement drifted away from the README."""
    for measure in measures:
        expected = README_MEASURE_COUNTS[measure["key"]]
        found = {year["year"]: year["reports"] for year in measure["years"]}
        if found != expected:
            raise ValueError(
                f"the {measure['key']!r} counts are {found}, but the README "
                f"says {expected}. Either the data changed and the README "
                f"needs updating, or this export is wrong. Nothing was written."
            )


def build_slide_measures(reports, years, aircraft_parts):
    """The same rise, counted three separate ways.

    All three come from counts another script already made: the keyword match
    and the label match from inspect_other_unknown, and the part count from
    the aircraft parts table built earlier in this run. Nothing is recounted
    here, so the three rows cannot drift away from the rest of the site.
    """
    all_per_year = {int(entry["year"]): entry["reports"] for entry in years}

    # 1. What the reporters themselves wrote.
    narratives = measure_entry(
        "narratives",
        "The reporters’ own words",
        "of all reports",
        {int(entry["year"]): int(entry["mentions"]) for entry in years},
        all_per_year,
    )

    # 2. The label NASA's analysts put on the same reports.
    labelled = find_reports_with(reports, label=LABEL_UNDER_TEST)
    other_unknown_counts = {}
    for year in COMPARISON_YEARS:
        year = int(year)
        in_year = reports[reports["incident_year"] == year]
        other_unknown_counts[year] = int(in_year["acn"].isin(labelled).sum())
    other_unknown = measure_entry(
        "other_unknown",
        "NASA’s problem label",
        "of all reports",
        other_unknown_counts,
        all_per_year,
    )

    # 3. The part NASA's analysts recorded, taken from the row the parts list
    #    already draws, so both places show one number.
    part = next(
        entry for entry in aircraft_parts["parts"] if entry["slug"] == DOORS_PART_SLUG
    )
    doors_part = {
        "key": "doors_part",
        "name": "NASA’s part label",
        "what_of": "of reports that named a part",
        "years": [
            {
                "year": int(entry["year"]),
                "reports": int(entry["reports"]),
                "of_reports": int(entry["named_a_part"]),
                "share": entry["share"],
                "ci_low": entry["ci_low"],
                "ci_high": entry["ci_high"],
            }
            for entry in part["years"]
        ],
        "p_value": part["p_value"],
        "significant": part["significant"],
        "part_slug": part["slug"],
    }

    measures = [narratives, other_unknown, doors_part]
    check_measures_match_readme(measures)
    return measures


def build_escape_slides(run, ideas_by_acn, aircraft_parts):
    """Build the monthly counts, the yearly totals, and the five reports."""
    reports = add_door_slide_flag(fetch_reports_for_slide_check())
    month_table = build_door_slide_month_table(reports)

    months = []
    for row in month_table.itertuples():
        check_share(row.share, f"the share for {row.year}-{row.month:02d}")
        months.append(
            {
                "year": int(row.year),
                "month": int(row.month),
                "reports": int(row.reports),
                "mentions": int(row.mentions),
                # A month outside the export has no share. json.dump would
                # write that as a bare NaN, which no JSON reader accepts, so
                # the gap is carried as null instead.
                "share": round_share(row.share),
            }
        )

    years = []
    for year in COMPARISON_YEARS:
        in_year = reports[reports["incident_year"] == year]
        mentions = int(in_year["mentions_door_slide"].sum())
        share = mentions / len(in_year) * 100
        check_share(share, f"the share for {year}")
        years.append(
            {
                "year": int(year),
                "reports": int(len(in_year)),
                "mentions": mentions,
                "share": round_share(share),
            }
        )

    picked = [
        record for record in run["reports"] if record["group"] == ESCAPE_SLIDE_GROUP
    ]
    if not picked:
        raise ValueError(
            f"no report in {DATASETS[LATER_MODEL_DATASET]['ideas']} is in the "
            f"{ESCAPE_SLIDE_GROUP!r} group."
        )

    return {
        "phrases": DOOR_SLIDE_PHRASES,
        "months": months,
        "years": years,
        "measures": build_slide_measures(reports, years, aircraft_parts),
        "reports": [report_entry(record, ideas_by_acn) for record in picked],
    }


def build_model_comparison():
    """Compare the two models that were asked about the same ten reports."""
    entries = []
    asked_about = None
    for dataset in (EARLIER_MODEL_DATASET, LATER_MODEL_DATASET):
        run = load_ideas_run(dataset)
        rows, _by_acn = load_judged_ideas(dataset)
        acns = [int(record["acn"]) for record in run["reports"]]

        if asked_about is None:
            asked_about = acns
        elif acns != asked_about:
            raise ValueError(
                f"{EARLIER_MODEL_DATASET} and {dataset} were not asked about "
                "the same reports, so their rates are not comparable."
            )

        strict = sum(1 for row in rows if is_strictly_good(row))
        entries.append(
            {
                "dataset": dataset,
                "model": run.get("model", ""),
                "ideas": len(rows),
                "strict_passes": strict,
                "rate": round_share(100 * strict / len(rows)) if rows else None,
            }
        )
    return {"reports": len(asked_about), "rule": "supported = yes and relevant = yes",
            "models": entries}


def build_ai_check(judged_rows, comparison, families, generating_models, judging_model):
    """Build every graded idea's verdicts, the totals, and the model comparison.

    The report count and the two model names are carried here as well as in
    site_summary.json, so the page that explains the check can read every
    number it states from one file.
    """
    ideas = []
    for row in judged_rows:
        ideas.append(
            {
                "family": row.get("family", ""),
                "source": SOURCE_LABELS[row["list"]],
                "supported": row["supported"],
                "relevant": row["relevant"],
                "actionable": row["actionable"],
                # Whether the site shows this idea at all.
                "shown": is_strictly_good(row),
            }
        )

    totals_by_source = {}
    for label in SOURCE_LABELS.values():
        of_source = [idea for idea in ideas if idea["source"] == label]
        shown = [idea for idea in of_source if idea["shown"]]
        totals_by_source[label] = {
            "ideas": len(of_source),
            "shown": len(shown),
            "fixes": sum(1 for idea in shown if idea["actionable"] == "yes"),
            "causes": sum(1 for idea in shown if idea["actionable"] == "no"),
            "hidden": len(of_source) - len(shown),
        }

    written_by = next(
        entry["model"]
        for entry in generating_models
        if entry["dataset"] == FAMILY_DATASET
    )

    return {
        # How many reports the ideas were written for: five per family.
        "reports": sum(len(family["reports"]) for family in families),
        "ideas": ideas,
        "totals_by_source": totals_by_source,
        "models": {"writing": written_by, "judging": judging_model},
        "model_comparison": comparison,
    }


def fetch_reports_per_year():
    """Count every report in the database, by incident year."""
    engine = make_database_engine()
    with engine.connect() as connection:
        # PostgreSQL itself refuses any write for the rest of this transaction.
        connection.execute(text("SET TRANSACTION READ ONLY"))
        return pd.read_sql(
            text(
                f"SELECT incident_year, COUNT(*) AS reports "
                f"FROM {REPORTS_TABLE_NAME} GROUP BY incident_year "
                f"ORDER BY incident_year"
            ),
            connection,
        )


def build_aircraft_parts(reports, report_families, plain_language, slugs):
    """One entry per aircraft part, for the exploded drawing on the home page.

    The denominator is reports that named a part, not all reports. ASRS's
    component columns are filled in on 42.3% of 2024 reports and 45.4% of
    2025 reports, so dividing by all reports would hand every part a share of
    that 3.1-point rise in paperwork and call it a change in aircraft. Both
    numbers are carried into the JSON so a page can state them.

    The same two-proportion z-test the 14 families get, with the threshold
    divided by the number of parts.
    """
    first_year, last_year = COMPARISON_YEARS

    rows = split_cell_into_rows(reports, "component_cell", "component_value")
    rows = rows.assign(part=rows["component_value"].map(part_for))
    named = rows[rows["component_value"] != MISSING_VALUE_LABEL]

    # Reports that named any part at all, and every report, per year.
    named_per_year = {
        int(year): int(named.loc[named["incident_year"] == year, "acn"].nunique())
        for year in COMPARISON_YEARS
    }
    all_per_year = {
        int(year): int(reports.loc[reports["incident_year"] == year, "acn"].nunique())
        for year in COMPARISON_YEARS
    }
    for year, counted in named_per_year.items():
        if counted == 0:
            raise ValueError(f"no report named a part in {year}")

    entries = []
    for part in PART_ORDER:
        in_part = named[named["part"] == part]
        entry = {"part": part, "slug": make_slug(part), "years": []}
        counts = {}

        for year in COMPARISON_YEARS:
            year = int(year)
            in_year = in_part[in_part["incident_year"] == year]
            part_reports = int(in_year["acn"].nunique())
            counts[year] = part_reports

            share = part_reports / named_per_year[year] * 100
            check_share(share, f"{part!r} in {year}")
            low, high = proportion_confint(
                part_reports,
                named_per_year[year],
                alpha=1 - CONFIDENCE_LEVEL,
                method="wilson",
            )

            entry["years"].append(
                {
                    "year": year,
                    "reports": part_reports,
                    "named_a_part": named_per_year[year],
                    "all_reports": all_per_year[year],
                    "share": round_share(share),
                    "ci_low": round_share(low * 100),
                    "ci_high": round_share(high * 100),
                    "top_values": build_top_values(in_year),
                }
            )

        _z, p_value = proportions_ztest(
            count=[counts[first_year], counts[last_year]],
            nobs=[named_per_year[first_year], named_per_year[last_year]],
        )
        entry["change_points"] = round_share(
            entry["years"][1]["share"] - entry["years"][0]["share"]
        )
        entry["p_value"] = float(p_value)
        entry["problems"] = build_linked_problems(
            in_part, report_families, plain_language, slugs
        )
        entry["examples"] = build_part_examples(in_part, reports)
        entries.append(entry)

    # Bonferroni: ten parts tested at 5% each would throw up a false positive
    # about four times in ten, so each has to clear 0.05 divided by ten.
    threshold = SIGNIFICANCE_LEVEL / len(entries)
    for entry in entries:
        entry["significant"] = bool(entry["p_value"] < threshold)

    parts = {
        "note": PART_DENOMINATOR_NOTE,
        "significance_threshold": threshold,
        "order": list(PART_ORDER),
        "parts": entries,
    }
    check_aircraft_parts(parts, slugs)
    return parts


def build_top_values(in_year):
    """The component values a part was most often recorded as, in one year."""
    counted = (
        in_year.groupby("component_value")["acn"]
        .nunique()
        .sort_values(ascending=False)
        .head(TOP_VALUES_PER_PART)
    )
    return [
        {"value": str(value), "reports": int(reports)}
        for value, reports in counted.items()
    ]


def build_linked_problems(in_part, report_families, plain_language, slugs):
    """The problem types a part's reports most often fall under.

    Read as: of the reports naming this part, this many also carry that kind
    of problem. Both years together, because this says what tends to go wrong
    with a part rather than how either year moved.
    """
    part_acns = set(in_part["acn"])
    if not part_acns:
        return []

    matching = report_families[report_families["acn"].isin(part_acns)]
    counted = (
        matching.groupby("anomaly_family")["acn"]
        .nunique()
        .sort_values(ascending=False)
        .head(LINKED_PROBLEMS_PER_PART)
    )
    return [
        {
            "family": str(family),
            "plain_name": plain_language[family]["plain_name"],
            "slug": slugs[family],
            "reports": int(reports),
            "share": round_share(reports / len(part_acns) * 100),
        }
        for family, reports in counted.items()
        if family in plain_language
    ]


def build_part_examples(in_part, reports):
    """Two reports from the later year, with NASA's own one-line summary.

    The synopsis is NASA's writing, not this project's and not a model's, so
    the page labels it as theirs. A report with no synopsis is skipped rather
    than shown empty.

    Reports naming the part's most common value come first, so the examples
    show what the part usually stands for. Picking the first two by number
    would illustrate a part about doors with whatever report happened to
    have the lowest ACN.
    """
    _first_year, last_year = COMPARISON_YEARS
    recent = in_part[in_part["incident_year"] == last_year]
    if recent.empty:
        return []

    commonest = recent["component_value"].value_counts()
    ranked = (
        recent.assign(rank=recent["component_value"].map(commonest))
        .sort_values(["rank", "acn"], ascending=[False, True])
        .drop_duplicates(subset="acn")
    )

    synopses = reports.set_index("acn")["synopsis"]
    examples = []
    for row in ranked.itertuples(index=False):
        text_value = synopses.get(row.acn)
        if not isinstance(text_value, str) or not text_value.strip():
            continue
        examples.append(
            {
                "acn": int(row.acn),
                "value": str(row.component_value),
                "synopsis": text_value.strip(),
            }
        )
        if len(examples) == EXAMPLES_PER_PART:
            break
    return examples


def check_aircraft_parts(parts, slugs):
    """Refuse to export an aircraft the page could not draw or link.

    Every guard here is something that would fail quietly on the page: a
    missing part leaves a hole in the drawing, a stale slug makes a link that
    goes nowhere, and an empty synopsis prints a blank quotation.
    """
    known_slugs = set(slugs.values())
    entries = parts["parts"]

    if len(entries) != len(PART_ORDER):
        raise ValueError(
            f"aircraft_parts has {len(entries)} parts, not {len(PART_ORDER)}"
        )
    if [entry["part"] for entry in entries] != list(PART_ORDER):
        raise ValueError("aircraft parts are not in the drawing's order")
    if len({entry["slug"] for entry in entries}) != len(entries):
        raise ValueError("two aircraft parts share a slug")

    for entry in entries:
        years = [year["year"] for year in entry["years"]]
        if years != [int(year) for year in COMPARISON_YEARS]:
            raise ValueError(f"{entry['part']!r} covers {years}, not both years")

        for year in entry["years"]:
            check_share(year["share"], f"{entry['part']!r} in {year['year']}")
            if year["reports"] > year["named_a_part"]:
                raise ValueError(
                    f"{entry['part']!r} has more reports in {year['year']} than "
                    f"reports that named a part"
                )
            if year["named_a_part"] > year["all_reports"]:
                raise ValueError(
                    f"{year['year']} has more reports naming a part than reports"
                )

        for problem in entry["problems"]:
            if problem["slug"] not in known_slugs:
                raise ValueError(
                    f"{entry['part']!r} links to {problem['slug']!r}, which is "
                    f"not one of the {len(known_slugs)} problem pages"
                )

        for example in entry["examples"]:
            if not example["synopsis"]:
                raise ValueError(
                    f"{entry['part']!r} has an example with no synopsis"
                )


def print_aircraft_parts(parts):
    """Print the aircraft table, to be read against profile_components.py."""
    first_year, last_year = COMPARISON_YEARS
    print()
    print("aircraft parts, share of reports that named a part")
    first = parts["parts"][0]["years"][0]
    last = parts["parts"][0]["years"][1]
    print(
        f"  named a part: {first['named_a_part']:,} of {first['all_reports']:,} "
        f"in {first_year}, {last['named_a_part']:,} of {last['all_reports']:,} "
        f"in {last_year}"
    )
    print(f"  threshold: {parts['significance_threshold']:.5f}")
    print()
    print(f"  {'part':<34}{first_year:>13}{last_year:>13}{'change':>9}{'p':>11}  changed?")
    for entry in parts["parts"]:
        early, later = entry["years"]
        mark = "yes" if entry["significant"] else ""
        print(
            f"  {entry['part']:<34}"
            f"{early['reports']:>5} {early['share']:>5.1f}%"
            f"{later['reports']:>6} {later['share']:>5.1f}%"
            f"{entry['change_points']:>+8.1f}p{entry['p_value']:>11.2e}  {mark}"
        )


# The README's method facts, so the page explaining the work cannot drift
# away from the write-up. Each is checked before anything is written.
README_METHOD_FACTS = {
    "labels_before": 3.3,
    "labels_after": 2.8,
    "labels_2024": 2.76,
    "labels_2025": 2.74,
    "total_reports": 12_317,
    "reports_per_year": {2023: 3_467, 2024: 4_165, 2025: 4_685},
    "classifier_accuracy": 67.7,
    "classifier_baseline": 38.6,
}

# Where NASA's tagging stepped down, found by sorting on ACN in
# check_coding_change.py and reported in the README.
CODING_STEP_ACN = 2_010_000

# The source export, as the README records it.
SOURCE_NAME = "ASRS Database Online"
SOURCE_EXPORTED_ON = "2026-12-05"

# The four files that turn NASA's own labels into the groups this site shows.
GROUPING_FILES = {
    "problem types": "reference/anomaly_families.csv",
    "aircraft parts": "reference/aircraft_parts.csv",
    "reporter roles": "reference/reporter_roles.csv",
    "flight phases": "reference/flight_phases.csv",
}


def build_labels_per_report():
    """Average anomaly labels per report, before and after NASA's step.

    The counting is check_coding_change.py's, imported rather than copied, so
    the number on the page is the one that decided 2023 is not comparable.
    """
    reports = fetch_reports_for_coding_check()
    before = reports[reports["acn"] < CODING_STEP_ACN]["label_count"].mean()
    after = reports[reports["acn"] >= CODING_STEP_ACN]["label_count"].mean()
    by_year = [
        {
            "year": int(year),
            "labels": round(
                float(reports[reports["incident_year"] == year]["label_count"].mean()), 2
            ),
        }
        for year in STUDY_YEARS
    ]
    return {
        "step_acn": CODING_STEP_ACN,
        "before": round(float(before), 2),
        "after": round(float(after), 2),
        "by_year": by_year,
    }


def build_method(families, aircraft_parts, overall, classifier):
    """The facts about how the work was done, for the method section."""
    labels = build_labels_per_report()
    counts = {
        "problem types": len(families),
        "aircraft parts": len(aircraft_parts["parts"]),
        "reporter roles": len(overall["reporter_roles"]["order"]),
        "flight phases": len(overall["phases"]["order"]),
    }
    tests = len(families)

    method = {
        "source": {"name": SOURCE_NAME, "exported_on": SOURCE_EXPORTED_ON},
        "labels_per_report": labels,
        "testing": {
            "confidence_level": round(CONFIDENCE_LEVEL * 100),
            "significance_level": SIGNIFICANCE_LEVEL,
            "tests": tests,
            "threshold": SIGNIFICANCE_LEVEL / tests,
        },
        "groupings": [
            {"name": name, "count": counts[name], "file": path}
            for name, path in GROUPING_FILES.items()
        ],
    }
    check_method_matches_readme(method, classifier)
    return method


def check_method_matches_readme(method, classifier):
    """Stop the export if a method figure drifted away from the README."""
    labels = method["labels_per_report"]
    expected = README_METHOD_FACTS
    checks = [
        ("labels per report before the step", round(labels["before"], 1), expected["labels_before"]),
        ("labels per report after the step", round(labels["after"], 1), expected["labels_after"]),
        ("2024 labels per report", labels["by_year"][1]["labels"], expected["labels_2024"]),
        ("2025 labels per report", labels["by_year"][2]["labels"], expected["labels_2025"]),
        (
            "classifier accuracy",
            round(classifier["accuracy"] * 100, 1),
            expected["classifier_accuracy"],
        ),
        (
            "classifier baseline",
            round(classifier["baseline_accuracy"] * 100, 1),
            expected["classifier_baseline"],
        ),
    ]
    for name, found, wanted in checks:
        if found != wanted:
            raise ValueError(
                f"the {name} is {found}, but the README says {wanted}. Either "
                f"the data changed and the README needs updating, or this "
                f"export is wrong. Nothing was written."
            )


def build_site_summary(per_year, generating_models, overall, method_of):
    """Build the figures every page may want: size, window, classifier, models.

    method_of is called with the finished classifier block, so the method
    section's own checks can compare it against the README.
    """
    if not CLASSIFIER_METRICS_FILE.exists():
        raise ValueError(
            f"{CLASSIFIER_METRICS_FILE} does not exist. Run the classifier first."
        )
    metrics = json.loads(CLASSIFIER_METRICS_FILE.read_text(encoding="utf-8"))

    classifier = {
        "training_year": metrics["training_year"],
        "testing_year": metrics["testing_year"],
        "testing_reports": metrics["testing_reports"],
        "accuracy": metrics["test_accuracy"],
        "macro_f1": metrics["test_macro_f1"],
        "baseline_rule": metrics["baseline"]["rule"],
        "baseline_accuracy": metrics["baseline"]["accuracy"],
        "baseline_macro_f1": metrics["baseline"]["macro_f1"],
    }

    return {
        "total_reports": int(per_year["reports"].sum()),
        "reports_per_year": [
            {"year": int(row.incident_year), "reports": int(row.reports)}
            for row in per_year.itertuples()
        ],
        "study_window": {
            "years": [int(year) for year in STUDY_YEARS],
            "first_month": int(min(STUDY_MONTHS)),
            "last_month": int(max(STUDY_MONTHS)),
            "compared_years": [int(year) for year in COMPARISON_YEARS],
        },
        "classifier": classifier,
        "models": {"generating": generating_models, "judging": JUDGE_MODEL},
        # The role and phase shares across every report, for the markers a
        # problem page draws its own bars against.
        "overall": overall,
        # How the work was done, for the method section.
        "method": method_of(classifier),
    }


def write_json(name, data):
    """Write one file for the site: UTF-8, indented, with real characters kept."""
    WEB_DATA_FOLDER.mkdir(parents=True, exist_ok=True)
    path = WEB_DATA_FOLDER / name
    # newline="\n" keeps Windows from putting carriage returns in a file the
    # site build reads. allow_nan=False turns a stray NaN into an error here
    # rather than a file that no JSON reader can parse.
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False, allow_nan=False)
        handle.write("\n")
    return path


def print_escape_slide_totals(escape_slides):
    """Print the yearly escape slide counts for checking against the chart."""
    print()
    print("escape slide mentions by year")
    for year in escape_slides["years"]:
        print(
            f"  {year['year']}  {year['mentions']:>4} of {year['reports']:>6,} "
            f"reports  {year['share']:>5.2f}%"
        )

    print()
    print("the same rise, measured three ways")
    for measure in escape_slides["measures"]:
        print(f"  {measure['name']}  {measure['what_of']}")
        for year in measure["years"]:
            print(
                f"    {year['year']}  {year['reports']:>4} of "
                f"{year['of_reports']:>6,}  {year['share']:>5.2f}%  "
                f"95% range {year['ci_low']:.2f} to {year['ci_high']:.2f}%"
            )
        print(
            f"    p = {measure['p_value']:.3g}, "
            f"{'beats chance' if measure['significant'] else 'not past the bar'}"
        )


def print_family_totals(families):
    """Print the fixes and causes per family, and the total of the two."""
    print()
    print("ideas the judge let through, per family")
    header = f"  {'family':<38} {'fixes':>6} {'causes':>7} {'hidden':>7} {'reports':>8}"
    print(header)
    print("  " + "-" * (len(header) - 2))

    total_fixes = 0
    total_causes = 0
    for family in families:
        fixes = sum(len(report["fixes"]) for report in family["reports"])
        causes = sum(len(report["causes"]) for report in family["reports"])
        hidden = sum(report["hidden"] for report in family["reports"])
        total_fixes += fixes
        total_causes += causes
        print(
            f"  {family['family'][:38]:<38} {fixes:>6} {causes:>7} {hidden:>7} "
            f"{len(family['reports']):>8}"
        )

    print("  " + "-" * (len(header) - 2))
    print(f"  {'all families':<38} {total_fixes:>6} {total_causes:>7}")
    print()
    print(
        f"  {total_fixes} fixes + {total_causes} causes = "
        f"{total_fixes + total_causes} ideas shown on the site"
    )


def print_check_family(families, family_name):
    """Print one family's months and phases, for checking against README.md.

    Prints the months where the later year sits above the earlier one, and
    both years' phase shares, because those are the two claims the README
    makes about this family in words.
    """
    entry = next((f for f in families if f["family"] == family_name), None)
    if entry is None:
        raise ValueError(
            f"{family_name!r} is not one of the exported families, so the "
            "check at the end of the export cannot run."
        )

    first_year, last_year = COMPARISON_YEARS
    by_year_month = {(row["year"], row["month"]): row for row in entry["monthly"]}

    print()
    print(f"check: {entry['plain_name']} ({family_name}, id {entry['slug']})")
    print(f"  share of each month's reports, {first_year} against {last_year}")
    higher = []
    for month in STUDY_MONTHS:
        earlier = by_year_month[(first_year, month)]
        later = by_year_month[(last_year, month)]
        rose = later["share"] > earlier["share"]
        if rose:
            higher.append(month)
        print(
            f"    month {month:>2}  {earlier['share']:>5.2f}%  "
            f"{later['share']:>5.2f}%  {'higher' if rose else '':>6}"
            f"   ({earlier['reports']:>3} of {earlier['all_reports']:>4}, "
            f"{later['reports']:>3} of {later['all_reports']:>4})"
        )
    print(
        f"  {last_year} is higher in {len(higher)} of {len(STUDY_MONTHS)} "
        f"months: {higher}"
    )

    print()
    print(f"  flight phase, share of this family's reports in each year")
    phases = entry["phases"]
    counted = {year["year"]: year for year in phases["years"]}
    header = f"    {'phase':<20} {first_year:>16} {last_year:>16}"
    print(header)
    print("    " + "-" * (len(header) - 4))
    for position, phase in enumerate(phases["order"]):
        cells = []
        for year in COMPARISON_YEARS:
            group = counted[year]["groups"][position]
            cells.append(f"{group['share']:>6.2f}% ({group['reports']:>4})")
        print(f"    {phase:<20} {cells[0]:>16} {cells[1]:>16}")
    for year in COMPARISON_YEARS:
        counts = counted[year]
        print(
            f"    {year}: {counts['reports_counted']} of {counts['reports']} "
            f"reports recorded a phase, {counts['not_recorded']} did not"
        )
    print(f"    {MULTI_VALUE_NOTE}")


if __name__ == "__main__":
    plain_language = load_plain_language()
    sub_labels = load_sub_labels()
    shares = load_family_shares()
    slugs = build_slugs(plain_language)

    # One read of the two compared years feeds the months, the phases, the
    # roles and the whole co-occurrence grid.
    report_attributes = fetch_report_attributes()
    report_families = build_report_families(report_attributes)
    roles = load_reporter_roles()
    phases = load_flight_phases()
    views = build_family_views(
        report_attributes, report_families, plain_language, slugs, roles, phases
    )
    overall = build_overall_breakdowns(report_attributes, roles, phases)
    co_occurrence = build_co_occurrence(report_families, plain_language, slugs)
    aircraft_parts = build_aircraft_parts(
        report_attributes, report_families, plain_language, slugs
    )

    family_run = load_ideas_run(FAMILY_DATASET)
    family_rows, family_ideas_by_acn = load_judged_ideas(FAMILY_DATASET)
    slide_run = load_ideas_run(LATER_MODEL_DATASET)
    _slide_rows, slide_ideas_by_acn = load_judged_ideas(LATER_MODEL_DATASET)

    families = build_families(
        family_run, family_ideas_by_acn, shares, plain_language, sub_labels, views
    )
    escape_slides = build_escape_slides(
        slide_run, slide_ideas_by_acn, aircraft_parts
    )
    generating_models = [
        {"dataset": dataset, "model": load_ideas_run(dataset).get("model", "")}
        for dataset in (FAMILY_DATASET, EARLIER_MODEL_DATASET, LATER_MODEL_DATASET)
    ]
    ai_check = build_ai_check(
        family_rows,
        build_model_comparison(),
        families,
        generating_models,
        JUDGE_MODEL,
    )
    site_summary = build_site_summary(
        fetch_reports_per_year(),
        generating_models,
        overall,
        lambda classifier: build_method(families, aircraft_parts, overall, classifier),
    )

    print(f"writing to {WEB_DATA_FOLDER}")
    for name, data in (
        ("families.json", families),
        ("escape_slides.json", escape_slides),
        ("ai_check.json", ai_check),
        ("site_summary.json", site_summary),
        ("co_occurrence.json", co_occurrence),
        ("aircraft_parts.json", aircraft_parts),
    ):
        path = write_json(name, data)
        print(f"  wrote {path.name:<20} {path.stat().st_size:>9,} bytes")

    print_aircraft_parts(aircraft_parts)
    print_escape_slide_totals(escape_slides)
    print_family_totals(families)
    print_check_family(families, CHECK_FAMILY)
