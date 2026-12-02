import pandas as pd
import pytest
import yaml

from agu_abstracts.paths import (
    overridden_overrides_copy_path,
    overridden_path,
    override_report_path,
)
from agu_abstracts.scripts.override import override_flagged

QUERIES_DICT = {
    "queries": {"sai": ["sai"], "mcb": ["mcb"], "dac": ["direct air capture"]},
    "query_nesting": {"all_srm": ["sai", "mcb"], "all_cdr": ["dac"]},
}
HEADER = "abstract_id,year,group,flag,title,reason,date\n"


def write_flagged(output_dir, make_abstract_record):
    """A small flagged file, as flag.py would write it, plus its config copy."""
    flagged_dir = output_dir / "flagged"
    flagged_dir.mkdir(parents=True, exist_ok=True)
    records = [
        make_abstract_record(
            abstract_id="1",
            title="Stratospheric aerosol injection, revisited",
            match_sai=True,
            match_mcb=False,
            match_dac=False,
            match_all_srm=True,
            match_all_cdr=False,
        ),
        make_abstract_record(
            abstract_id="2",
            title="Carbonate formation on Mars",
            match_sai=False,
            match_mcb=False,
            match_dac=True,
            match_all_srm=False,
            match_all_cdr=True,
        ),
        make_abstract_record(
            abstract_id="3",
            title="Marine cloud brightening without the keywords",
            match_sai=False,
            match_mcb=False,
            match_dac=False,
            match_all_srm=False,
            match_all_cdr=False,
        ),
    ]
    path = flagged_dir / "abstracts_all_years_filtered_flagged.parquet"
    pd.DataFrame(records).to_parquet(path, index=False)
    (flagged_dir / "config_queries.yaml").write_text(yaml.dump(QUERIES_DICT))
    return path


def write_overrides(tmp_path, rows):
    path = tmp_path / "flag_overrides.csv"
    path.write_text(HEADER + "".join(row + "\n" for row in rows), encoding="utf-8")
    return path


def test_overrides_fix_false_positives_and_negatives_and_recompute_composites(
    tmp_path, make_abstract_record
):
    output_dir = tmp_path / "output"
    in_path = write_flagged(output_dir, make_abstract_record)
    original_bytes = in_path.read_bytes()
    overrides_path = write_overrides(
        tmp_path,
        [
            '2,2024,dac,false,Carbonate formation on Mars,"planetary, not CDR",2026-10-26',
            "3,2024,mcb,TRUE,marine cloud brightening,MCB without the keywords,2026-10-26",
        ],
    )

    out_path = override_flagged(output_dir, overrides_path)

    assert out_path == overridden_path(output_dir)
    result = pd.read_parquet(out_path).set_index("abstract_id")
    # false positive removed, and its composite follows
    assert not result.loc["2", "match_dac"]
    assert not result.loc["2", "match_all_cdr"]
    # false negative added, and its composite follows
    assert result.loc["3", "match_mcb"]
    assert result.loc["3", "match_all_srm"]
    # untouched abstract unchanged
    assert result.loc["1", "match_sai"] and result.loc["1", "match_all_srm"]
    # input untouched, overrides file copied byte for byte
    assert in_path.read_bytes() == original_bytes
    assert (
        overridden_overrides_copy_path(output_dir).read_bytes()
        == overrides_path.read_bytes()
    )


def test_report_says_what_the_rules_said_and_whether_each_override_changed_it(
    tmp_path, make_abstract_record
):
    output_dir = tmp_path / "output"
    write_flagged(output_dir, make_abstract_record)
    overrides_path = write_overrides(
        tmp_path,
        [
            "2,2024,dac,false,Carbonate formation,,",
            "1,2024,sai,true,Stratospheric aerosol,already flagged by the rules,",
        ],
    )

    override_flagged(output_dir, overrides_path)

    report = pd.read_csv(override_report_path(output_dir), dtype={"abstract_id": str})
    report = report.set_index("abstract_id")
    assert report.loc["2", "rule_flag"] == True  # noqa: E712
    assert report.loc["2", "changed"] == True  # noqa: E712
    assert report.loc["1", "rule_flag"] == True  # noqa: E712
    assert report.loc["1", "changed"] == False  # noqa: E712


