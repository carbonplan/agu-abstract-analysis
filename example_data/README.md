# Example data
This folder shows examples of how the data is structured, using one made-up abstract (filler title, text, authors and IDs). The folders and file names match how data will be structured in `output/` when running this workflow. Each `.parquet` file has a `.csv` copy with the same row.

The example abstract mentions stratospheric aerosol injection, so `match_sai`, `match_all_srm`
and `match_all_climate_engineering` are true and every other flag is false.

| File | Description |
|---|---|
| `raw/abstracts_2024.parquet` | Raw AGU abstract data as input. One year's abstracts, one row per program entry. |
| `compiled/abstracts_all_years.parquet` | Every year's raw file combined. Written by `compile.py` |
| `filtered/abstracts_all_years_filtered.parquet` |  Only rows with abstract text. Written by `filter.py` |
| `flagged/abstracts_all_years_filtered_flagged.parquet` | Adds a true/false `match_<group>` column for every query group, and one for every combined group in `query_nesting` (`configs/config_queries.yaml`). Written by `flag.py` |
| `overridden/abstracts_all_years_filtered_flagged_overridden.parquet` |  The flags after the manual overrides in `configs/flag_overrides.csv` (none apply to this example). Written by `override.py`. |
| `processed_for_web/agu_climate_engineering_abstracts.parquet` |  Simplified version of data, grouping some AGU sections together, and using flags that group some topics for simpler visualizations. Written by `process_for_web.py` |
| `subset_to_flagged/abstracts_all_years_filtered_flagged_subset.parquet` | Subset of dataset, only including rows with at least one flag. Written by `subset.py` |
