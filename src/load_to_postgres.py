"""Load the clean ASRS study reports into PostgreSQL."""

import os
import re
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import URL, create_engine, text

from clean_asrs import build_clean_reports

# The .env file sits next to src/, so anchor to this file's own location
# instead of the working directory.
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"

# Name of the table this script writes.
REPORTS_TABLE_NAME = "reports"

# PostgreSQL refuses to work with names longer than this and silently cuts
# them short, which would leave our Python names and the database's out of step.
MAX_COLUMN_NAME_LENGTH = 63

# Two ASRS columns are one character too long once converted, so they get a
# shorter name chosen by hand. Everything else is converted automatically.
SHORT_COLUMN_NAMES = {
    "Aircraft 1 | Operating Under Waivers / Exemptions / Authorizations (UAS)":
        "aircraft_1_uas_waivers_exemptions_authorizations",
    "Aircraft 2 | Operating Under Waivers / Exemptions / Authorizations (UAS)":
        "aircraft_2_uas_waivers_exemptions_authorizations",
}

# PostgreSQL accepts at most 65535 values in one INSERT statement, so the
# number of rows per batch times the number of columns has to stay below it.
ROWS_PER_INSERT = 500


def to_sql_column_name(name):
    """Turn one ASRS column name into a database column name.

    "Time | Date" becomes "time_date": lower case, with every run of
    characters that are not letters or digits replaced by a single underscore.

    Raises ValueError if the result is too long for PostgreSQL and no shorter
    name has been chosen for it in SHORT_COLUMN_NAMES.
    """
    if name in SHORT_COLUMN_NAMES:
        return SHORT_COLUMN_NAMES[name]

    sql_name = re.sub(r"[^a-z0-9]+", "_", str(name).lower()).strip("_")

    if len(sql_name) > MAX_COLUMN_NAME_LENGTH:
        raise ValueError(
            f"Column name {sql_name!r} is {len(sql_name)} characters, "
            f"more than the {MAX_COLUMN_NAME_LENGTH} PostgreSQL allows. "
            f"Add a shorter name for {name!r} to SHORT_COLUMN_NAMES."
        )
    return sql_name


def to_sql_column_names(names):
    """Convert every column name, and refuse to continue if two of them match.

    Two different ASRS fields becoming one database column would quietly merge
    unrelated data, so this is an error rather than a warning.
    """
    sql_names = [to_sql_column_name(name) for name in names]

    seen_names = {}
    for original_name, sql_name in zip(names, sql_names):
        if sql_name in seen_names:
            raise ValueError(
                f"Two columns both become {sql_name!r}: "
                f"{seen_names[sql_name]!r} and {original_name!r}. "
                "Add a different name for one of them to SHORT_COLUMN_NAMES."
            )
        seen_names[sql_name] = original_name

    return sql_names


def make_database_engine():
    """Build a SQLAlchemy engine from the settings in .env.

    The host and port are optional and default to the ones in
    docker-compose.yml. The password is never printed.
    """
    load_dotenv(ENV_FILE)

    missing_settings = [
        setting
        for setting in ["POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD"]
        if not os.getenv(setting)
    ]
    if missing_settings:
        raise ValueError(
            f"These settings are missing from {ENV_FILE}: {', '.join(missing_settings)}. "
            "Copy .env.example to .env and fill it in."
        )

    # URL.create escapes the password for us. Pasting it into a string by hand
    # would break on characters like @ or / and give a puzzling login error.
    database_url = URL.create(
        drivername="postgresql+psycopg",
        username=os.getenv("POSTGRES_USER"),
        password=os.getenv("POSTGRES_PASSWORD"),
        # 127.0.0.1, not "localhost": see the note in .env.example. On
        # Windows "localhost" resolves to IPv6 first and every connection
        # waits about 130 seconds before falling back to IPv4.
        host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        database=os.getenv("POSTGRES_DB"),
    )
    return create_engine(database_url)


def load_reports_to_postgres(reports):
    """Write reports to the database table, replacing any earlier version.

    Returns the number of rows written. ACN becomes the primary key, so the
    database itself now refuses duplicate or missing report IDs.
    """
    reports_for_sql = reports.copy()
    reports_for_sql.columns = to_sql_column_names(reports.columns)

    engine = make_database_engine()

    reports_for_sql.to_sql(
        REPORTS_TABLE_NAME,
        engine,
        if_exists="replace",
        index=False,
        chunksize=ROWS_PER_INSERT,
        method="multi",
    )

    # to_sql only creates plain columns, so the key is added afterwards.
    # engine.begin() opens a transaction and commits it on the way out.
    with engine.begin() as connection:
        connection.execute(
            text(f"ALTER TABLE {REPORTS_TABLE_NAME} ADD PRIMARY KEY (acn)")
        )

    return len(reports_for_sql)


if __name__ == "__main__":
    print("Building the clean table from the CSV exports...")
    clean_reports = build_clean_reports()
    print(f"  {len(clean_reports)} reports, {len(clean_reports.columns)} columns")

    print(f"\nWriting them to the {REPORTS_TABLE_NAME!r} table...")
    rows_written = load_reports_to_postgres(clean_reports)
    print(f"  {rows_written} rows written, acn is the primary key")

    engine = make_database_engine()

    print("\n=== Total rows ===")
    database_total = pd.read_sql(
        text(f"SELECT count(*) AS row_count FROM {REPORTS_TABLE_NAME}"), engine
    ).loc[0, "row_count"]
    pandas_total = len(clean_reports)
    print(f"  pandas   : {pandas_total}")
    print(f"  postgres : {database_total}")

    print("\n=== Rows per incident_year ===")
    database_per_year = pd.read_sql(
        text(
            f"SELECT incident_year, count(*) AS row_count FROM {REPORTS_TABLE_NAME} "
            "GROUP BY incident_year ORDER BY incident_year"
        ),
        engine,
    ).set_index("incident_year")["row_count"]
    pandas_per_year = clean_reports["incident_year"].value_counts().sort_index()

    print("  incident_year   pandas   postgres")
    for year in sorted(set(pandas_per_year.index) | set(database_per_year.index)):
        print(
            f"  {year:<15} {pandas_per_year.get(year, 0):>6}   "
            f"{database_per_year.get(year, 0):>8}"
        )

    # Printing comes first so the numbers are visible even when they disagree.
    if int(database_total) != int(pandas_total):
        raise ValueError(
            f"Row counts disagree: pandas has {pandas_total}, "
            f"postgres has {database_total}"
        )
    # Compared as plain dictionaries of year -> count. Series.equals() also
    # compares dtypes, and the years are pandas' nullable Int64 here but
    # plain int64 coming back from PostgreSQL, so equal counts would still
    # look unequal.
    pandas_counts = {int(year): int(count) for year, count in pandas_per_year.items()}
    database_counts = {
        int(year): int(count) for year, count in database_per_year.items()
    }
    if pandas_counts != database_counts:
        raise ValueError(
            "Rows per incident_year disagree between pandas and postgres. "
            f"pandas: {pandas_counts}, postgres: {database_counts}"
        )
    print("\nEvery count matches.")
