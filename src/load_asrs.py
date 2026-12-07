"""Load NASA ASRS CSV exports into pandas DataFrames."""

import pandas as pd


def read_asrs_file(path):
    """Read an ASRS CSV export and return a DataFrame with one-line column names.

    ASRS exports have a two-row header:
      row 1 = group name (e.g. "Aircraft 1"), sometimes blank
      row 2 = column name (e.g. "Flight Phase")
    They are combined into names like "Aircraft 1 | Flight Phase".
    If the group is blank, only the column name is used (e.g. "ACN").
    """
    # Step 1: read just the two header rows as plain text.
    header_rows = pd.read_csv(path, header=None, nrows=2, encoding="latin-1")
    group_names = header_rows.iloc[0]
    column_names = header_rows.iloc[1]

    # Step 2: combine each group name with its column name.
    combined_names = []
    for group, name in zip(group_names, column_names):
        # Blank cells come in as NaN (missing); some contain only spaces.
        group_text = "" if pd.isna(group) else str(group).strip()
        if group_text == "":
            combined_names.append(name)
        else:
            combined_names.append(f"{group_text} | {name}")

    # Step 3: read the actual data, skipping the two header rows.
    reports = pd.read_csv(
        path,
        header=None,
        skiprows=2,
        names=combined_names,
        encoding="latin-1",
    )
    return reports


if __name__ == "__main__":
    reports = read_asrs_file("data/raw/asrs_2025.csv")
    print(f"Rows: {len(reports)}")
    print(f"Columns: {len(reports.columns)}")
    print("First 10 column names:")
    for column_name in reports.columns[:10]:
        print(f"  {column_name}")
