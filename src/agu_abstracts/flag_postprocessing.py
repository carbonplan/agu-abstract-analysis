"""Flags simplified for the explorer tool.

When looking at CDR and SRM specifically, we flagged both general search terms (e.g. queries under `srm_general`)
and search terms for specific approaches within the broader category (e.g. `sai`, `mcb`). This means that there is a lot of overlap between
the general flags and the flags for specific approaches. Most abstracts about SAI also mention SRM. Instead of flagging pretty much all SAI abstracts as both `sai` and `srm_general`,
we edit the general group so that it is true only when
none of the specific groups are flagged. In other words, an abstract is counted as "general" only if it isn't
counted anywhere more specific. The specific groups themselves can still overlap each other
(e.g. an abstract can be both `sai` and `mcb`).

SRM keeps the `other` as its own, specific column, separate from the general category:

    match_general_srm = srm_general AND NOT (sai OR mcb OR other_cloud_mods OR other_srm)

We treat marine CDR a little differently, since it is already nested under the SRM category. To simplify visualiztions,
we group the general marine CDR with the "other" marine CDR group:

    match_other_or_general_mcdr = (mcdr_general AND NOT (oif OR oae OR mcdr_other))
                                  OR mcdr_other

Then, after the marine CDR step:

    match_general_cdr = general_cdr_all
        AND NOT (erw OR oif OR oae OR other_or_general_mcdr OR dac OR bicrs OR biochar
                 OR cdr_other)
"""

import pandas as pd

# Solar geoengineering (SRM): the groups of `all_srm` in configs/config_queries.yaml.
# `other_srm` (a composite of sunshades, sea_ice_albedo_enhancement, general_albedo_mod) is
# kept as its own column and counts as specific.
SRM_COMPOSITE = "all_srm"
SRM_SPECIFIC_GROUPS = ["sai", "mcb", "other_cloud_mods", "other_srm"]
SRM_OTHER_OR_GENERAL_GROUPS = ["srm_general"]
SRM_NEW_GROUP = "general_srm"

# Marine CDR: `mcdr` in configs/config_queries.yaml. Unlike the others, `mcdr_other` counts
# even when oif or oae is also flagged.
MCDR_COMPOSITE = "mcdr"
MCDR_SPECIFIC_GROUPS = ["oif", "oae"]
MCDR_OTHER_OR_GENERAL_GROUPS = ["mcdr_general"]
MCDR_ALWAYS_INCLUDED_GROUPS = ["mcdr_other"]
MCDR_NEW_GROUP = "other_or_general_mcdr"

# CDR: `all_cdr` in configs/config_queries.yaml. Must run after the marine CDR step, since
# `other_or_general_mcdr` is one of its specific flags (oif and oae cover the rest of `mcdr`).
CDR_COMPOSITE = "all_cdr"
CDR_SPECIFIC_GROUPS = [
    "erw",
    "oif",
    "oae",
    "other_or_general_mcdr",
    "dac",
    "bicrs",
    "biochar",
    "cdr_other",
]
CDR_OTHER_OR_GENERAL_GROUPS = ["general_cdr_all"]
CDR_NEW_GROUP = "general_cdr"


def add_other_or_general_flag(
    df: pd.DataFrame,
    composite: str,
    specific_groups: list[str],
    other_or_general_groups: list[str],
    new_group: str,
    always_included_groups: list[str] = (),
) -> pd.DataFrame:
    """Add `match_<new_group>`: true if any of `other_or_general_groups` is true and none of
    `specific_groups` is -- or if any of `always_included_groups` is true, whatever the
    specific groups say. Then drop the `other_or_general_groups` and `always_included_groups`
    columns; the new column takes the place of the first of them.

    With `always_included_groups`, an abstract can be in both the new flag and a specific
    group (e.g. `mcdr_other` and `oae`); without, it's always in exactly one.

    Raises if all the listed groups together don't cover every abstract the composite flags
    -- e.g. a new group was added to the composite in the query config but not here -- since
    that abstract would otherwise be missing from every remaining group."""
    specific_cols = [f"match_{group}" for group in specific_groups]
    other_or_general_cols = [f"match_{group}" for group in other_or_general_groups]
    always_cols = [f"match_{group}" for group in always_included_groups]
    composite_col = f"match_{composite}"
    new_col = f"match_{new_group}"

    # 1. All the columns are there, and the new one isn't yet.
    missing = [
        col
        for col in specific_cols + other_or_general_cols + always_cols + [composite_col]
        if col not in df.columns
    ]
    if missing:
        raise ValueError(f"missing column(s) {missing}")
    if new_col in df.columns:
        raise ValueError(f"{new_col} is already in the data")

    # 2. The groups cover exactly the abstracts the composite flags.
    any_specific = df[specific_cols].any(axis=1)
    any_other_or_general = df[other_or_general_cols].any(axis=1)
    any_always = df[always_cols].any(axis=1)  # all False if there are none
    covered = any_specific | any_other_or_general | any_always
    if not covered.equals(df[composite_col]):
        n = int((covered != df[composite_col]).sum())
        listed = [*specific_groups, *other_or_general_groups, *always_included_groups]
        raise ValueError(
            f"{n} abstract(s) where {composite_col} doesn't equal the OR of {listed} -- has a "
            f"group been added to or removed from {composite!r} in the query config?"
        )

    # 3. The new flag: other/general and nothing specific, or one of the always-included.
    result = df.copy()
    replaced_cols = other_or_general_cols + always_cols
    position = min(result.columns.get_loc(col) for col in replaced_cols)
    result.insert(
        position, new_col, (any_other_or_general & ~any_specific) | any_always
    )

    # 4. Drop the groups the new flag replaces.
    return result.drop(columns=replaced_cols)
