import pandas as pd
import pytest

from agu_abstracts.filterer import filter_abstracts


def test_filter_abstracts_drops_rows_without_text(make_abstract_record):
    df = pd.DataFrame(
        [
            make_abstract_record(
                abstract_id="1",
                title="Discussion",
                abstract_text="",
                has_abstract_text=False,
            ),
            make_abstract_record(
                abstract_id="2",
                title="Welcoming Remarks",
                abstract_text="",
                has_abstract_text=False,
            ),
        ]
    )
    filtered = filter_abstracts(df)
    assert len(filtered) == 0


def test_filter_abstracts_keeps_withdrawn_rows_that_still_have_text(
    make_abstract_record,
):
    # withdrawn and "no abstract text" are different concepts (see module
    # docstring) -- this function only ever looks at has_abstract_text.
    df = pd.DataFrame(
        [make_abstract_record(abstract_id="1", has_abstract_text=True, withdrawn=True)]
    )
    filtered = filter_abstracts(df)
    assert len(filtered) == 1


def test_filter_abstracts_raises_clear_error_if_column_missing():
    df = pd.DataFrame([{"abstract_id": "1", "title": "No has_abstract_text column"}])
    with pytest.raises(ValueError, match="has_abstract_text"):
        filter_abstracts(df)
