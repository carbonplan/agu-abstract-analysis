from __future__ import annotations

import argparse
import logging
from pathlib import Path

import pandas as pd

from agu_abstracts.paths import overridden_path, subset_to_flagged_path

logger = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Subset the flagged dataset (with manual overrides applied) down to only abstracts where at least "
            "one match_<group>/match_<composite> flag is True -- for manual inspection of "
            "what specific query terms are actually matching. Never modifies the input "
            "file -- writes a new file under output/subset_to_flagged/."
        )
    )
    parser.add_argument(
        "--output-dir", default="output", help="Root output directory (default: output)"
    )
    return parser.parse_args()


def subset_to_flagged(output_dir: Path) -> Path:
    in_path = overridden_path(output_dir)
    if not in_path.exists():
        raise FileNotFoundError(
            f"Missing {in_path} -- run 'uv run python src/agu_abstracts/scripts/override.py configs/flag_overrides.csv' first"
        )

    df = pd.read_parquet(in_path)
    match_cols = [c for c in df.columns if c.startswith("match_")]
    if not match_cols:
        raise ValueError(f"{in_path} has no match_<...> columns to subset on")

    subset = df[df[match_cols].any(axis=1)]

    if subset.empty:
        raise ValueError(
            f"Subsetting {in_path} to flagged rows left 0 rows -- refusing to write an "
            "empty subset file. Check that at least one query group has real matches."
        )

    out_path = subset_to_flagged_path(output_dir)
    assert out_path != in_path, "subset output path must never equal the source path"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Write via a temp file + atomic rename so a crash/interrupt mid-write can't
    # leave a previously-good output file truncated or corrupted.
    tmp_path = out_path.with_suffix(".parquet.tmp")
    subset.to_parquet(tmp_path, index=False)
    tmp_path.replace(out_path)

    logger.info(
        "Subset to flagged: %d -> %d rows (dropped %d with no query match) -> %s",
        len(df),
        len(subset),
        len(df) - len(subset),
        out_path,
    )
    return out_path


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    args = parse_args()
    subset_to_flagged(Path(args.output_dir))


if __name__ == "__main__":
    main()
