"""Filenames for the analysis workflow's files.

Each analysis script reads the previous step's file and writes its own, so the
names live here, in one place, so a filename can't drift between the script
that writes a file and the script(s) that read it.

The per-year raw files in output/raw/ (abstracts_<year>.parquet), collected from the
AGU Fall Meeting online program, are the starting point. Only scripts/compile.py reads
them.
"""

from __future__ import annotations

from pathlib import Path


def year_parquet_path(output_dir: Path, year: int) -> Path:
    """One year's raw abstracts, read by scripts/compile.py."""
    return output_dir / "raw" / f"abstracts_{year}.parquet"


def discover_years(output_dir: Path) -> list[int]:
    """Find years with an existing abstracts_<year>.parquet in output_dir/raw/.

    Skips any file whose stem after "abstracts_" isn't a bare year, rather than
    trusting a naive `abstracts_*.parquet` glob.
    """
    years = []
    for path in (output_dir / "raw").glob("abstracts_*.parquet"):
        stem = path.stem.removeprefix("abstracts_")
        if stem.isascii() and stem.isdigit():
            years.append(int(stem))
    return sorted(years)


def compiled_path(output_dir: Path) -> Path:
    """Written by scripts/compile.py, read by scripts/filter.py."""
    return output_dir / "compiled" / "abstracts_all_years.parquet"


def compiled_filtered_path(output_dir: Path) -> Path:
    """Written by scripts/filter.py, read by scripts/flag.py."""
    return output_dir / "filtered" / "abstracts_all_years_filtered.parquet"


def compiled_flagged_path(output_dir: Path) -> Path:
    """Written by scripts/flag.py, read by scripts/override.py and scripts/export.py."""
    return output_dir / "flagged" / "abstracts_all_years_filtered_flagged.parquet"


def compiled_flagged_config_path(output_dir: Path) -> Path:
    """Copy of the query config that made the flagged file, written next to it
    by scripts/flag.py, so the flags can always be traced back to their rules."""
    return output_dir / "flagged" / "config_queries.yaml"


def overridden_path(output_dir: Path) -> Path:
    """Written by scripts/override.py (the flagged file with the manual overrides applied),
    read by scripts/process_for_web.py, scripts/subset.py and scripts/export.py."""
    return (
        output_dir / "overridden" / "abstracts_all_years_filtered_flagged_overridden.parquet"
    )


def overridden_overrides_copy_path(output_dir: Path) -> Path:
    """Copy of the overrides file that made the overridden file, written next to it by
    scripts/override.py."""
    return output_dir / "overridden" / "flag_overrides.csv"


def override_report_path(output_dir: Path) -> Path:
    """Written by scripts/override.py: every override, what the rules had said, and whether
    the override changed it."""
    return output_dir / "overridden" / "override_report.csv"


def processed_for_web_path(output_dir: Path) -> Path:
    """Written by scripts/process_for_web.py (the overridden file prepared for the web:
    simplified sections, web flags, and unneeded columns dropped), read by scripts/export.py."""
    return (
        output_dir
        / "processed_for_web"
        / "agu_climate_engineering_abstracts.parquet"
    )


def processed_for_web_crosswalk_copy_path(output_dir: Path) -> Path:
    """Copy of the section crosswalk that made the processed-for-web file, written next to it
    by scripts/process_for_web.py."""
    return output_dir / "processed_for_web" / "section_crosswalk.csv"


def subset_to_flagged_path(output_dir: Path) -> Path:
    """Written by scripts/subset.py, read by scripts/export.py."""
    return (
        output_dir
        / "subset_to_flagged"
        / "abstracts_all_years_filtered_flagged_subset.parquet"
    )
