"""Profile the ASRS component columns, reading only from PostgreSQL.

The site wants an aircraft drawing that comes apart, with each part carrying
how often reports involve it. Before any of that can be drawn, three things
have to be known: whether reporters fill these columns in at all, what the
values actually say, and whether the two compared years are filled in to the
same degree. A part that looks busier in 2025 only because 2025 is recorded
more carefully would be a finding about paperwork, not about aircraft.
"""

import pathlib
import re

import pandas as pd
from sqlalchemy import text

from statsmodels.stats.proportion import proportion_confint, proportions_ztest

from analyze_anomaly_trends import (
    COMPARISON_YEARS,
    CONFIDENCE_LEVEL,
    SIGNIFICANCE_LEVEL,
)
from load_to_postgres import REPORTS_TABLE_NAME, make_database_engine
from profile_columns import VALUE_SEPARATOR, check_column_exists, check_table_exists

# The columns ASRS uses to describe the part involved.
#
# component_manufacturer is left out on purpose: 10 reports in 2024 and 19 in
# 2025 fill it in, which is 0.2% and 0.4%. There is nothing to compare.
COMPONENT_COLUMNS = [
    "component_aircraft_component",
    "component_problem",
    "component_aircraft_reference",
]

# The one the drawing is built from.
PART_COLUMN = "component_aircraft_component"

TOP_VALUE_COUNT = 40

# How many of a part's own component values the panel will list.
TOP_VALUES_PER_PART = 5

PROJECT_FOLDER = pathlib.Path(__file__).resolve().parent.parent
AIRCRAFT_PARTS_FILE = PROJECT_FOLDER / "reference" / "aircraft_parts.csv"
VALUES_FILE = PROJECT_FOLDER / "results" / "component_values_by_year.csv"


def fetch_fill_by_year(connection, column_name):
    """How often a column is filled in, and holds several values, in each year."""
    check_column_exists(connection, column_name)

    query = text(
        f"""
        SELECT
            incident_year,
            count(*) AS reports,
            count(*) FILTER (
                WHERE {column_name} IS NOT NULL AND btrim({column_name}) <> ''
            ) AS filled,
            count(*) FILTER (
                WHERE position(:separator IN {column_name}) > 0
            ) AS several_values
        FROM {REPORTS_TABLE_NAME}
        WHERE incident_year = ANY(:years)
        GROUP BY incident_year
        ORDER BY incident_year
        """
    )
    return pd.read_sql(
        query,
        connection,
        params={"separator": VALUE_SEPARATOR, "years": list(COMPARISON_YEARS)},
    )


def fetch_part_values_by_year(connection, top_value_count=TOP_VALUE_COUNT):
    """The most common single part values, counted separately for each year.

    Each cell is split on the separator, so a report naming "Landing Gear;
    Brake System" counts towards both. count(DISTINCT acn) keeps a report from
    being counted twice for the same part.
    """
    check_column_exists(connection, PART_COLUMN)

    query = text(
        f"""
        WITH split AS (
            SELECT
                acn,
                incident_year,
                btrim(split_value) AS value
            FROM {REPORTS_TABLE_NAME},
                 unnest(string_to_array({PART_COLUMN}, :separator)) AS split_value
            WHERE incident_year = ANY(:years)
              AND {PART_COLUMN} IS NOT NULL
              AND btrim(split_value) <> ''
        )
        SELECT
            value,
            count(DISTINCT acn) FILTER (WHERE incident_year = :first_year)
                AS reports_first,
            count(DISTINCT acn) FILTER (WHERE incident_year = :last_year)
                AS reports_last,
            count(DISTINCT acn) AS reports_both
        FROM split
        GROUP BY value
        ORDER BY reports_both DESC, value
        """
    )
    first_year, last_year = COMPARISON_YEARS
    table = pd.read_sql(
        query,
        connection,
        params={
            "separator": VALUE_SEPARATOR,
            "years": list(COMPARISON_YEARS),
            "first_year": int(first_year),
            "last_year": int(last_year),
        },
    )
    return table, table.head(top_value_count)


