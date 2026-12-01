from __future__ import annotations

import argparse
import logging
import shutil
from pathlib import Path

import pandas as pd

from agu_abstracts.flag_postprocessing import (
    CDR_COMPOSITE,
    CDR_NEW_GROUP,
    CDR_OTHER_OR_GENERAL_GROUPS,
    CDR_SPECIFIC_GROUPS,
    MCDR_ALWAYS_INCLUDED_GROUPS,
    MCDR_COMPOSITE,
    MCDR_NEW_GROUP,
    MCDR_OTHER_OR_GENERAL_GROUPS,
    MCDR_SPECIFIC_GROUPS,
    SRM_COMPOSITE,
    SRM_NEW_GROUP,
    SRM_OTHER_OR_GENERAL_GROUPS,
    SRM_SPECIFIC_GROUPS,
    add_other_or_general_flag,
)
from agu_abstracts.paths import (
    overridden_path,
    processed_for_web_crosswalk_copy_path,
    processed_for_web_path,
)
from agu_abstracts.sections import load_crosswalk, simplify_sections

logger = logging.getLogger(__name__)

# Columns dropped from the web version.
WEB_DROPPED_COLUMNS = [
    "program_code",
    "has_abstract_text",
    "abstract_text",
    "match_land_cdr",
    "match_mcdr",
    # climate_engineering_general: no web flag for general climate engineering, and the web
    # all_climate_engineering doesn't count those abstracts either (see step 4).
    "match_climate_engineering_general",
    # The groups other_srm and mcdr_other are made of; on the web they're covered by
    # match_other_srm / match_other_or_general_mcdr.
    "match_sunshades",
    "match_sea_ice_albedo_enhancement",
    "match_general_albedo_mod",
    "match_macronutrient_fertilization",
    "match_macroalgae",
    "match_doc",
    "match_biomass_sinking",
    "match_artificial_upwelling",
    # The groups cryosphere_modification is made of, besides
    # sea_ice_albedo_enhancement (above); on the web they're covered by
    # match_cryosphere_modification.
    "match_other_sea_ice_modification",
    "match_glacier_modification",
]


# What match_all_climate_engineering is on the web: the members of all_climate_engineering in
# configs/config_queries.yaml except climate_engineering_general.
WEB_CLIMATE_ENGINEERING_GROUPS = [
    "all_srm",
    "all_cdr",
    "weather_modification",
    "cryosphere_modification",
    "methane_removal",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Prepare output/overridden/abstracts_all_years_filtered_flagged_overridden.parquet "
            "for the web: simplify the AGU section codes in program_code into categories, via "
            "a crosswalk CSV (keeping the original code in program_code_original), replace "
            "match_srm_general with match_general_srm (true only if no other SRM flag, "
            "other_srm included, is; match_other_srm is kept), drop "
            "match_climate_engineering_general (and recompute match_all_climate_engineering "
            "without it), replace match_mcdr_general and "
            "match_mcdr_other with "
            "match_other_or_general_mcdr, replace match_general_cdr_all with match_general_cdr "
            "(true only if no specific CDR flag is), and write "
            "output/processed_for_web/"
            "agu_climate_engineering_abstracts.parquet, plus a "
            "copy of the crosswalk. Drops program_code (same as program_code_category) and "
            "has_abstract_text, abstract_text, match_land_cdr, match_mcdr, and the groups "
            "the composites other_srm, mcdr_other and cryosphere_modification are made of "
            "(sunshades, ..., glacier_modification). "
            "Never modifies the input file."
        )
    )
    parser.add_argument(
        "crosswalk", help="Path to the section crosswalk CSV (e.g. configs/section_crosswalk.csv)"
    )
    parser.add_argument(
        "--output-dir", default="output", help="Root output directory (default: output)"
    )
    return parser.parse_args()


