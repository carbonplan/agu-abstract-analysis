import pandas as pd
import pytest
import yaml

from agu_abstracts.scripts.flag import flag_compiled

QUERIES_DICT = {"queries": {"solar_geo": ["solar geoengineering", "SAI"]}}


def write_filtered(output_dir, records):
    filtered_dir = output_dir / "filtered"
    filtered_dir.mkdir(parents=True, exist_ok=True)
    path = filtered_dir / "abstracts_all_years_filtered.parquet"
    pd.DataFrame(records).to_parquet(path, index=False)
    return path


def write_config(tmp_path, data=QUERIES_DICT):
    path = tmp_path / "config_queries.yaml"
    path.write_text(yaml.dump(data))
    return path


def test_flag_compiled_writes_single_all_years_file_without_touching_input(
    tmp_path, make_abstract_record
):
    output_dir = tmp_path / "output"
    in_path = write_filtered(
        output_dir,
        [
            make_abstract_record(
                abstract_id="1",
                year=2014,
                title="Solar geoengineering study",
                abstract_text="Real content.",
            ),
            make_abstract_record(
                abstract_id="2",
                year=2024,
                title="Unrelated",
                abstract_text="Ocean acidification.",
            ),
        ],
    )
    original_bytes = in_path.read_bytes()
    config_path = write_config(tmp_path)

    out_path = flag_compiled(output_dir, config_path)

    assert (
        out_path
        == output_dir / "flagged" / "abstracts_all_years_filtered_flagged.parquet"
    )
    flagged = pd.read_parquet(out_path)
    assert sorted(flagged["year"]) == [2014, 2024]
    assert list(flagged["match_solar_geo"]) == [True, False]
    # the filtered input file is untouched
    assert in_path.read_bytes() == original_bytes


def test_flag_compiled_preserves_all_rows_even_with_zero_matches(
    tmp_path, make_abstract_record
):
    # Unlike filtering, flagging never drops rows -- zero matches is a
    # legitimate (if unlucky) outcome, not an error.
    output_dir = tmp_path / "output"
    write_filtered(
        output_dir,
        [make_abstract_record(abstract_id="1", title="Unrelated", abstract_text="x")],
    )
    config_path = write_config(tmp_path)

    flagged = pd.read_parquet(flag_compiled(output_dir, config_path))

    assert len(flagged) == 1
    assert not flagged["match_solar_geo"].iloc[0]


def test_flag_compiled_adds_composite_flags(tmp_path, make_abstract_record):
    output_dir = tmp_path / "output"
    write_filtered(
        output_dir,
        [
            make_abstract_record(
                abstract_id="1",
                title="Marine cloud brightening study",
                abstract_text="MCB deployment.",
            ),
            make_abstract_record(
                abstract_id="2",
                title="Direct air capture study",
                abstract_text="DAC deployment.",
            ),
            make_abstract_record(
                abstract_id="3", title="Unrelated", abstract_text="Unrelated."
            ),
        ],
    )
    config_path = write_config(
        tmp_path,
        {
            "queries": {
                "sai": ["stratospheric aerosol injection"],
                "mcb": ["marine cloud brightening"],
                "dac": ["direct air capture"],
            },
            "query_nesting": {
                "all_geo": ["sai", "mcb"],
                "all_cdr": ["dac"],
            },
        },
    )

    flagged = pd.read_parquet(flag_compiled(output_dir, config_path))

    assert list(flagged["match_all_geo"]) == [True, False, False]
    assert list(flagged["match_all_cdr"]) == [False, True, False]


def test_flag_compiled_raises_if_filtered_file_missing(tmp_path):
    output_dir = tmp_path / "output"
    output_dir.mkdir()
    config_path = write_config(tmp_path)

    with pytest.raises(FileNotFoundError):
        flag_compiled(output_dir, config_path)


def test_flag_compiled_saves_a_copy_of_the_config(tmp_path, make_abstract_record):
    output_dir = tmp_path / "output"
    write_filtered(output_dir, [make_abstract_record(abstract_id="1")])
    config_path = tmp_path / "my_queries.yaml"
    config_path.write_text("# my notes\nqueries:\n  solar_geo:\n    - SAI\n")

    flag_compiled(output_dir, config_path)

    copy = output_dir / "flagged" / "config_queries.yaml"
    assert copy.read_text() == config_path.read_text()  # comments and all
    assert not list((output_dir / "flagged").glob("*.tmp"))


def test_flag_compiled_with_rule_conditions(tmp_path, make_abstract_record):
    output_dir = tmp_path / "output"
    write_filtered(
        output_dir,
        [
            make_abstract_record(
                abstract_id="1", abstract_text="Enhanced weathering for CO2 removal."
            ),
            make_abstract_record(
                abstract_id="2", abstract_text="Enhanced weathering in glacial times."
            ),
        ],
    )
    rule = {
        "phrase": "enhanced weathering",
        "also_needs_any": ["co2 removal"],
        "unless_any": ["glacial"],
    }
    config_path = write_config(tmp_path, {"queries": {"erw": [rule]}})

    flagged = pd.read_parquet(flag_compiled(output_dir, config_path))

    assert list(flagged["match_erw"]) == [True, False]
