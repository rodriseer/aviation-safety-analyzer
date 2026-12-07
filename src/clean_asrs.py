"""Clean NASA ASRS reports: derive the incident date and split out the study window."""

import pandas as pd

from load_asrs import SOURCE_FILE_COLUMN, load_all_years

# The window this project studies: January to September of each year.
STUDY_YEARS = [2023, 2024, 2025]
STUDY_MONTHS = list(range(1, 10))

# ASRS stores the incident date as a single number shaped YYYYMM, e.g. 202302.
DATE_COLUMN = "Time | Date"

# Several anomalies are listed in one cell, separated by a semicolon.
ANOMALY_COLUMN = "Events | Anomaly"
VALUE_SEPARATOR = ";"

# The export separates the severity of a ground conflict from the anomaly it
# belongs to with a semicolon, so "Conflict Ground Conflict; Critical" looks
# like two anomalies when it is really one. Rejoining them with a comma keeps
# the severity attached while leaving the semicolon free to mean "next
# anomaly". Checked against the data: Critical and Less Severe never appear
# after any other anomaly.
SEVERITY_LABELS = ["Critical", "Less Severe"]
SPLIT_SEVERITY_REPAIRS = {
    "Conflict Ground Conflict; Critical": "Conflict Ground Conflict, Critical",
    "Conflict Ground Conflict;Critical": "Conflict Ground Conflict, Critical",
    "Conflict Ground Conflict; Less Severe": "Conflict Ground Conflict, Less Severe",
    "Conflict Ground Conflict;Less Severe": "Conflict Ground Conflict, Less Severe",
}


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


def drop_empty_columns(reports):
    """Remove columns that hold no value in any row.

    Returns (cleaned_reports, dropped_column_names). A column is dropped only
    when every single row is missing a value for it; a column with even one
    value is kept, however sparse it is.

    The names come back in the file's own column order, so related fields stay
    together, and they are worked out from the data every time rather than
    written into the code: adding another year of reports can change the answer.
    """
    if len(reports) == 0:
        raise ValueError(
            "Cannot drop empty columns from a table with no rows: "
            "every column would look empty and all of them would be dropped."
        )

    # notna() is a True/False table of the same shape; .any() collapses each
    # column to "does at least one row have a value here".
    column_has_any_value = reports.notna().any()
    dropped_column_names = [
        column_name
        for column_name in reports.columns
        if not column_has_any_value[column_name]
    ]

    cleaned_reports = reports.drop(columns=dropped_column_names)
    return cleaned_reports, dropped_column_names


def repair_split_severity_labels(reports):
    """Rejoin ground conflict severities that the export split off.

    The export writes one anomaly as "Conflict Ground Conflict; Critical",
    which looks like two anomalies because the semicolon otherwise separates
    them. Rejoining with a comma keeps the pair together.

    Raises ValueError if a bare "Critical" or "Less Severe" is still listed as
    an anomaly of its own afterwards, since that would mean the export has
    split a severity off some other anomaly too and this repair is no longer
    enough.
    """
    reports = reports.copy()
    anomalies = reports[ANOMALY_COLUMN]

    was_repaired = anomalies.str.contains(
        "Conflict Ground Conflict;", na=False, regex=False
    )
    print(f"{int(was_repaired.sum())} anomaly cells had a split severity label, repaired")

    for split_label, joined_label in SPLIT_SEVERITY_REPAIRS.items():
        anomalies = anomalies.str.replace(split_label, joined_label, regex=False)
    reports[ANOMALY_COLUMN] = anomalies

    def has_bare_severity(cell):
        return any(
            part.strip() in SEVERITY_LABELS for part in str(cell).split(VALUE_SEPARATOR)
        )

    still_split = anomalies.dropna().map(has_bare_severity)
    if still_split.any():
        examples = anomalies.dropna()[still_split].head(3).tolist()
        raise ValueError(
            f"{int(still_split.sum())} anomaly cells still list a severity on its own. "
            f"Examples: {examples}"
        )

    return reports


def build_clean_reports():
    """Run the whole cleaning chain and return the final table of study reports.

    The steps have to happen in this order: load every export, repair the
    anomaly labels the export split, work out each incident's year and month,
    keep only the study window, then drop the columns that are empty for every
    remaining report.

    The set-aside reports and the dropped column names are reported by the
    test block below, so they are not returned here.
    """
    all_reports = load_all_years()
    all_reports = repair_split_severity_labels(all_reports)
    all_reports = add_incident_year_and_month(all_reports)
    study_reports, _set_aside_reports = split_by_study_window(all_reports)
    clean_reports, _dropped_column_names = drop_empty_columns(study_reports)
    return clean_reports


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

    print("\n=== Empty columns in the study reports ===")
    study_reports_with_data, dropped_column_names = drop_empty_columns(study_reports)
    print(f"  columns before : {len(study_reports.columns)}")
    print(f"  columns after  : {len(study_reports_with_data.columns)}")
    print(f"  dropped        : {len(dropped_column_names)}")
    if dropped_column_names:
        for column_name in dropped_column_names:
            print(f"    {column_name}")
