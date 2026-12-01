from __future__ import annotations

import argparse
import logging
from pathlib import Path

import pandas as pd

from agu_abstracts.filterer import filter_abstracts
from agu_abstracts.paths import compiled_filtered_path, compiled_path

logger = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Filter output/compiled/abstracts_all_years.parquet down to real abstracts "
            "only (drops entries with no abstract text: Discussion, Q&A, Remarks, "
            "cancelled talks, Lightning Talks, etc.) -> "
            "output/filtered/abstracts_all_years_filtered.parquet. Never modifies the "
            "input file."
        )
    )
    parser.add_argument(
        "--output-dir", default="output", help="Root output directory (default: output)"
    )
    return parser.parse_args()


def filter_compiled(output_dir: Path) -> Path:
    in_path = compiled_path(output_dir)
    if not in_path.exists():
        raise FileNotFoundError(
            f"Missing {in_path} -- run "
            "'uv run python src/agu_abstracts/scripts/compile.py' first"
        )

    df = pd.read_parquet(in_path)
    filtered = filter_abstracts(df)

    if filtered.empty:
        raise ValueError(
            f"Filtering {in_path} left 0 rows out of {len(df)} -- refusing to write an "
            "empty filtered file. Check that has_abstract_text is populated correctly."
        )

    out_path = compiled_filtered_path(output_dir)
    assert out_path != in_path, "filtered output path must never equal the source path"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Write via a temp file + atomic rename so a crash/interrupt mid-write can't
    # leave a previously-good filtered file truncated or corrupted.
    tmp_path = out_path.with_suffix(".parquet.tmp")
    filtered.to_parquet(tmp_path, index=False)
    tmp_path.replace(out_path)

    logger.info(
        "%d -> %d rows (dropped %d with no abstract text) -> %s",
        len(df),
        len(filtered),
        len(df) - len(filtered),
        out_path,
    )
    return out_path


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    args = parse_args()
    filter_compiled(Path(args.output_dir))


if __name__ == "__main__":
    main()