def print_fill_rates(connection):
    """Print how completely each component column is filled in, year by year."""
    first_year, last_year = COMPARISON_YEARS
    print("=== 1. how often the component columns are filled in ===")
    print()
    print(f"   {'column':<32}{'year':>6}{'filled':>12}{'of':>9}{'share':>9}{'multi':>9}")
    for column_name in COMPONENT_COLUMNS:
        table = fetch_fill_by_year(connection, column_name)
        for row in table.itertuples(index=False):
            share = row.filled / row.reports * 100 if row.reports else 0.0
            multi = row.several_values / row.filled * 100 if row.filled else 0.0
            print(
                f"   {column_name:<32}{row.incident_year:>6}{row.filled:>12,}"
                f"{row.reports:>9,}{share:>8.1f}%{multi:>8.1f}%"
            )
        print()
    print("   'multi' is the share of filled cells naming more than one value.")
    print(f"   Years compared: {first_year} and {last_year}.")


def print_part_values(connection):
    """Print the most common part values with both years' counts."""
    first_year, last_year = COMPARISON_YEARS
    everything, top = fetch_part_values_by_year(connection)

    print()
    print(f"=== 2. the {len(top)} most common {PART_COLUMN} values ===")
    print()
    print(f"   distinct values once split: {len(everything):,}")
    print()
    print(f"   {'rank':>4}  {first_year:>7}  {last_year:>7}  value")
    for rank, row in enumerate(top.itertuples(index=False), start=1):
        print(
            f"   {rank:>4}  {row.reports_first:>7,}  {row.reports_last:>7,}  {row.value}"
        )

    covered = top["reports_both"].sum()
    total = everything["reports_both"].sum()
    print()
    print(
        f"   these {len(top)} values cover {covered:,} of {total:,} "
        f"value mentions ({covered / total * 100:.1f}%)"
    )
    return everything


# ---------------------------------------------------------------------------
# Mapping the 358 component values onto parts someone can point at.
# ---------------------------------------------------------------------------

