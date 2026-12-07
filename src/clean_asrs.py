"""Clean NASA ASRS reports: derive the incident date and split out the study window."""

import pandas as pd

from load_asrs import SOURCE_FILE_COLUMN, load_all_years

# The window this project studies: January to September of each year.
STUDY_YEARS = [2023, 2024, 2025]
STUDY_MONTHS = list(range(1, 10))

# ASRS stores the incident date as a single number shaped YYYYMM, e.g. 202302.
DATE_COLUMN = "Time | Date"


def add_incident_year_and_month(reports):
    """Return a copy of reports with incident_year and incident_month added.

    The incident date arrives as one number shaped YYYYMM (202302), so the
    year and month are pulled out with arithmetic: 202302 // 100 is 2023 and
    202302 % 100 is 2.

    Reports whose date cannot be read keep a missing year and month, which
    means split_by_study_window() sets them aside instead of guessing.
    """
    reports = reports.copy()

    # errors="coerce" turns anything unreadable into NaN instead of raising,
    # so a single bad cell cannot stop the whole load.
    date_numbers = pd.to_numeric(reports[DATE_COLUMN], errors="coerce")

    unreadable_date = date_numbers.isna()
    if unreadable_date.any():
        print(f"{unreadable_date.sum()} reports have a missing or non-numeric {DATE_COLUMN}:")
        for acn in reports.loc[unreadable_date, "ACN"]:
            print(f"  ACN {acn}")

    # Int64 (capital I) is pandas' nullable integer type. It can hold missing
    # values, so the numbers stay integers instead of being widened to floats
    # and printed as 2023.0.
    reports["incident_year"] = (date_numbers // 100).astype("Int64")
    reports["incident_month"] = (date_numbers % 100).astype("Int64")

    # A date can be a number and still be wrong: a bare year like 2023 would
    # give month 23. Report those and carry on, since they fail the window
    # filter anyway.
    month = reports["incident_month"]
    impossible_month = month.notna() & ~month.between(1, 12)
    if impossible_month.any():
        print(f"{impossible_month.sum()} reports have a month outside 1 to 12:")
        for acn, bad_month in zip(
            reports.loc[impossible_month, "ACN"],
            reports.loc[impossible_month, "incident_month"],
        ):
            print(f"  ACN {acn}: month {bad_month}")

    return reports


def split_by_study_window(reports):
    """Split reports into those inside the study window and those outside it.

    Returns (study_reports, set_aside_reports). Nothing is thrown away: every
    row ends up in exactly one of the two DataFrames.
    """
    for required_column in ["incident_year", "incident_month"]:
        if required_column not in reports.columns:
            raise ValueError(
                f"Column {required_column} is missing. "
                "Call add_incident_year_and_month(reports) first."
            )

    # isin() gives False, never a missing value, for rows whose date could not
    # be read, so those rows are set aside rather than silently kept.
    in_study_window = reports["incident_year"].isin(STUDY_YEARS) & reports[
        "incident_month"
    ].isin(STUDY_MONTHS)

    study_reports = reports[in_study_window].copy()
    set_aside_reports = reports[~in_study_window].copy()
    return study_reports, set_aside_reports


if __name__ == "__main__":
    all_reports = load_all_years()
    all_reports = add_incident_year_and_month(all_reports)
    study_reports, set_aside_reports = split_by_study_window(all_reports)

    print("=== Study window ===")
    print(f"  years  : {STUDY_YEARS}")
    print(f"  months : {STUDY_MONTHS[0]} to {STUDY_MONTHS[-1]}")

    print("\n=== Rows ===")
    print(f"  kept (study) : {len(study_reports)}")
    print(f"  set aside    : {len(set_aside_reports)}")
    print(f"  total loaded : {len(all_reports)}")

    if len(study_reports) + len(set_aside_reports) != len(all_reports):
        raise ValueError(
            f"Row counts do not add up: {len(study_reports)} kept + "
            f"{len(set_aside_reports)} set aside is not {len(all_reports)} total"
        )
    print("  check        : kept + set aside = total, OK")

    print("\n=== Study reports per incident_year ===")
    reports_per_year = study_reports["incident_year"].value_counts().sort_index()
    for year, report_count in reports_per_year.items():
        print(f"  {year}: {report_count} reports")

    print("\n=== Set-aside reports ===")
    if set_aside_reports.empty:
        print("  none")
    else:
        set_aside_table = set_aside_reports[["ACN", DATE_COLUMN, SOURCE_FILE_COLUMN]]
        print(set_aside_table.to_string(index=False))