def test_empty_overrides_file_passes_flags_through_unchanged(
    tmp_path, make_abstract_record
):
    output_dir = tmp_path / "output"
    in_path = write_flagged(output_dir, make_abstract_record)
    overrides_path = write_overrides(tmp_path, [])

    out_path = override_flagged(output_dir, overrides_path)

    pd.testing.assert_frame_equal(pd.read_parquet(out_path), pd.read_parquet(in_path))
    assert len(pd.read_csv(override_report_path(output_dir))) == 0


@pytest.mark.parametrize(
    "row, message",
    [
        ("9,2024,dac,false,Anything,,", "no abstract 9 in 2024"),
        ("2,2023,dac,false,Carbonate formation,,", "no abstract 2 in 2023"),
        ("2,2024,all_cdr,false,Carbonate formation,,", "unknown query group"),
        ("2,2024,dac,no,Carbonate formation,,", "flag must be true or false"),
        ("2,2024,dac,false,Ocean alkalinity,,", "doesn't match"),
        ("2,2024,dac,false,,,", "empty 'title'"),
        ("2,24,dac,false,Carbonate formation,,", "year must be 4 digits"),
    ],
)
def test_bad_override_rows_raise_and_write_nothing(
    tmp_path, make_abstract_record, row, message
):
    output_dir = tmp_path / "output"
    write_flagged(output_dir, make_abstract_record)
    overrides_path = write_overrides(tmp_path, [row])

    with pytest.raises(ValueError, match=message):
        override_flagged(output_dir, overrides_path)
    assert not overridden_path(output_dir).exists()


def test_same_abstract_and_group_listed_twice_raises(tmp_path, make_abstract_record):
    output_dir = tmp_path / "output"
    write_flagged(output_dir, make_abstract_record)
    overrides_path = write_overrides(
        tmp_path,
        [
            "2,2024,dac,false,Carbonate formation,,",
            "2,2024,dac,true,Carbonate formation,,",
        ],
    )

    with pytest.raises(ValueError, match=r"more than once, row\(s\) \[2, 3\]"):
        override_flagged(output_dir, overrides_path)


def test_reads_excel_csv_utf8_with_byte_order_mark_and_non_ascii_title(
    tmp_path, make_abstract_record
):
    output_dir = tmp_path / "output"
    write_flagged(output_dir, make_abstract_record)
    flagged_path = (
        output_dir / "flagged" / "abstracts_all_years_filtered_flagged.parquet"
    )
    df = pd.read_parquet(flagged_path)
    df.loc[df["abstract_id"] == "2", "title"] = "CO₂ uptake – on Mars"
    df.to_parquet(flagged_path, index=False)
    overrides_path = tmp_path / "flag_overrides.csv"
    overrides_path.write_text(
        HEADER + "2,2024,dac,false,CO₂ uptake – on Mars,,\n", encoding="utf-8-sig"
    )

    out_path = override_flagged(output_dir, overrides_path)

    result = pd.read_parquet(out_path).set_index("abstract_id")
    assert not result.loc["2", "match_dac"]


def test_missing_required_column_raises(tmp_path, make_abstract_record):
    output_dir = tmp_path / "output"
    write_flagged(output_dir, make_abstract_record)
    overrides_path = tmp_path / "flag_overrides.csv"
    overrides_path.write_text("abstract_id,year,group,flag\n2,2024,dac,false\n")

    with pytest.raises(ValueError, match=r"missing column\(s\) \['title'\]"):
        override_flagged(output_dir, overrides_path)


def test_raises_if_flagged_file_missing(tmp_path):
    output_dir = tmp_path / "output"
    output_dir.mkdir()
    with pytest.raises(FileNotFoundError):
        override_flagged(output_dir, write_overrides(tmp_path, []))


def test_real_overrides_file_loads(tmp_path, make_abstract_record):
    """configs/flag_overrides.csv has the columns the loader needs (rows aren't checked
    here -- they refer to real abstracts)."""
    from pathlib import Path

    columns = pd.read_csv(
        Path(__file__).parent.parent / "configs" / "flag_overrides.csv", nrows=0
    ).columns
    assert {"abstract_id", "year", "group", "flag", "title"} <= set(columns)
