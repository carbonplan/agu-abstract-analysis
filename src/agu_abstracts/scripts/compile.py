from __future__ import annotations

import argparse
import logging
from pathlib import Path

import pandas as pd

from agu_abstracts.paths import compiled_path, discover_years, year_parquet_path

logger = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Compile every year's raw abstracts_<year>.parquet (from output/raw/) into a "
            "single combined parquet file at output/compiled/abstracts_all_years.parquet. "
            "This is the only analysis step that reads output/raw/. Never modifies the "
            "per-year raw files."
        )
    )
    parser.add_argument(
        "--output-dir", default="output", help="Root output directory (default: output)"
    )
    return parser.parse_args()


def compile_years(output_dir: Path) -> Path:
    years = discover_years(output_dir)
    if not years:
        raise FileNotFoundError(
            f"No abstracts_<year>.parquet files found in {output_dir / 'raw'}"
        )

    paths = [year_parquet_path(output_dir, year) for year in years]
    combined = pd.concat([pd.read_parquet(p) for p in paths], ignore_index=True)

    out_path = compiled_path(output_dir)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Atomic write (temp file + rename), same pattern as scripts/filter.py /
    # scripts/flag.py, so a crash/interrupt mid-write can't leave a
    # previously-good compiled file truncated or corrupted.
    tmp_path = out_path.with_suffix(".parquet.tmp")
    combined.to_parquet(tmp_path, index=False)
    tmp_path.replace(out_path)

    logger.info(
        "Compiled %d year(s) %s -> %d rows -> %s",
        len(years),
        years,
        len(combined),
        out_path,
    )
    return out_path


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    args = parse_args()
    compile_years(Path(args.output_dir))


if __name__ == "__main__":
    main()