# Each part's vocabulary, as whole words.
#
# These were regular expressions until "servo" matched inside "reservoir" and
# filed a hydraulic reservoir tank under wings. Every term is now matched on
# word boundaries, so a term can only match a word, never a fragment of one.
#
# A trailing * means the term is a stem and any ending is allowed:
# "indicat*" matches indicating, indicator and indication, while "oil" on its
# own matches only the word oil.
#
# Order matters. The first part whose vocabulary matches wins, so the
# specific comes before the general: "nose gear" is read by landing gear
# before "nose" is read by airframe.
PART_TERMS = [
    ("Landing gear, wheels and brakes", [
        "landing gear", "gear door*", "nose gear", "main gear", "gear extend*",
        "gear retract*", "gear down", "gear up", "emergency extension",
        "wheel*", "tire*", "brake*", "strut*", "nosewheel*", "gear indicat*",
        "gear position", "gear handle", "gear warning", "shock*", "axle*",
        "antiskid*", "anti-skid*", "skid control",
    ]),
    ("Doors and escape slides", [
        "door*", "escape slide*", "slide*", "emergency exit*", "exit*",
        "evacuat*", "hatch*", "latch*",
    ]),
    ("Engines and thrust", [
        "engine*", "turbine*", "propeller*", "prop", "apu", "thrust*",
        "nacelle*", "cowl*", "pylon*", "reverser*", "reverser lockout",
        "throttle*", "power lever*", "fadec", "ignition*", "starter*",
        "magneto*", "distributor*", "oil", "exhaust*", "compressor*",
        "fan blade*", "powerplant*", "turbocharger*", "carburet*",
        "governor*", "gearbox*", "pmc", "cylinder*", "coalescer*",
    ]),
    ("Wings and flight controls", [
        "flight control*", "flap*", "slat*", "aileron*", "rudder*",
        "elevator*", "stabilizer*", "spoiler*", "speedbrake*", "speed brake*",
        "trim*", "yoke*", "control column*", "control surface*", "wing*",
        "aerodynamic*", "stall*", "control cable*", "servo*",
        "angle of attack", "autobrake*",
    ]),
    ("Cockpit instruments and avionics", [
        "gps", "satellite nav*", "navigation*", "nav", "fms", "fmc",
        "autopilot*", "autoflight*", "autothrottle*", "flight director*",
        "airspeed*", "altimeter*", "altitude*", "attitude*", "air data",
        "pitot*", "static", "indicat*", "display*", "instrument*", "pfd",
        "nd", "ahrs", "ins", "irs", "iru", "gpws", "egpws", "tcas", "ads-b",
        "adsb", "warning*", "caution*", "annunciat*", "radar*",
        "transponder*", "communicat*", "radio*", "acars", "ils", "vor",
        "adf", "dme", "compass*", "gyro*", "flight manage*", "avionic*",
        "computer*", "efis", "ecam", "eicas", "recorder*", "clock*", "cdu",
        "mcp", "datalink*", "antenna*", "weather*", "audio*", "intercom*",
        "microphone*", "headset*", "speaker*", "flt bag", "efb",
    ]),
    ("Electrical system", [
        "electric*", "generator*", "generation", "alternator*", "batter*",
        "wiring", "wire*", "circuit*", "bus*", "inverter*", "ac power",
        "dc power", "lighting", "light*", "lamp*", "power supply",
        "transformer*", "rectifier*", "relay*", "switch*", "contactor*",
        "connector*",
    ]),
    ("Fuel and hydraulic systems", [
        "fuel*", "hydraulic*", "pump*", "reservoir*", "valve*",
        "accumulator*", "actuator*", "fitting*", "line", "lines", "hose*",
        "plumbing", "filter*",
    ]),
    ("Cabin, cargo and pressurization", [
        "pressuriz*", "air condition*", "conditioning", "pack*", "cabin*",
        "cargo*", "galley*", "lavator*", "seat*", "oxygen*", "passenger*",
        "overhead bin*", "interior*", "water system*", "waste*", "smoke*",
        "fire*", "overheat*", "extinguish*", "ventilat*", "environmental",
        "air cycle", "heater*", "humidif*", "pneumatic*", "bleed*", "duct*",
        "cooling fan*", "fan*",
    ]),
    ("Airframe and structure", [
        "window*", "windshield*", "windscreen*", "fuselage*", "airframe*",
        "structur*", "skin*", "frame*", "panel*", "floor*", "bulkhead*",
        "radome*", "drain*", "fairing*", "empennage*", "tail*", "nose*",
        "anti-ice*", "antiice*", "de-ice*", "deice*", "ice protect*",
        "ice/rain*", "rain removal", "wiper*", "mount*", "bracket*",
        "hinge*", "seal*", "placard*", "paint*", "corrosion*",
    ]),
    ("Other or unknown", []),
]

PART_ORDER = [name for name, _terms in PART_TERMS]


def build_term_pattern(terms):
    """Turn a part's vocabulary into one whole-word regular expression.

    A term ending in * becomes a stem that may run on into the rest of its
    word; every other term has to be the whole word. Both are anchored on
    word boundaries, which is what stops "servo" matching "reservoir".
    """
    pieces = []
    for term in terms:
        if term.endswith("*"):
            pieces.append(re.escape(term[:-1]) + r"\w*")
        else:
            pieces.append(re.escape(term))
    return re.compile(r"\b(?:" + "|".join(pieces) + r")\b")


PART_PATTERNS = [
    (name, build_term_pattern(terms)) for name, terms in PART_TERMS if terms
]

