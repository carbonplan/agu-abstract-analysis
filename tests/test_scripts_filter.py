import pandas as pd
import pytest

from agu_abstracts.scripts.filter import filter_compiled


def write_compiled(output_dir, records):
    compiled_dir = output_dir / "compiled"
    compiled_dir.mkdir(parents=True, exist_ok=True)
    path = compiled_dir / "abstracts_all_years.parquet"
    pd.DataFrame(records).to_parquet(path, index=False)
    return path


def test_filter_compiled_writes_to_filtered_dir_without_touching_compiled(
    tmp_path, make_abstract_record
):
    output_dir = tmp_path / "output"
    compiled = write_compiled(
        output_dir,
        [
            make_abstract_record(abstract_id="1", year=2020),
            make_abstract_record(
                abstract_id="2",
                year=2021,
                title="Discussion",
                abstract_text="",
                has_abstract_text=False,
            ),
        ],
    )
    original_bytes = compiled.read_bytes()

    out_path = filter_compiled(output_dir)

    assert out_path == output_dir / "filtered" / "abstracts_all_years_filtered.parquet"
    filtered = pd.read_parquet(out_path)
    assert list(filtered["abstract_id"]) == ["1"]
    # the compiled input file is untouched
    assert compiled.read_bytes() == original_bytes


def test_filter_compiled_raises_if_compiled_file_missing(tmp_path):
    output_dir = tmp_path / "output"
    output_dir.mkdir()
    with pytest.raises(FileNotFoundError):
        filter_compiled(output_dir)


def test_filter_compiled_raises_if_result_would_be_empty(
    tmp_path, make_abstract_record
):
    output_dir = tmp_path / "output"
    write_compiled(
        output_dir,
        [
            make_abstract_record(
                abstract_id="1",
                title="Discussion",
                abstract_text="",
                has_abstract_text=False,
            )
        ],
    )

    with pytest.raises(ValueError, match="0 rows"):
        filter_compiled(output_dir)

    assert not (
        output_dir / "filtered" / "abstracts_all_years_filtered.parquet"
    ).exists()