def process_for_web(output_dir: Path, crosswalk_path: Path) -> Path:
    in_path = overridden_path(output_dir)
    if not in_path.exists():
        raise FileNotFoundError(
            f"Missing {in_path} -- run 'uv run python src/agu_abstracts/scripts/override.py "
            "configs/flag_overrides.csv' first"
        )

    # 1. Read the overridden data and the crosswalk (raises on any problem).
    overridden = pd.read_parquet(in_path)
    crosswalk = load_crosswalk(crosswalk_path)

    # 2. Simplify the sections (raises if a code in the data isn't in the crosswalk).
    result = simplify_sections(overridden, crosswalk)

    # 3. Replace srm_general with general_srm: true only when no other SRM flag (sai, mcb,
    #    other_cloud_mods, other_srm) is. other_srm stays as it is; it's a composite, so it
    #    sits with the composites at the end -- move it next to the new flag.
    result = add_other_or_general_flag(
        result,
        composite=SRM_COMPOSITE,
        specific_groups=SRM_SPECIFIC_GROUPS,
        other_or_general_groups=SRM_OTHER_OR_GENERAL_GROUPS,
        new_group=SRM_NEW_GROUP,
    )
    other_srm = result.pop("match_other_srm")
    result.insert(result.columns.get_loc(f"match_{SRM_NEW_GROUP}"), "match_other_srm", other_srm)
    # cryosphere_modification is a composite too: move it next to weather modification, with
    # the other non-SRM, non-CDR flags.
    cryosphere = result.pop("match_cryosphere_modification")
    result.insert(
        result.columns.get_loc("match_weather_modification") + 1,
        "match_cryosphere_modification",
        cryosphere,
    )

    # 4. Climate engineering has no general flag on the web:
    #    match_climate_engineering_general is dropped in step 8, and all_climate_engineering is
    #    recomputed without it, so an abstract flagged only as general climate engineering
    #    isn't in the web total either.
    result["match_all_climate_engineering"] = result[
        [f"match_{group}" for group in WEB_CLIMATE_ENGINEERING_GROUPS]
    ].any(axis=1)

    # 5. Marine CDR: replace mcdr_general and mcdr_other with one flag -- mcdr_general when
    #    neither oif nor oae is flagged, or mcdr_other whatever else is flagged.
    result = add_other_or_general_flag(
        result,
        composite=MCDR_COMPOSITE,
        specific_groups=MCDR_SPECIFIC_GROUPS,
        other_or_general_groups=MCDR_OTHER_OR_GENERAL_GROUPS,
        always_included_groups=MCDR_ALWAYS_INCLUDED_GROUPS,
        new_group=MCDR_NEW_GROUP,
    )

    # 6. CDR: replace general_cdr_all with a flag that's true only when no specific CDR flag
    #    (erw, dac, ..., and the marine CDR flag from step 5) is.
    result = add_other_or_general_flag(
        result,
        composite=CDR_COMPOSITE,
        specific_groups=CDR_SPECIFIC_GROUPS,
        other_or_general_groups=CDR_OTHER_OR_GENERAL_GROUPS,
        new_group=CDR_NEW_GROUP,
    )

    # 7. Report the new flags (before step 8, which drops match_mcdr).
    for new_group, composite in [
        (SRM_NEW_GROUP, SRM_COMPOSITE),
        (MCDR_NEW_GROUP, MCDR_COMPOSITE),
        (CDR_NEW_GROUP, CDR_COMPOSITE),
    ]:
        logger.info(
            "match_%s: %d abstracts (of %d in match_%s)",
            new_group,
            int(result[f"match_{new_group}"].sum()),
            int(result[f"match_{composite}"].sum()),
            composite,
        )

    # 8. Drop columns the web version doesn't need: program_code (after step 2 it's the same
    #    as program_code_category), has_abstract_text (always true after filter.py), the
    #    abstract text itself (not published), the intermediate composites
    #    match_land_cdr and match_mcdr (all_cdr still covers them), match_climate_engineering_
    #    general (no web flag, step 4), and the groups that other_srm, mcdr_other and
    #    cryosphere_modification are made of (covered by those composites' own columns).
    result = result.drop(columns=WEB_DROPPED_COLUMNS)

    # 9. Write the new file and a copy of the crosswalk, via temp files + atomic renames so a
    #    crash mid-write can't leave a good file half-written.
    out_path = processed_for_web_path(output_dir)
    assert out_path != in_path, "processed output path must never equal the source path"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_suffix(".parquet.tmp")
    result.to_parquet(tmp_path, index=False)
    crosswalk_copy = processed_for_web_crosswalk_copy_path(output_dir)
    tmp_crosswalk_copy = crosswalk_copy.with_suffix(".csv.tmp")
    shutil.copy(crosswalk_path, tmp_crosswalk_copy)
    tmp_path.replace(out_path)
    tmp_crosswalk_copy.replace(crosswalk_copy)

    # 10. Report how many rows ended up in each section category.
    logger.info(
        "%d section codes -> %d categories:",
        result["program_code_original"].nunique(),
        result["program_code_category"].nunique(),
    )
    for category, n in result["program_code_category"].value_counts().items():
        logger.info("  %s: %d rows", category, n)
    logger.info("%d rows -> %s", len(result), out_path)
    return out_path


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    args = parse_args()
    process_for_web(Path(args.output_dir), Path(args.crosswalk))


if __name__ == "__main__":
    main()