# Words that appear in more than one part's vocabulary. Every value carrying
# one of these was read by hand, because a keyword alone cannot tell a
# speedbrake from a wheel brake.
AMBIGUOUS_WORDS = [
    "brake", "door", "window", "control", "light", "panel", "valve", "lock",
]

# Where a keyword put a value in the wrong place, with the reason. These win
# over the vocabularies above.
PART_OVERRIDES = {
    # "brake", but a wing surface rather than a wheel brake.
    "Speedbrake/Spoiler": "Wings and flight controls",
    # "brake", but a helicopter part, and the drawing is an airliner.
    "Main Rotor Brake": "Other or unknown",
    # Every window is a structural transparency, wherever it is fitted. Two
    # of them were landing elsewhere only because of the word beside them.
    "Cabin Window": "Airframe and structure",
    "Door Window": "Airframe and structure",
    # Autothrottle sits with autopilot and the autoflight system, not with
    # the engines it commands.
    "Autothrottle/Speed Control": "Cockpit instruments and avionics",
    # A computer or control unit is avionics; the surface it drives is the
    # flight control. Keeping these apart stops "Fuel Control Computer" and
    # "Flight Control Computer" from landing in different places.
    "FCC (Flight Control Computer)": "Cockpit instruments and avionics",
    "FCU (Flight Control Unit)": "Cockpit instruments and avionics",
    # A drone's flight controller, like the other UAS values.
    "Flight Control System (UAS)": "Other or unknown",
    # Pneumatic and bleed air are air, not fluid, so they belong with
    # pressurization rather than with fuel and hydraulics.
    "Pneumatic Valve/Bleed Valve": "Cabin, cargo and pressurization",
    "Pneumatic Control Valves": "Cabin, cargo and pressurization",
    "Pressurization Outflow Valve": "Cabin, cargo and pressurization",
    # Yaw is the rudder's job.
    "Yaw Control": "Wings and flight controls",
}


def part_for(value):
    """Which part a single component value belongs to."""
    if value in PART_OVERRIDES:
        return PART_OVERRIDES[value]
    lowered = value.lower()
    for name, pattern in PART_PATTERNS:
        if pattern.search(lowered):
            return name
    return "Other or unknown"


def write_part_mapping(values):
    """Write reference/aircraft_parts.csv, and refuse to write a broken one."""
    table = values.assign(part_group=values["value"].map(part_for))
    table = table.assign(sort_order=table["part_group"].map(
        {name: position + 1 for position, name in enumerate(PART_ORDER)}
    ))

    if table["part_group"].isna().any() or table["sort_order"].isna().any():
        raise ValueError("some component value was left without a part")
    if table["value"].duplicated().any():
        raise ValueError("the same component value was mapped twice")
    missing = set(table["part_group"]) - set(PART_ORDER)
    if missing:
        raise ValueError(f"these parts are not in PART_ORDER: {sorted(missing)}")

    out = (
        table.rename(columns={"value": "component_value", "reports_both": "report_count"})
        [["component_value", "part_group", "sort_order", "report_count"]]
        .sort_values(
            ["sort_order", "report_count", "component_value"],
            ascending=[True, False, True],
        )
    )
    AIRCRAFT_PARTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(AIRCRAFT_PARTS_FILE, index=False, encoding="utf-8", lineterminator="\n")
    return table


def print_part_summary(table):
    """Print how many values and mentions each part ended up with."""
    print()
    print("=== 3b. the mapping ===")
    print()
    print(f"   {'part':<34}{'values':>8}{'mentions':>10}")
    for part in PART_ORDER:
        in_part = table[table["part_group"] == part]
        print(
            f"   {part:<34}{len(in_part):>8}{int(in_part['reports_both'].sum()):>10,}"
        )


