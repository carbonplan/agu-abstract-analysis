import pandas as pd


def filter_abstracts(df: pd.DataFrame) -> pd.DataFrame:
    """Keep only rows with real abstract text.

    The single criterion is has_abstract_text == True. Note this does NOT filter on the separate `withdrawn` column -- a withdrawn paper that still carries real abstract text is kept.
    """
    if "has_abstract_text" not in df.columns:
        raise ValueError(
            "filter_abstracts: 'has_abstract_text' column not found -- is this "
            "a valid compiled file from scripts/compile.py?"
        )
    return df[df["has_abstract_text"]].reset_index(drop=True)
