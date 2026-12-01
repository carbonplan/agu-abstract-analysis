import pandas as pd
import pytest

from agu_abstracts.scripts.compile import compile_years


def write_raw(output_dir, year, records):
    raw_dir = output_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(records).to_parquet(raw_dir / f"abstracts_{year}.parquet", index=False)


def test_compile_years_concatenates_every_raw_year(tmp_path, make_abstract_record):
    output_dir = tmp_path / "output"
    write_raw(output_dir, 2020, [make_abstract_record(abstract_id="1", year=2020)])
    write_raw(output_dir, 2021, [make_abstract_record(abstract_id="2", year=2021)])

    out_path = compile_years(output_dir)

    assert out_path == output_dir / "compiled" / "abstracts_all_years.parquet"
    combined = pd.read_parquet(out_path)
    assert sorted(combined["abstract_id"]) == ["1", "2"]
    assert sorted(combined["year"]) == [2020, 2021]


def test_compile_years_does_not_touch_raw_files(tmp_path, make_abstract_record):
    output_dir = tmp_path / "output"
    write_raw(output_dir, 2020, [make_abstract_record(abstract_id="1", year=2020)])
    original_bytes = (output_dir / "raw" / "abstracts_2020.parquet").read_bytes()

    compile_years(output_dir)

    assert (
        output_dir / "raw" / "abstracts_2020.parquet"
    ).read_bytes() == original_bytes


def test_compile_years_raises_if_no_raw_years_exist(tmp_path):
    output_dir = tmp_path / "output"
    output_dir.mkdir()

    with pytest.raises(FileNotFoundError):
        compile_years(output_dir)

    assert not (output_dir / "compiled" / "abstracts_all_years.parquet").exists()
