"""Profile the ASRS columns this project analyses, reading only from PostgreSQL."""

import pandas as pd
from sqlalchemy import text

from load_to_postgres import REPORTS_TABLE_NAME, make_database_engine

# The columns the project's question depends on.
PROFILE_COLUMNS = [
    "aircraft_1_flight_phase",
    "events_anomaly",
    "assessments_primary_problem",
]

# ASRS puts several values in one cell, separated by a semicolon and a space.
VALUE_SEPARATOR = ";"

TOP_VALUE_COUNT = 15


def check_table_exists(connection):
    """Stop with a clear message if the reports table has not been loaded yet."""
    table_exists = connection.execute(
        text("SELECT to_regclass(:table_name) IS NOT NULL"),
        {"table_name": REPORTS_TABLE_NAME},
    ).scalar()

    if not table_exists:
        raise ValueError(
            f"There is no {REPORTS_TABLE_NAME!r} table in the database. "
            "Run load_to_postgres.py first."
        )


def check_column_exists(connection, column_name):
    """Confirm the column really exists before its name goes into a query.

    A column name cannot be sent as a query parameter the way a value can, so
    it has to be written into the SQL text. Checking it against the database's
    own list of columns first means nothing unexpected can get in that way.
    """
    column_exists = connection.execute(
        text(
            "SELECT count(*) FROM information_schema.columns "
            "WHERE table_name = :table_name AND column_name = :column_name"
        ),
        {"table_name": REPORTS_TABLE_NAME, "column_name": column_name},
    ).scalar()

    if not column_exists:
        raise ValueError(
            f"Table {REPORTS_TABLE_NAME!r} has no column named {column_name!r}."
        )


def fetch_column_profile(connection, column_name):
    """Count how often a column is filled in and how often it holds several values."""
    check_column_exists(connection, column_name)

    profile_query = text(
        f"""
        SELECT
            count(*) AS total_reports,
            count(*) FILTER (
                WHERE {column_name} IS NOT NULL AND btrim({column_name}) <> ''
            ) AS reports_with_value,
            count(*) FILTER (
                WHERE position(:separator IN {column_name}) > 0
            ) AS reports_with_several_values,
            count(DISTINCT btrim({column_name})) AS distinct_whole_values
        FROM {REPORTS_TABLE_NAME}
        """
    )
    row = connection.execute(profile_query, {"separator": VALUE_SEPARATOR}).mappings().one()
    return dict(row)


def fetch_top_values(connection, column_name, top_value_count=TOP_VALUE_COUNT):
    """Return the most common single values in a column, after splitting it.

    Each cell is split on the separator, so a report listing "Parked; Taxi"
    counts towards both Parked and Taxi. count(DISTINCT acn) makes sure a
    report is only counted once per value.
    """
    check_column_exists(connection, column_name)

    top_values_query = text(
        f"""
        SELECT
            btrim(split_value) AS value,
            count(DISTINCT acn) AS report_count
        FROM {REPORTS_TABLE_NAME},
             unnest(string_to_array({column_name}, :separator)) AS split_value
        WHERE {column_name} IS NOT NULL
          AND btrim(split_value) <> ''
        GROUP BY btrim(split_value)
        ORDER BY report_count DESC, value
        LIMIT :top_value_count
        """
    )
    return pd.read_sql(
        top_values_query,
        connection,
        params={"separator": VALUE_SEPARATOR, "top_value_count": top_value_count},
    )


def count_distinct_single_values(connection, column_name):
    """Count the distinct values a column holds once its cells are split."""
    check_column_exists(connection, column_name)

    distinct_query = text(
        f"""
        SELECT count(DISTINCT btrim(split_value)) AS distinct_single_values
        FROM {REPORTS_TABLE_NAME},
             unnest(string_to_array({column_name}, :separator)) AS split_value
        WHERE {column_name} IS NOT NULL
          AND btrim(split_value) <> ''
        """
    )
    return connection.execute(
        distinct_query, {"separator": VALUE_SEPARATOR}
    ).scalar()


def print_column_profile(connection, column_name):
    """Print one column's fill rate, multi-value rate and most common values."""
    profile = fetch_column_profile(connection, column_name)
    total_reports = profile["total_reports"]
    with_value = profile["reports_with_value"]
    several_values = profile["reports_with_several_values"]

    percent_with_value = with_value / total_reports * 100
    percent_several_of_all = several_values / total_reports * 100
    percent_several_of_filled = (
        several_values / with_value * 100 if with_value else 0.0
    )

    print(f"=== {column_name} ===")
    print(
        f"  has a value          : {with_value:,} of {total_reports:,} reports "
        f"({percent_with_value:.1f}%)"
    )
    print(
        f"  more than one value  : {several_values:,} reports "
        f"({percent_several_of_all:.1f}% of all reports, "
        f"{percent_several_of_filled:.1f}% of those with a value)"
    )
    print(f"  distinct whole cells : {profile['distinct_whole_values']:,}")
    print(
        "  distinct values once split : "
        f"{count_distinct_single_values(connection, column_name):,}"
    )

    top_values = fetch_top_values(connection, column_name)
    print()
    print(f"  top {len(top_values)} values, splitting each cell on '{VALUE_SEPARATOR}'")
    print("  (a report can hold several values, so these percentages add up")
    print("   to more than 100%)")
    print()
    print("   rank   reports   % of all   value")
    for rank, row in enumerate(top_values.itertuples(index=False), start=1):
        percent_of_all = row.report_count / total_reports * 100
        print(
            f"   {rank:>4}   {row.report_count:>7,}   {percent_of_all:>7.1f}%   {row.value}"
        )


if __name__ == "__main__":
    engine = make_database_engine()

    # SET TRANSACTION READ ONLY makes PostgreSQL itself refuse any write for
    # the rest of this transaction, so this script cannot change the data
    # even by mistake.
    with engine.connect() as connection:
        connection.execute(text("SET TRANSACTION READ ONLY"))
        check_table_exists(connection)

        for position, column_name in enumerate(PROFILE_COLUMNS):
            if position > 0:
                print()
            print_column_profile(connection, column_name)
