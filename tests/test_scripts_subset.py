import pandas as pd
import pytest

from agu_abstracts.scripts.subset import subset_to_flagged
from agu_abstracts.paths import subset_to_flagged_path


def write_compiled_flagged(output_dir, records):
    """Writes the overridden file (flags after manual overrides) -- subset.py's input."""
    overridden_dir = output_dir / "overridden"
    overridden_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(records).to_parquet(
        overridden_dir / "abstracts_all_years_filtered_flagged_overridden.parquet",
        index=False,
    )


def test_subset_to_flagged_keeps_only_rows_with_any_match_column_true(
    tmp_path, make_abstract_record
):
    output_dir = tmp_path / "output"
    write_compiled_flagged(
        output_dir,
        [
            make_abstract_record(
                abstract_id="1", match_sai=True, match_all_srm=True
            ),
            make_abstract_record(abstract_id="2", match_dac=True, match_all_cdr=True),
            make_abstract_record(
                abstract_id="3"
            ),  # no match_ columns at all -- treated as no match
            make_abstract_record(
                abstract_id="4", match_sai=False, match_all_srm=False
            ),
        ],
    )
    original_bytes = (
        output_dir / "overridden" / "abstracts_all_years_filtered_flagged_overridden.parquet"
    ).read_bytes()

    out_path = subset_to_flagged(output_dir)

    assert out_path == subset_to_flagged_path(output_dir)
    assert (
        out_path
        == output_dir
        / "subset_to_flagged"
        / "abstracts_all_years_filtered_flagged_subset.parquet"
    )
    subset = pd.read_parquet(out_path)
    assert sorted(subset["abstract_id"]) == ["1", "2"]
    # original file is untouched
    assert (
        output_dir / "overridden" / "abstracts_all_years_filtered_flagged_overridden.parquet"
    ).read_bytes() == original_bytes


def test_subset_to_flagged_raises_if_source_missing(tmp_path):
    output_dir = tmp_path / "output"
    output_dir.mkdir()
    with pytest.raises(FileNotFoundError):
        subset_to_flagged(output_dir)


def test_subset_to_flagged_raises_if_no_match_columns_present(
    tmp_path, make_abstract_record
):
    output_dir = tmp_path / "output"
    write_compiled_flagged(output_dir, [make_abstract_record(abstract_id="1")])

    with pytest.raises(ValueError, match="no match_"):
        subset_to_flagged(output_dir)


def test_subset_to_flagged_raises_if_result_would_be_empty(
    tmp_path, make_abstract_record
):
    output_dir = tmp_path / "output"
    write_compiled_flagged(
        output_dir,
        [
            make_abstract_record(abstract_id="1", match_sai=False),
            make_abstract_record(abstract_id="2", match_sai=False),
        ],
    )

    with pytest.raises(ValueError, match="0 rows"):
        subset_to_flagged(output_dir)

    assert not subset_to_flagged_path(output_dir).exists()
