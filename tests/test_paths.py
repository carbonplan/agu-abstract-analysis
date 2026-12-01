from agu_abstracts.paths import discover_years


def test_discover_years_finds_year_files_only(tmp_path):
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    (raw_dir / "abstracts_2020.parquet").write_bytes(b"")
    (raw_dir / "abstracts_2024.parquet").write_bytes(b"")
    # a non-year, non-numeric stem should be skipped rather than crash
    (raw_dir / "abstracts_summary.parquet").write_bytes(b"")
    # a derived file living flat in the parent dir (never under raw/) --
    # must NOT be picked up as if it were its own year
    (tmp_path / "abstracts_2020_filtered.parquet").write_bytes(b"")

    assert discover_years(tmp_path) == [2020, 2024]
