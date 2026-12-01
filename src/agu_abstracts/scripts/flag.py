from __future__ import annotations

import argparse
import logging
import shutil
from pathlib import Path

import pandas as pd

from agu_abstracts.config import load_query_config
from agu_abstracts.matcher import add_composite_flags, flag_abstracts
from agu_abstracts.paths import (
    compiled_filtered_path,
    compiled_flagged_config_path,
    compiled_flagged_path,
)

logger = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Add one match_<group> boolean column per query group in the query "
            "config, plus one match_<composite> column per entry in its "
            "query_nesting section, to output/filtered/abstracts_all_years_filtered.parquet "
            "-> output/flagged/abstracts_all_years_filtered_flagged.parquet, with a "
            "copy of the query config next to it. Never modifies the input file."
        )
    )
    parser.add_argument(
        "config", help="Path to the query config (e.g. configs/config_queries.yaml)"
    )
    parser.add_argument(
        "--output-dir", default="output", help="Root output directory (default: output)"
    )
    return parser.parse_args()


def flag_compiled(output_dir: Path, config_path: Path) -> Path:
    config = load_query_config(config_path)
    in_path = compiled_filtered_path(output_dir)
    if not in_path.exists():
        raise FileNotFoundError(
            f"Missing {in_path} -- run "
            "'uv run python src/agu_abstracts/scripts/filter.py' first"
        )

    df = pd.read_parquet(in_path)
    flagged = flag_abstracts(df, config)
    flagged = add_composite_flags(flagged, config.query_nesting)

    out_path = compiled_flagged_path(output_dir)
    assert out_path != in_path, "flagged output path must never equal the source path"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Write via temp files + atomic renames so a crash/interrupt mid-write can't
    # leave a previously-good output file truncated or corrupted. The config
    # copy records exactly which rules made these flags.
    tmp_path = out_path.with_suffix(".parquet.tmp")
    flagged.to_parquet(tmp_path, index=False)
    config_copy = compiled_flagged_config_path(output_dir)
    tmp_config_copy = config_copy.with_suffix(".yaml.tmp")
    shutil.copy(config_path, tmp_config_copy)
    tmp_path.replace(out_path)
    tmp_config_copy.replace(config_copy)

    match_counts = {
        col: int(flagged[col].sum())
        for col in flagged.columns
        if col.startswith("match_")
    }
    logger.info(
        "%d rows -> %s | matches: %s", len(flagged), out_path, match_counts
    )
    return out_path


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    args = parse_args()
    flag_compiled(Path(args.output_dir), Path(args.config))


if __name__ == "__main__":
    main()
