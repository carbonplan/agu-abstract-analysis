"""Simplified AGU sections: collapse the ~35 AGU
section codes in `program_code` (A, GC, EP, ...) into a smaller set of categories, for the web
version of the data.

The crosswalk is a CSV (e.g. configs/section_crosswalk.csv), one row per section code:

    program_code_original,program_code_category,program_title_category
    A,A,
    AE,OTHER,Other
    PA,SY,SCIENCE AND SOCIETY (combined with PUBLIC AFFAIRS pre-2020)

- program_code_original: a section code exactly as it appears in `program_code`.
- program_code_category: what that code becomes.
- program_title_category (optional): what `program_title` becomes for that code; blank keeps
  the abstract's own title. Codes in the same category must give the same title (or all be
  blank), so a category always has one title.
"""

from pathlib import Path

import pandas as pd

REQUIRED_COLUMNS = ["program_code_original", "program_code_category"]


def load_crosswalk(path: str | Path) -> pd.DataFrame:
    """Read the crosswalk CSV. Raises on any problem, so a typo can't silently put a section
    in the wrong category."""
    # Everything read as text, empty cells as "" (so a code like "NA" stays "NA"); "utf-8-sig"
    # also reads Excel's "CSV UTF-8", which starts the file with an invisible byte-order mark.
    crosswalk = pd.read_csv(
        path, dtype=str, keep_default_na=False, encoding="utf-8-sig"
    )

    # 1. The required columns are there.
    missing = [c for c in REQUIRED_COLUMNS if c not in crosswalk.columns]
    if missing:
        raise ValueError(f"{path}: missing column(s) {missing}")

    # 2. Every row has both a code and a category.
    for col in REQUIRED_COLUMNS:
        crosswalk[col] = crosswalk[col].str.strip()
        empty_rows = crosswalk.index[crosswalk[col] == ""]
        if len(empty_rows):
            raise ValueError(
                f"{path}: empty {col!r} in row(s) {_file_rows(empty_rows)}"
            )

    # 3. No code is listed twice.
    duplicated = crosswalk.duplicated("program_code_original", keep=False)
    if duplicated.any():
        raise ValueError(
            f"{path}: the same program_code_original is listed more than once, "
            f"row(s) {_file_rows(crosswalk.index[duplicated])}"
        )

    # 4. The optional title column: every code in a category gives the same title.
    if "program_title_category" not in crosswalk.columns:
        crosswalk["program_title_category"] = ""
    crosswalk["program_title_category"] = crosswalk[
        "program_title_category"
    ].str.strip()
    titles_per_category = crosswalk.groupby("program_code_category")[
        "program_title_category"
    ].nunique()
    mixed = sorted(titles_per_category.index[titles_per_category > 1])
    if mixed:
        raise ValueError(
            f"{path}: codes in the same category give different program_title_category "
            f"values (or some blank, some not), for category(s) {mixed}"
        )

    return crosswalk[REQUIRED_COLUMNS + ["program_title_category"]]


def _file_rows(index) -> list[int]:
    """Row numbers as they appear in a spreadsheet: the header is row 1."""
    return [int(i) + 2 for i in index]


def simplify_sections(df: pd.DataFrame, crosswalk: pd.DataFrame) -> pd.DataFrame:
    """Add `program_code_original` (a copy of `program_code`) and `program_code_category`
    (from the crosswalk) right after `program_code`, then overwrite `program_code` with the
    category, and `program_title` with the crosswalk's `program_title_category` wherever
    that isn't blank.

    Raises if any `program_code` in the data isn't in the crosswalk, rather than guessing a
    category for it."""
    by_code = crosswalk.set_index("program_code_original")
    category_for_code = by_code["program_code_category"]
    title_for_code = by_code["program_title_category"]

    # 1. Every code in the data is in the crosswalk.
    unmapped = df.loc[~df["program_code"].isin(category_for_code.index), "program_code"]
    if len(unmapped):
        counts = unmapped.value_counts(dropna=False).to_dict()
        raise ValueError(
            f"program_code(s) not in the crosswalk (code: rows): {counts} -- add them to "
            "the crosswalk CSV"
        )

    # 2. Keep the original code, and add the category next to it.
    result = df.copy()
    position = result.columns.get_loc("program_code") + 1
    result.insert(position, "program_code_original", result["program_code"])
    result.insert(
        position + 1,
        "program_code_category",
        result["program_code"].map(category_for_code),
    )

    # 3. Overwrite the code with its category, and the title with the crosswalk's title
    #    wherever one is given.
    new_titles = result["program_code_original"].map(title_for_code)
    has_new_title = new_titles != ""
    result["program_code"] = result["program_code_category"]
    result.loc[has_new_title, "program_title"] = new_titles[has_new_title]
    return result