def print_ambiguous_review(table):
    """Print every value an ambiguous word placed, and every one moved by hand."""
    pattern = "|".join(AMBIGUOUS_WORDS)
    carrying = table[table["value"].str.contains(pattern, case=False, na=False)]

    print()
    print("=== 3a. values placed by an ambiguous word ===")
    print()
    print(
        f"   {len(carrying)} of {len(table)} values carry one of: "
        f"{', '.join(AMBIGUOUS_WORDS)}"
    )
    print(f"   {len(PART_OVERRIDES)} of them were moved by hand:")
    print()
    for value, part in PART_OVERRIDES.items():
        was = next(
            (name for name, p in PART_PATTERNS if p.search(value.lower())),
            "Other or unknown",
        )
        print(f"   {value:<34} {was}")
        print(f"   {'':<34}   -> {part}")


# ---------------------------------------------------------------------------
# Does a part's share really differ between the two years?
# ---------------------------------------------------------------------------


def fetch_component_rows(connection):
    """Every (report, year, component value) pair in the two compared years.

    One row per value a report names, so a report naming "Engine" and
    "Turbine Engine" arrives as two rows and is counted once for Engines
    after both are mapped to the same part.
    """
    check_column_exists(connection, PART_COLUMN)

    query = text(
        f"""
        SELECT
            acn,
            incident_year,
            btrim(split_value) AS value
        FROM {REPORTS_TABLE_NAME},
             unnest(string_to_array({PART_COLUMN}, :separator)) AS split_value
        WHERE incident_year = ANY(:years)
          AND {PART_COLUMN} IS NOT NULL
          AND btrim(split_value) <> ''
        """
    )
    return pd.read_sql(
        query,
        connection,
        params={"separator": VALUE_SEPARATOR, "years": list(COMPARISON_YEARS)},
    )


def fetch_reports_per_year(connection):
    """All reports in each compared year, whatever they recorded."""
    query = text(
        f"""
        SELECT incident_year, count(*) AS reports
        FROM {REPORTS_TABLE_NAME}
        WHERE incident_year = ANY(:years)
        GROUP BY incident_year
        """
    )
    table = pd.read_sql(query, connection, params={"years": list(COMPARISON_YEARS)})
    return dict(zip(table["incident_year"], table["reports"]))


def build_part_table(rows, reports_per_year):
    """One row per part: both years' counts, shares, the change and a test.

    The denominator is reports that named at least one component, not all
    reports. The columns are filled in on 42.3% of 2024 reports and 45.4% of
    2025 reports, so dividing by all reports would hand every part a share of
    that 3.1-point rise in paperwork and call it a change in aircraft.

    Both denominators are kept, so the site can say how many reports named a
    component and out of how many.
    """
    first_year, last_year = COMPARISON_YEARS
    rows = rows.assign(part=rows["value"].map(part_for))

    # Reports that named any component at all, per year: the denominator.
    named = {
        int(year): int(rows.loc[rows["incident_year"] == year, "acn"].nunique())
        for year in COMPARISON_YEARS
    }

    table_rows = []
    for part in PART_ORDER:
        in_part = rows[rows["part"] == part]
        row = {"part": part}
        counts = {}

        for year in COMPARISON_YEARS:
            year = int(year)
            reports = int(
                in_part.loc[in_part["incident_year"] == year, "acn"].nunique()
            )
            counts[year] = reports
            low, high = proportion_confint(
                reports, named[year], alpha=1 - CONFIDENCE_LEVEL, method="wilson"
            )
            row[f"reports_{year}"] = reports
            row[f"named_{year}"] = named[year]
            row[f"all_reports_{year}"] = int(reports_per_year[year])
            row[f"share_{year}"] = reports / named[year] * 100
            row[f"ci_low_{year}"] = low * 100
            row[f"ci_high_{year}"] = high * 100

        # The same two-proportion z-test analyze_anomaly_trends.py runs on
        # the 14 families, so these figures are tested the same way.
        _z, p_value = proportions_ztest(
            count=[counts[first_year], counts[last_year]],
            nobs=[named[first_year], named[last_year]],
        )
        row["change_points"] = row[f"share_{last_year}"] - row[f"share_{first_year}"]
        row["p_value"] = p_value
        table_rows.append(row)

    table = pd.DataFrame(table_rows)

    # Bonferroni: ten parts tested at 5% each would throw up a false positive
    # about four times in ten, so each test has to clear 0.05 / 10.
    corrected = SIGNIFICANCE_LEVEL / len(table)
    table["significance_threshold"] = corrected
    table["significant"] = table["p_value"] < corrected
    return table


