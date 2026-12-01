from __future__ import annotations

import argparse
import logging
import shutil
from pathlib import Path

import pandas as pd

from agu_abstracts.config import load_query_config
from agu_abstracts.matcher import add_composite_flags
from agu_abstracts.overrides import apply_overrides, load_overrides
from agu_abstracts.paths import (
    compiled_flagged_config_path,
    compiled_flagged_path,
    overridden_overrides_copy_path,
    overridden_path,
    override_report_path,
)

logger = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Apply manual flag overrides (a CSV of abstract + query group + true/false, from "
            "manual review) to output/flagged/abstracts_all_years_filtered_flagged.parquet, "
            "recompute the composite flags, and write "
            "output/overridden/abstracts_all_years_filtered_flagged_overridden.parquet, plus "
            "a copy of the overrides file and a report of what each override changed. "
            "Never modifies the input file."
        )
    )
    parser.add_argument(
        "overrides", help="Path to the overrides CSV (e.g. configs/flag_overrides.csv)"
    )
    parser.add_argument(
        "--output-dir", default="output", help="Root output directory (default: output)"
    )
    return parser.parse_args()


def override_flagged(output_dir: Path, overrides_path: Path) -> Path:
    in_path = compiled_flagged_path(output_dir)
    if not in_path.exists():
        raise FileNotFoundError(
            f"Missing {in_path} -- run 'uv run python src/agu_abstracts/scripts/flag.py "
            "configs/config_queries.yaml' first"
        )

    # 1. Read the flagged data, and the copy of the query config that flag.py saved next to
    #    it -- the exact groups and composites that made these flags.
    flagged = pd.read_parquet(in_path)
    config = load_query_config(compiled_flagged_config_path(output_dir))
    group_names = [group.name for group in config.query_groups]

    # 2. Read and check the overrides (raises on any problem).
    overrides = load_overrides(overrides_path, flagged, group_names)

    # 3. Apply them to the groups, then recompute every composite from the groups.
    result, report = apply_overrides(flagged, overrides)
    result = add_composite_flags(result, config.query_nesting)

    # 4. Write the new file, a copy of the overrides file, and the report, via temp files +
    #    atomic renames so a crash mid-write can't leave a good file half-written.
    out_path = overridden_path(output_dir)
    assert out_path != in_path, "overridden output path must never equal the source path"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_suffix(".parquet.tmp")
    result.to_parquet(tmp_path, index=False)
    overrides_copy = overridden_overrides_copy_path(output_dir)
    tmp_overrides_copy = overrides_copy.with_suffix(".csv.tmp")
    shutil.copy(overrides_path, tmp_overrides_copy)
    report_path = override_report_path(output_dir)
    tmp_report_path = report_path.with_suffix(".csv.tmp")
    report.to_csv(tmp_report_path, index=False)
    tmp_path.replace(out_path)
    tmp_overrides_copy.replace(overrides_copy)
    tmp_report_path.replace(report_path)

    # 5. Report what the overrides changed, per group and composite.
    logger.info(
        "%d overrides: %d changed a flag, %d agreed with the rules already -> %s",
        len(report),
        int(report["changed"].sum()),
        int((~report["changed"]).sum()),
        report_path,
    )
    for col in [c for c in result.columns if c.startswith("match_")]:
        added = int((result[col] & ~flagged[col]).sum())
        removed = int((~result[col] & flagged[col]).sum())
        if added or removed:
            logger.info(
                "  %s: %d -> %d (%d added, %d removed by hand)",
                col,
                int(flagged[col].sum()),
                int(result[col].sum()),
                added,
                removed,
            )
    logger.info("%d rows -> %s", len(result), out_path)
    return out_path


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    args = parse_args()
    override_flagged(Path(args.output_dir), Path(args.overrides))


if __name__ == "__main__":
    main()
