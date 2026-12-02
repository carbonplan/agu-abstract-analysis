from pathlib import Path

import pandas as pd
import pytest

from agu_abstracts.flag_postprocessing import add_other_or_general_flag
from agu_abstracts.paths import (
    overridden_path,
    processed_for_web_crosswalk_copy_path,
    processed_for_web_path,
)
from agu_abstracts.scripts.process_for_web import process_for_web
from agu_abstracts.sections import load_crosswalk

HEADER = "program_code_original,program_code_category,program_title_category\n"
SY_TITLE = "SCIENCE AND SOCIETY (combined with PUBLIC AFFAIRS pre-2020)"
CROSSWALK_ROWS = [
    "A,A,",
    "GC,GC,",
    "EP,OTHER,Other",
    "TOWNHALL,OTHER,Other",
    f"PA,SY,{SY_TITLE}",
    f"SY,SY,{SY_TITLE}",
]
SRM_GROUPS = ["sai", "mcb", "other_cloud_mods", "other_srm", "srm_general"]
CE_SPECIFIC = [
    "all_srm",
    "all_cdr",
    "weather_modification",
    "cryosphere_modification",
    "methane_removal",
]
CE_GROUPS = ["climate_engineering_general"] + CE_SPECIFIC[1:]
MCDR_GROUPS = ["oif", "oae", "mcdr_other", "mcdr_general"]
CDR_NON_MARINE_GROUPS = [
    "erw",
    "dac",
    "bicrs",
    "biochar",
    "cdr_other",
    "general_cdr_all",
]
# Groups other_srm and mcdr_other are made of; the web step drops them (left False here).
SUBGROUPS = [
    "sunshades",
    "sea_ice_albedo_enhancement",
    "general_albedo_mod",
    "macronutrient_fertilization",
    "macroalgae",
    "doc",
    "biomass_sinking",
    "artificial_upwelling",
    "other_sea_ice_modification",
    "glacier_modification",
]
NO_MCDR_FLAGS = {
    f"match_{group}": False
    for group in MCDR_GROUPS + ["mcdr", "land_cdr"] + CDR_NON_MARINE_GROUPS + SUBGROUPS
}
NO_SRM_FLAGS = {
    f"match_{group}": False
    for group in SRM_GROUPS + CE_GROUPS + ["all_srm", "all_climate_engineering"]
} | NO_MCDR_FLAGS


