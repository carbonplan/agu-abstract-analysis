from __future__ import annotations

import pandas as pd


def filter_abstracts(df: pd.DataFrame) -> pd.DataFrame:
    """Keep only rows with real abstract text.

    The single criterion is has_abstract_text == True. This also drops every
    CANCELLED/CANCELED-titled entry as a side effect -- confirmed against the
    full 2024 dataset that all of those already have has_abstract_text ==
    False, so no separate title-pattern rule is needed.

    Note this does NOT filter on the separate `withdrawn` column -- a withdrawn
    paper that still carries real abstract text is kept. `withdrawn` and
    "CANCELLED in the title" are different concepts (confirmed empirically:
    every CANCELLED-titled row in the 2024 data had withdrawn == False), and
    only the latter is addressed here.
    """
    if "has_abstract_text" not in df.columns:
        raise ValueError(
            "filter_abstracts: 'has_abstract_text' column not found -- is this "
            "a valid compiled file from scripts/compile.py?"
        )
    return df[df["has_abstract_text"]].reset_index(drop=True)
