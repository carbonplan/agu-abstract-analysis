import openpyxl
import pandas as pd
import pytest

from agu_abstracts.scripts.export import VARIANTS, load_records, write_excel


@pytest.mark.parametrize("variant", list(VARIANTS))
def test_load_records_reads_the_variants_all_years_file(
    tmp_path, make_abstract_record, variant
):
    output_dir = tmp_path / "output"
    path_fn, _ = VARIANTS[variant]
    path = path_fn(output_dir)
    path.parent.mkdir(parents=True)
    pd.DataFrame(
        [
            make_abstract_record(abstract_id="1", year=2014),
            make_abstract_record(abstract_id="2", year=2025),
        ]
    ).to_parquet(path, index=False)

    df = load_records(output_dir, variant)

    assert sorted(df["year"]) == [2014, 2025]


@pytest.mark.parametrize("variant", list(VARIANTS))
def test_load_records_raises_if_file_missing(tmp_path, variant):
    output_dir = tmp_path / "output"
    output_dir.mkdir()

    with pytest.raises(FileNotFoundError):
        load_records(output_dir, variant)


def test_write_excel_produces_readable_workbook_with_all_rows_and_columns(
    tmp_path, make_abstract_record
):
    record_1 = make_abstract_record(
        abstract_id="1",
        title="First title",
        abstract_text="Text with, lots, of commas, and stuff.",
    )
    record_2 = make_abstract_record(abstract_id="2", title="Second title")
    df = pd.DataFrame([record_1, record_2])
    out_path = tmp_path / "abstracts.xlsx"

    write_excel(df, out_path)

    assert out_path.exists()
    wb = openpyxl.load_workbook(out_path)
    sheet = wb["abstracts"]
    assert sheet.freeze_panes == "A2"
    rows = list(sheet.iter_rows(values_only=True))
    assert rows[0] == tuple(df.columns)
    assert len(rows) == len(df) + 1  # header + data rows
    # A value containing commas should come through untouched (this is the whole
    # point of xlsx over csv for abstract text).
    title_col = list(df.columns).index("abstract_text")
    assert rows[1][title_col] == record_1["abstract_text"]


def test_write_excel_strips_illegal_xml_control_characters(
    tmp_path, make_abstract_record
):
    # A stray control character in source text (e.g. a form-feed
    # mid-word) crashes openpyxl outright if not stripped first -- found via
    # a real title in the full compiled dataset: "Quantifi\x0ccation".
    record = make_abstract_record(
        abstract_id="1", title="Quantifi\x0ccation of Uncertainty"
    )
    df = pd.DataFrame([record])
    out_path = tmp_path / "abstracts.xlsx"

    write_excel(df, out_path)  # must not raise IllegalCharacterError

    wb = openpyxl.load_workbook(out_path)
    rows = list(wb["abstracts"].iter_rows(values_only=True))
    title_col = list(df.columns).index("title")
    assert rows[1][title_col] == "Quantification of Uncertainty"