def print_part_table(table):
    """Print the test, one line per part."""
    first_year, last_year = COMPARISON_YEARS
    print()
    print("=== 4. each part tested, two-proportion z-test ===")
    print()
    print(
        f"   share of reports that named a component: "
        f"{table[f'named_{first_year}'][0]:,} of "
        f"{table[f'all_reports_{first_year}'][0]:,} in {first_year}, "
        f"{table[f'named_{last_year}'][0]:,} of "
        f"{table[f'all_reports_{last_year}'][0]:,} in {last_year}"
    )
    print(f"   Bonferroni threshold: {table['significance_threshold'][0]:.5f}")
    print()
    print(
        f"   {'part':<34}{first_year:>13}{last_year:>13}"
        f"{'change':>9}{'p':>11}  changed?"
    )
    for row in table.itertuples(index=False):
        first = f"{getattr(row, f'reports_{first_year}'):>4} {getattr(row, f'share_{first_year}'):>5.1f}%"
        last = f"{getattr(row, f'reports_{last_year}'):>4} {getattr(row, f'share_{last_year}'):>5.1f}%"
        mark = "yes" if row.significant else ""
        print(
            f"   {row.part:<34}{first:>13}{last:>13}"
            f"{row.change_points:>+8.1f}p{row.p_value:>11.2e}  {mark}"
        )
    print()
    print("   A report can name more than one part, so the shares add up to")
    print("   more than 100%.")


def print_top_values_per_part(rows):
    """List each part's most common component values, year by year."""
    first_year, last_year = COMPARISON_YEARS
    rows = rows.assign(part=rows["value"].map(part_for))

    print()
    print(f"=== 5. each part's {TOP_VALUES_PER_PART} most common values ===")
    for part in PART_ORDER:
        in_part = rows[rows["part"] == part]
        print()
        print(f"   {part}")
        for year in COMPARISON_YEARS:
            year = int(year)
            counted = (
                in_part[in_part["incident_year"] == year]
                .groupby("value")["acn"]
                .nunique()
                .sort_values(ascending=False)
                .head(TOP_VALUES_PER_PART)
            )
            listed = ", ".join(
                f"{value} ({count})" for value, count in counted.items()
            )
            print(f"      {year}  {listed if listed else '(none)'}")


if __name__ == "__main__":
    engine = make_database_engine()

    # SET TRANSACTION READ ONLY makes PostgreSQL itself refuse any write for
    # the rest of this transaction, so this script cannot change the data
    # even by mistake.
    with engine.connect() as connection:
        connection.execute(text("SET TRANSACTION READ ONLY"))
        check_table_exists(connection)

        print_fill_rates(connection)
        all_values = print_part_values(connection)

        VALUES_FILE.parent.mkdir(parents=True, exist_ok=True)
        all_values.to_csv(VALUES_FILE, index=False, encoding="utf-8")

        mapped = write_part_mapping(all_values)
        print_ambiguous_review(mapped)
        print_part_summary(mapped)

        rows = fetch_component_rows(connection)
        table = build_part_table(rows, fetch_reports_per_year(connection))
        print_part_table(table)
        print_top_values_per_part(rows)

        print()
        print(f"   every value written to {VALUES_FILE}")
        print(f"   the mapping written to {AIRCRAFT_PARTS_FILE}")