def write_overridden(output_dir, make_abstract_record, codes_and_titles=None):
    """A small overridden file, as override.py would write it."""
    if codes_and_titles is None:
        codes_and_titles = [
            ("A", "Atmospheric Sciences"),
            ("GC", "Global Environmental Change"),
            ("EP", "Earth and Planetary Surface Processes"),
            ("TOWNHALL", "Town Hall"),
            ("PA", "Public Affairs"),
            ("SY", "Science and Society"),
        ]
    records = [
        make_abstract_record(
            abstract_id=str(i), program_code=code, program_title=title, **NO_SRM_FLAGS
        )
        for i, (code, title) in enumerate(codes_and_titles, start=1)
    ]
    path = overridden_path(output_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(records).to_parquet(path, index=False)
    return path


def write_crosswalk(tmp_path, rows=CROSSWALK_ROWS, header=HEADER, encoding="utf-8"):
    path = tmp_path / "section_crosswalk.csv"
    path.write_text(header + "".join(row + "\n" for row in rows), encoding=encoding)
    return path


def test_sections_are_simplified_and_originals_kept(tmp_path, make_abstract_record):
    output_dir = tmp_path / "output"
    in_path = write_overridden(output_dir, make_abstract_record)
    original_bytes = in_path.read_bytes()
    crosswalk_path = write_crosswalk(tmp_path)

    out_path = process_for_web(output_dir, crosswalk_path)

    assert out_path == processed_for_web_path(output_dir)
    result = pd.read_parquet(out_path).set_index("abstract_id")
    assert list(result["program_code_original"]) == [
        "A",
        "GC",
        "EP",
        "TOWNHALL",
        "PA",
        "SY",
    ]
    assert list(result["program_code_category"]) == [
        "A",
        "GC",
        "OTHER",
        "OTHER",
        "SY",
        "SY",
    ]
    # program_code (= the category), has_abstract_text and abstract_text are dropped for the web
    assert "program_code" not in result.columns
    assert "has_abstract_text" not in result.columns
    assert "abstract_text" not in result.columns
    assert "title" in result.columns
    # titles come from the crosswalk where it gives one; blank keeps the abstract's own
    assert list(result["program_title"]) == [
        "Atmospheric Sciences",
        "Global Environmental Change",
        "Other",
        "Other",
        SY_TITLE,
        SY_TITLE,
    ]
    # the section columns sit together where program_code was; nothing else changes
    columns = list(result.columns)
    i = columns.index("program_code_original")
    assert columns[i + 1] == "program_code_category"
    assert result["match_sai"].tolist() == [False] * 6
    # input untouched, crosswalk copied byte for byte
    assert in_path.read_bytes() == original_bytes
    assert (
        processed_for_web_crosswalk_copy_path(output_dir).read_bytes()
        == crosswalk_path.read_bytes()
    )


def test_code_missing_from_crosswalk_raises_and_writes_nothing(
    tmp_path, make_abstract_record
):
    output_dir = tmp_path / "output"
    write_overridden(
        output_dir,
        make_abstract_record,
        [("A", "Atmospheric Sciences"), ("Townhall", "Town Hall")],
    )

    with pytest.raises(ValueError, match=r"not in the crosswalk.*'Townhall': 1"):
        process_for_web(output_dir, write_crosswalk(tmp_path))
    assert not processed_for_web_path(output_dir).exists()


@pytest.mark.parametrize(
    "header, rows, message",
    [
        ("SECTION_ORIGINAL,SECTION_CATEGORY\n", ["A,A"], "missing column"),
        (HEADER, ["A,A,", "GC,,"], r"empty 'program_code_category' in row\(s\) \[3\]"),
        (
            HEADER,
            ["A,A,", ",OTHER,"],
            r"empty 'program_code_original' in row\(s\) \[3\]",
        ),
        (HEADER, ["A,A,", "GC,GC,", "A,OTHER,"], r"more than once, row\(s\) \[2, 4\]"),
        (
            HEADER,
            ["PA,SY,Old", "SY,SY,New"],
            r"different program_title_category.*\['SY'\]",
        ),
        (
            HEADER,
            ["PA,SY,", "SY,SY,New"],
            r"different program_title_category.*\['SY'\]",
        ),
    ],
)
def test_bad_crosswalk_raises(tmp_path, header, rows, message):
    with pytest.raises(ValueError, match=message):
        load_crosswalk(write_crosswalk(tmp_path, rows=rows, header=header))


def test_crosswalk_without_title_column_keeps_every_title(
    tmp_path, make_abstract_record
):
    output_dir = tmp_path / "output"
    write_overridden(
        output_dir,
        make_abstract_record,
        [("A", "Atmospheric Sciences"), ("EP", "Earth")],
    )
    crosswalk_path = write_crosswalk(
        tmp_path,
        rows=["A,A", "EP,OTHER"],
        header="program_code_original,program_code_category\n",
    )

    result = pd.read_parquet(process_for_web(output_dir, crosswalk_path))

    assert list(result["program_code_category"]) == ["A", "OTHER"]
    assert list(result["program_title"]) == ["Atmospheric Sciences", "Earth"]


def test_reads_excel_csv_utf8_with_byte_order_mark(tmp_path, make_abstract_record):
    output_dir = tmp_path / "output"
    write_overridden(output_dir, make_abstract_record)

    out_path = process_for_web(
        output_dir, write_crosswalk(tmp_path, encoding="utf-8-sig")
    )

    assert "program_code_original" in pd.read_parquet(out_path).columns


def test_raises_if_overridden_file_missing(tmp_path):
    output_dir = tmp_path / "output"
    output_dir.mkdir()
    with pytest.raises(FileNotFoundError):
        process_for_web(output_dir, write_crosswalk(tmp_path))


def test_real_crosswalk_file_loads():
    """configs/section_crosswalk.csv passes the loader's checks."""
    crosswalk = load_crosswalk(
        Path(__file__).parent.parent / "configs" / "section_crosswalk.csv"
    )
    assert len(crosswalk) > 0


def srm_row(abstract_id, *groups):
    """One abstract's SRM flags: true for `groups`, and the composite as their OR."""
    row = {"abstract_id": abstract_id}
    row.update({f"match_{group}": group in groups for group in SRM_GROUPS})
    row["match_all_srm"] = bool(groups)
    row.update({f"match_{group}": False for group in CE_GROUPS})
    row["match_all_climate_engineering"] = bool(groups)
    return row | NO_MCDR_FLAGS


def ce_row(abstract_id, *groups):
    """One abstract's climate engineering flags: true for `groups` (which may include
    "all_srm"/"all_cdr"), and all_climate_engineering as their OR. Any SRM flag set
    here is set via srm_general, so the SRM step leaves it alone."""
    row = {"abstract_id": abstract_id}
    row.update({f"match_{group}": False for group in SRM_GROUPS})
    row["match_srm_general"] = "all_srm" in groups
    row["match_all_srm"] = "all_srm" in groups
    row.update({f"match_{group}": group in groups for group in CE_GROUPS})
    row["match_all_climate_engineering"] = bool(groups)
    row = row | NO_MCDR_FLAGS
    row["match_general_cdr_all"] = (
        "all_cdr" in groups
    )  # so all_cdr has a group behind it
    return row


def mcdr_row(abstract_id, *groups):
    """One abstract's marine CDR flags: true for `groups`, and mcdr as their OR. all_cdr and
    all_climate_engineering are set to match, so the climate engineering step leaves it alone."""
    row = ce_row(abstract_id, *(["all_cdr"] if groups else []))
    row["match_general_cdr_all"] = False
    row.update({f"match_{group}": group in groups for group in MCDR_GROUPS})
    row["match_mcdr"] = bool(groups)
    return row


def cdr_row(abstract_id, *groups):
    """One abstract's CDR flags: true for `groups` (any marine or non-marine CDR group), with
    mcdr and all_cdr as their ORs."""
    row = ce_row(abstract_id, *(["all_cdr"] if groups else []))
    row.update(
        {
            f"match_{group}": group in groups
            for group in MCDR_GROUPS + CDR_NON_MARINE_GROUPS
        }
    )
    row["match_mcdr"] = any(group in MCDR_GROUPS for group in groups)
    row["match_land_cdr"] = any(group in ["bicrs", "biochar"] for group in groups)
    return row


def add_srm_flag(df):
    return add_other_or_general_flag(
        df,
        composite="all_srm",
        specific_groups=["sai", "mcb", "other_cloud_mods", "other_srm"],
        other_or_general_groups=["srm_general"],
        new_group="general_srm",
    )


def test_general_srm_only_when_no_other_srm_flag(tmp_path, make_abstract_record):
    output_dir = tmp_path / "output"
    rows = [
        srm_row("general only", "srm_general"),
        srm_row("other only", "other_srm"),
        srm_row("both broad", "other_srm", "srm_general"),
        srm_row("general + sai", "srm_general", "sai"),
        srm_row("other + mcb", "other_srm", "mcb"),
        srm_row("all three + sai", "other_srm", "srm_general", "sai"),
        srm_row("general + cloud", "srm_general", "other_cloud_mods"),
        srm_row("sai only", "sai"),
        srm_row("none"),
    ]
    path = overridden_path(output_dir)
    path.parent.mkdir(parents=True)
    pd.DataFrame(
        [make_abstract_record(program_code="A", **row) for row in rows]
    ).to_parquet(path, index=False)

    result = pd.read_parquet(process_for_web(output_dir, write_crosswalk(tmp_path)))

    flags = result.set_index("abstract_id")[["match_other_srm", "match_general_srm"]]
    assert {k: tuple(v) for k, v in flags.iterrows()} == {
        # (other_srm, general_srm)
        "general only": (False, True),
        "other only": (True, False),
        "both broad": (True, False),  # other_srm counts as specific
        "general + sai": (False, False),
        "other + mcb": (True, False),
        "all three + sai": (True, False),
        "general + cloud": (False, False),
        "sai only": (False, False),
        "none": (False, False),
    }
    # srm_general is gone; other_srm and the new column follow the specific groups
    match_cols = [c for c in result.columns if c.startswith("match_")]
    assert match_cols[:5] == [
        "match_sai",
        "match_mcb",
        "match_other_cloud_mods",
        "match_other_srm",
        "match_general_srm",
    ]
    assert "match_srm_general" not in match_cols
    # every SRM abstract is under exactly one of: a specific flag, or general
    specific = result[
        ["match_sai", "match_mcb", "match_other_cloud_mods", "match_other_srm"]
    ].any(axis=1)
    assert (specific | result["match_general_srm"]).equals(result["match_all_srm"])
    assert not (specific & result["match_general_srm"]).any()


def test_composite_with_a_group_not_listed_raises():
    """e.g. a new SRM group was added to all_srm in the config, but not to
    flag_postprocessing.py -- its abstracts would otherwise vanish from every group."""
    df = pd.DataFrame([srm_row("1", "sai"), srm_row("2")])
    df.loc[1, "match_all_srm"] = True  # flagged by some group not in the lists

    with pytest.raises(ValueError, match="1 abstract"):
        add_srm_flag(df)


def test_missing_srm_column_raises():
    df = pd.DataFrame([srm_row("1", "sai")]).drop(columns="match_mcb")
    with pytest.raises(ValueError, match="match_mcb"):
        add_srm_flag(df)


def test_no_web_flag_for_general_climate_engineering(tmp_path, make_abstract_record):
    """match_climate_engineering_general is dropped with no replacement, and
    match_all_climate_engineering is recomputed without it."""
    output_dir = tmp_path / "output"
    rows = [
        ce_row("general only", "climate_engineering_general"),
        ce_row("general + srm", "climate_engineering_general", "all_srm"),
        ce_row(
            "general + cryosphere",
            "climate_engineering_general",
            "cryosphere_modification",
        ),
        ce_row("cdr only", "all_cdr"),
        ce_row("none"),
    ]
    path = overridden_path(output_dir)
    path.parent.mkdir(parents=True)
    pd.DataFrame(
        [make_abstract_record(program_code="A", **row) for row in rows]
    ).to_parquet(path, index=False)

    result = pd.read_parquet(process_for_web(output_dir, write_crosswalk(tmp_path)))

    assert "match_climate_engineering_general" not in result.columns
    assert "match_other_or_general_climate_engineering" not in result.columns
    flags = result.set_index("abstract_id")["match_all_climate_engineering"]
    assert flags.to_dict() == {
        "general only": False,  # general climate engineering alone leaves the total too
        "general + srm": True,
        "general + cryosphere": True,
        "cdr only": True,
        "none": False,
    }


def test_other_or_general_mcdr_keeps_mcdr_other_even_with_oif_or_oae(
    tmp_path, make_abstract_record
):
    output_dir = tmp_path / "output"
    rows = [
        mcdr_row("general only", "mcdr_general"),
        mcdr_row("general + oif", "mcdr_general", "oif"),
        mcdr_row("general + oae", "mcdr_general", "oae"),
        mcdr_row("other only", "mcdr_other"),
        mcdr_row("other + oae", "mcdr_other", "oae"),
        mcdr_row("other + general + oif", "mcdr_other", "mcdr_general", "oif"),
        mcdr_row("oae only", "oae"),
        mcdr_row("none"),
    ]
    path = overridden_path(output_dir)
    path.parent.mkdir(parents=True)
    pd.DataFrame(
        [make_abstract_record(program_code="A", **row) for row in rows]
    ).to_parquet(path, index=False)

    result = pd.read_parquet(process_for_web(output_dir, write_crosswalk(tmp_path)))

    flags = result.set_index("abstract_id")["match_other_or_general_mcdr"]
    assert flags.to_dict() == {
        "general only": True,
        "general + oif": False,
        "general + oae": False,
        "other only": True,
        "other + oae": True,
        "other + general + oif": True,
        "oae only": False,
        "none": False,
    }
    match_cols = [c for c in result.columns if c.startswith("match_")]
    assert "match_mcdr_general" not in match_cols
    assert "match_mcdr_other" not in match_cols
    # the new column takes the place of the first replaced one (mcdr_other, after oae)
    i = match_cols.index("match_oae")
    assert match_cols[i + 1] == "match_other_or_general_mcdr"
    # the intermediate composites are dropped for the web
    assert "match_mcdr" not in match_cols
    assert "match_land_cdr" not in match_cols
    # and so are the groups other_srm and mcdr_other are made of
    assert not [group for group in SUBGROUPS if f"match_{group}" in match_cols]


def test_general_cdr_only_when_no_specific_cdr_flag(tmp_path, make_abstract_record):
    output_dir = tmp_path / "output"
    rows = [
        cdr_row("general only", "general_cdr_all"),
        cdr_row("general + erw", "general_cdr_all", "erw"),
        cdr_row("general + dac", "general_cdr_all", "dac"),
        cdr_row("general + bicrs", "general_cdr_all", "bicrs"),
        cdr_row("general + biochar", "general_cdr_all", "biochar"),
        cdr_row("general + cdr_other", "general_cdr_all", "cdr_other"),
        cdr_row("general + oif", "general_cdr_all", "oif"),
        cdr_row("general + oae", "general_cdr_all", "oae"),
        # mcdr_general alone becomes other_or_general_mcdr, so this isn't general CDR
        cdr_row("general + mcdr_general", "general_cdr_all", "mcdr_general"),
        cdr_row("general + mcdr_other", "general_cdr_all", "mcdr_other"),
        cdr_row("erw only", "erw"),
        cdr_row("none"),
    ]
    path = overridden_path(output_dir)
    path.parent.mkdir(parents=True)
    pd.DataFrame(
        [make_abstract_record(program_code="A", **row) for row in rows]
    ).to_parquet(path, index=False)

    result = pd.read_parquet(process_for_web(output_dir, write_crosswalk(tmp_path)))

    flags = result.set_index("abstract_id")["match_general_cdr"]
    assert flags[flags].index.tolist() == ["general only"]
    assert "match_general_cdr_all" not in result.columns
    assert "match_all_cdr" in result.columns
    # every CDR abstract is under general_cdr or a specific CDR flag
    specific = result[
        [
            "match_erw",
            "match_oif",
            "match_oae",
            "match_other_or_general_mcdr",
            "match_dac",
            "match_bicrs",
            "match_biochar",
            "match_cdr_other",
        ]
    ].any(axis=1)
    assert (specific | result["match_general_cdr"]).equals(result["match_all_cdr"])
    assert not (specific & result["match_general_cdr"]).any()
