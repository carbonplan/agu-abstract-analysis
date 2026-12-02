"""Manual flag overrides: flags set by hand, after manual review, that replace whatever the
query rules said, so the rules don't have to be tuned until they get every single abstract
right.

The overrides file is a CSV (e.g. configs/flag_overrides.csv), one row per abstract and
query group:

    abstract_id,year,group,flag,title,reason,date
    123,2019,general_cdr_all,false,"Carbonate formation on Mars","planetary, not CDR",2026-10-26

- group: a query group from the query config (not a composite -- composites are recomputed
  from the groups afterwards, so they always agree with them).
- flag: true or false (any capitalisation, since Excel writes TRUE/FALSE).
- title: the start of the abstract's real title, as a check that abstract_id/year point to
  the abstract you meant.
- Any other columns (reason, date, ...) are notes for people; nothing reads them.
"""

from pathlib import Path

import pandas as pd

REQUIRED_COLUMNS = ["abstract_id", "year", "group", "flag", "title"]


def _simplify(title: str) -> str:
    """Lowercase, with runs of whitespace collapsed -- for the title check, so a re-typed or
    re-saved title still matches."""
    return " ".join(str(title).lower().split())


def load_overrides(
    path: str | Path, flagged: pd.DataFrame, group_names: list[str]
) -> pd.DataFrame:
    """Read the overrides CSV and check every row against the flagged data. Raises on any
    problem, so a mistake can't silently change the wrong flag. Returns the rows with `year`
    as an int and `flag` as a bool."""
    # Everything read as text, so an abstract_id like "0123" or a title like "1.5 degrees"
    # stays exactly as written; empty cells become "". "utf-8-sig" also reads Excel's "CSV
    # UTF-8", which starts the file with an invisible byte-order mark.
    overrides = pd.read_csv(
        path, dtype=str, keep_default_na=False, encoding="utf-8-sig"
    )

    # 1. The required columns are there.
    missing = [c for c in REQUIRED_COLUMNS if c not in overrides.columns]
    if missing:
        raise ValueError(f"{path}: missing column(s) {missing}")

    # 2. Every row has an abstract_id, year, group, flag, and title, and they're valid.
    for col in REQUIRED_COLUMNS:
        overrides[col] = overrides[col].str.strip()
        empty_rows = overrides.index[overrides[col] == ""]
        if len(empty_rows):
            raise ValueError(
                f"{path}: empty {col!r} in row(s) {_file_rows(empty_rows)}"
            )

    bad_years = overrides.index[~overrides["year"].str.fullmatch(r"\d{4}")]
    if len(bad_years):
        raise ValueError(
            f"{path}: year must be 4 digits, row(s) {_file_rows(bad_years)}"
        )
    overrides["year"] = overrides["year"].astype(int)

    flag_text = overrides["flag"].str.lower()
    bad_flags = overrides.index[~flag_text.isin(["true", "false"])]
    if len(bad_flags):
        raise ValueError(
            f"{path}: flag must be true or false, row(s) {_file_rows(bad_flags)}"
        )
    overrides["flag"] = flag_text == "true"

    unknown_groups = sorted(set(overrides["group"]) - set(group_names))
    if unknown_groups:
        raise ValueError(
            f"{path}: unknown query group(s) {unknown_groups} -- must be a group in the "
            "query config (not a composite)"
        )

    # 3. No abstract + group is listed twice.
    duplicated = overrides.duplicated(["abstract_id", "year", "group"], keep=False)
    if duplicated.any():
        raise ValueError(
            f"{path}: the same abstract and group are listed more than once, "
            f"row(s) {_file_rows(overrides.index[duplicated])}"
        )

    # 4. Every abstract exists in the flagged data, and its title starts with the title given.
    real_titles = flagged.set_index(["abstract_id", "year"])["title"]
    for i, row in overrides.iterrows():
        key = (row["abstract_id"], row["year"])
        if key not in real_titles.index:
            raise ValueError(
                f"{path}, row {_file_rows([i])}: no abstract {row['abstract_id']} in "
                f"{row['year']}"
            )
        real_title = real_titles.loc[key]
        if not _simplify(real_title).startswith(_simplify(row["title"])):
            raise ValueError(
                f"{path}, row {_file_rows([i])}: title {row['title']!r} doesn't match the "
                f"start of abstract {row['abstract_id']} ({row['year']})'s real title "
                f"{real_title!r} -- wrong abstract_id/year, or (if the file was saved from "
                'Excel) saved as plain "CSV" rather than "CSV UTF-8"?'
            )

    return overrides


def _file_rows(index) -> list[int]:
    """Row numbers as they appear in a spreadsheet: the header is row 1."""
    return [int(i) + 2 for i in index]


def apply_overrides(
    flagged: pd.DataFrame, overrides: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Set each overridden match_<group> to the override's flag. Composites are NOT updated
    here -- recompute them afterwards with matcher.add_composite_flags().

    Returns the new flags, and a report: every override row plus what the rules had said
    (`rule_flag`) and whether the override changed it (`changed`)."""
    result = flagged.copy()
    row_for_key = pd.Series(
        result.index, index=pd.MultiIndex.from_frame(result[["abstract_id", "year"]])
    )

    report = overrides.copy()
    rule_flags = []
    for _, row in overrides.iterrows():
        df_row = row_for_key.loc[(row["abstract_id"], row["year"])]
        col = f"match_{row['group']}"
        rule_flags.append(bool(result.at[df_row, col]))
        result.at[df_row, col] = row["flag"]
    report["rule_flag"] = rule_flags
    report["changed"] = report["rule_flag"] != report["flag"]
    return result, report
