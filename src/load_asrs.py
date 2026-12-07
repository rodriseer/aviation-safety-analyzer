"""Load NASA ASRS CSV exports into pandas DataFrames."""

from pathlib import Path

import pandas as pd

# data/raw lives next to src/, so anchor the path to this file's own location
# rather than to the working directory. __file__ is this module's path;
# .resolve() makes it absolute; the first .parent is src/ and the second is
# the project root. This way the code runs from any folder.
RAW_DATA_FOLDER = Path(__file__).resolve().parent.parent / "data" / "raw"

# The ASRS exports we analyse, one file per year.
ASRS_FILE_NAMES = ["asrs_2023.csv", "asrs_2024.csv", "asrs_2025.csv"]

# Column that load_all_years() adds to record which export a row came from.
SOURCE_FILE_COLUMN = "source_file"


def read_asrs_column_names(path):
    """Return the one-line column names of an ASRS export.

    ASRS exports have a two-row header:
      row 1 = group name (e.g. "Aircraft 1"), sometimes blank
      row 2 = column name (e.g. "Flight Phase")
    They are combined into names like "Aircraft 1 | Flight Phase".
    If the group is blank, only the column name is used (e.g. "ACN").

    Reading only the header is cheap, so this can be called on its own to
    compare the columns of several files without loading their data.
    """
    # Read just the two header rows as plain text.
    header_rows = pd.read_csv(path, header=None, nrows=2, encoding="latin-1")
    group_names = header_rows.iloc[0]
    column_names = header_rows.iloc[1]

    # Combine each group name with its column name.
    combined_names = []
    for position, (group, name) in enumerate(zip(group_names, column_names)):
        # Blank cells come in as NaN (missing); some contain only spaces.
        group_text = "" if pd.isna(group) else str(group).strip()
        name_text = "" if pd.isna(name) else str(name).strip()

        # These files end with a trailing comma, which gives the last column
        # no group and no name. Without a real name it would be the float NaN,
        # which cannot be looked up and is never equal to itself, so give it a
        # name based on its position instead. The column itself is kept.
        if name_text == "":
            name_text = f"unnamed_{position}"

        if group_text == "":
            combined_names.append(name_text)
        else:
            combined_names.append(f"{group_text} | {name_text}")
    return combined_names


def read_asrs_file(path):
    """Read one ASRS CSV export and return a DataFrame with one-line column names."""
    combined_names = read_asrs_column_names(path)

    # Read the data itself, skipping the two header rows we just handled.
    reports = pd.read_csv(
        path,
        header=None,
        skiprows=2,
        names=combined_names,
        encoding="latin-1",
    )
    return reports


def load_all_years():
    """Read every export in ASRS_FILE_NAMES and stack them into one DataFrame.

    Each row keeps a source_file value naming the export it came from.
    No rows are removed, so the same report (same ACN) can appear more than
    once if it shows up in two exports.
    """
    reports_per_file = []
    for file_name in ASRS_FILE_NAMES:
        reports = read_asrs_file(RAW_DATA_FOLDER / file_name)
        reports[SOURCE_FILE_COLUMN] = file_name
        reports_per_file.append(reports)

    # concat defaults to an outer join, so a column missing from one file is
    # kept and filled with NaN for that file's rows instead of being dropped.
    # ignore_index=True renumbers the rows 0..n so the index has no repeats.
    return pd.concat(reports_per_file, ignore_index=True)


if __name__ == "__main__":
    all_reports = load_all_years()

    print("=== Rows per file ===")
    for file_name in ASRS_FILE_NAMES:
        row_count = (all_reports[SOURCE_FILE_COLUMN] == file_name).sum()
        print(f"  {file_name}: {row_count} rows")
    print(f"  combined: {len(all_reports)} rows, {len(all_reports.columns)} columns")

    print("\n=== Column names that are not in all three files ===")
    # Read only the headers, so this costs almost nothing.
    names_per_file = {}
    for file_name in ASRS_FILE_NAMES:
        names_per_file[file_name] = read_asrs_column_names(RAW_DATA_FOLDER / file_name)

    name_sets = [set(names_per_file[file_name]) for file_name in ASRS_FILE_NAMES]
    names_in_any_file = set.union(*name_sets)
    names_in_every_file = set.intersection(*name_sets)
    odd_column_names = sorted(names_in_any_file - names_in_every_file)

    if not odd_column_names:
        print("  none: all three files have identical column names")
    else:
        for column_name in odd_column_names:
            files_with_column = [
                file_name
                for file_name in ASRS_FILE_NAMES
                if column_name in names_per_file[file_name]
            ]
            print(f"  {column_name}  ->  only in {', '.join(files_with_column)}")

    print("\n=== ACNs that appear in more than one file ===")
    # For each ACN, the sorted set of files it was found in.
    files_per_acn = all_reports.groupby("ACN")[SOURCE_FILE_COLUMN].agg(
        lambda file_names: tuple(sorted(set(file_names)))
    )
    shared_acns = files_per_acn[files_per_acn.map(len) > 1]

    print(f"  {len(shared_acns)} ACNs appear in more than one file")
    if len(shared_acns) > 0:
        for file_combination, acn_count in shared_acns.value_counts().items():
            print(f"  {' + '.join(file_combination)}: {acn_count} ACNs")
        example_acns = list(shared_acns.index[:5])
        print(f"  examples: {example_acns}")

    print("\n=== Earliest and latest Date per file ===")
    date_ranges = all_reports.groupby(SOURCE_FILE_COLUMN)["Time | Date"].agg(["min", "max"])
    for file_name in ASRS_FILE_NAMES:
        earliest_date = date_ranges.loc[file_name, "min"]
        latest_date = date_ranges.loc[file_name, "max"]
        print(f"  {file_name}: {earliest_date} -> {latest_date}")
