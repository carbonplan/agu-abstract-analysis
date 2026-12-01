from __future__ import annotations

import argparse
import re
from pathlib import Path

import pandas as pd

from agu_abstracts.paths import (
    compiled_filtered_path,
    compiled_flagged_path,
    compiled_path,
    overridden_path,
    processed_for_web_path,
    subset_to_flagged_path,
)

# openpyxl/Excel's XML format forbids these control characters outright -- a
# stray one in source text (e.g. a form-feed mid-word) crashes the
# whole export with IllegalCharacterError. Strip them rather than let one bad
# cell fail an otherwise-good multi-thousand-row export.
_ILLEGAL_XML_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

MAX_COLUMN_WIDTH = 60

# Which all-years analysis file to export -> (path getter, script command that writes it).
VARIANTS = {
    "compiled": (compiled_path, "compile.py"),
    "filtered": (compiled_filtered_path, "filter.py"),
    "flagged": (compiled_flagged_path, "flag.py configs/config_queries.yaml"),
    "overridden": (overridden_path, "override.py configs/flag_overrides.csv"),
    "processed_for_web": (
        processed_for_web_path,
        "process_for_web.py configs/section_crosswalk.csv",
    ),
    "flagged_subset": (subset_to_flagged_path, "subset.py"),
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Export one of the all-years analysis files to a single .xlsx file for "
            "visual inspection in Excel. The Parquet files remain the source of "
            "truth -- this is a read-only, disposable view onto them."
        )
    )
    parser.add_argument(
        "--variant",
        choices=list(VARIANTS),
        required=True,
        help=(
            "Which file to export: compiled (from compile.py), filtered (from "
            "filter.py), flagged (from flag.py -- rules only), overridden (from override.py -- "
            "flags with the manual overrides applied), processed_for_web (from process_for_web.py -- "
            "the web version), or flagged_subset (from subset.py -- only abstracts with at "
            "least one flag, after overrides)."
        ),
    )
    parser.add_argument(
        "--output-dir", default="output", help="Root output directory (default: output)"
    )
    parser.add_argument(
        "--out",
        default=None,
        help="Path to write the .xlsx file (default: <output-dir>/abstracts_<variant>.xlsx)",
    )
    return parser.parse_args()


def load_records(output_dir: Path, variant: str) -> pd.DataFrame:
    path_fn, script = VARIANTS[variant]
    path = path_fn(output_dir)
    if not path.exists():
        raise FileNotFoundError(
            f"Missing {path} -- run "
            f"'uv run python src/agu_abstracts/scripts/{script}' first"
        )
    return pd.read_parquet(path)


def _strip_illegal_xml_chars(value):
    return _ILLEGAL_XML_CHARS_RE.sub("", value) if isinstance(value, str) else value


def write_excel(df: pd.DataFrame, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df = df.copy()
    # pandas 3's native "str" dtype is separate from "object" -- include both
    # explicitly (rather than relying on the deprecated "object" fallback) so
    # this doesn't silently stop covering string columns in a future pandas.
    for col in df.select_dtypes(include=["object", "str"]).columns:
        df[col] = df[col].map(_strip_illegal_xml_chars)
    with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name="abstracts", index=False)
        worksheet = writer.sheets["abstracts"]
        worksheet.freeze_panes = "A2"  # keep the header row visible while scrolling
        for i, col in enumerate(df.columns, start=1):
            lengths = df[col].astype(str).str.len()
            width = min(max(len(col), int(lengths.quantile(0.9))) + 2, MAX_COLUMN_WIDTH)
            column_letter = worksheet.cell(row=1, column=i).column_letter
            worksheet.column_dimensions[column_letter].width = width


def main() -> None:
    args = parse_args()
    output_dir = Path(args.output_dir)
    out_path = (
        Path(args.out) if args.out else output_dir / f"abstracts_{args.variant}.xlsx"
    )

    df = load_records(output_dir, args.variant)
    write_excel(df, out_path)
    print(f"Wrote {len(df)} rows -> {out_path}")


if __name__ == "__main__":
    main()
