<p align="left">
<a href='https://carbonplan.org'>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://carbonplan-assets.s3.amazonaws.com/monogram/light-small.png">
  <img alt="CarbonPlan monogram." height="48" src="https://carbonplan-assets.s3.amazonaws.com/monogram/dark-small.png">
</picture>
</a>
</p>

# AGU Abstract Analysis

This repository categorizes AGU Fall Meeting abstracts (2014–2026) by topic, generating the data used in an abstract [explorer tool](https://carbonplan.org/research/agu-abstracts) and a blog post about [Trends in CDR and SRM research at AGU](https://carbonplan.org/blog/agu-abstract-trends). We focused on identifying which abstracts mention carbon dioxide removal (CDR), solar radiation modification (SRM), and other forms of climate engineering, in order to track how these research areas changed. This codebase can also be modified to categorize other topics. For this analysis, we focused on novel CDR approaches because we were especially interested in comparing trends in novel CDR and SRM, since they are both new climate engineering technologies that are often compared to each other. We started with specific search terms (e.g. “enhanced rock weathering” and “solar geoengineering”), and then manually spot checked the results. For example, we removed several abstracts that used the term “CO₂ removal” to describe natural processes without any anthropogenic intervention, and we added some abstracts that were in marine cloud brightening sessions but that did not include the term “marine cloud brightening” themselves.

This analysis is inyrnfrf to track big-picture trends in topics, and we’ve iterated on the flags enough that we think the general trends we observe are robust. However, we expect some false negatives and false positives to persist for individual abstracts. We also recognize that classifying abstracts is subjective. For example, geological CO₂ storage could reasonably be classified as CDR or as a separate technology. On the one hand, geological CO₂ storage is a required component of some CDR approaches, like direct air capture. On the other hand, CO₂ storage alone isn’t CDR, to date most geologically stored CO₂ is [from industrial sources](https://www.imperial.ac.uk/news/articles/engineering/earth-science/2026/global-underground-co-storage-hits-record-436-million-tonnes-as-london-register-expands-reach/), and much of that body of research mentions CO₂ storage alongside enhanced oil recovery. For these reasons, we didn't flag CO₂ storage abstracts as CDR unless they explicitly mentioned CDR.

We analyzed abstracts data from AGU annual meetings from 2014 to 2026, accessed on October 14, 2026. Few 2026 abstracts had been withdrawn as of early October 2026, so we recommend including withdrawn abstracts when comparing the number of abstracts across years. The output of our analysis as available at `s3://carbonplan-data/agu-abstracts/agu_climate_engineering_abstracts.parquet`, and can be explored using this [simple tool](https://carbonplan.org/research/agu-abstracts).

We used Claude Code to develop portions of this repository and take responsibility for any errors.

## Defining search queries

The logic for flagging different topics is encoded in `configs/config_queries.yaml`, which we developed through manual iteration and iteration with Claude Code. After abstracts are categorized using that logic, `configs/flag_overrides.csv` provides a list of flags to override.

- `configs/config_queries.yaml`: query groups (`queries`) plus optional composite groups (`query_nesting`) that combine several groups into one flag. Each query group is a list of rules. A rule is a plain phrase, or a phrase with conditions:

  ```yaml
  erw:
    - enhanced rock weathering                  # counts whenever it appears
    - phrase: enhanced weathering
      also_needs_any: [co2 removal, carbon dioxide removal]   # and at least one of these
      unless_any: [paleoclimate, glacial]                     # and none of these
    - basalt amendment(s)                       # (s) or (es) right after a word: that ending is optional
  ```

  Matching ignores case and allows spaces or hyphens between words, but a phrase never matches its plural unless the plural is marked like this.
- `configs/flag_overrides.csv`: flags set by hand after manual review, which replace what the rules said, for both false positives and false negatives. One row per abstract and query group:

  ```
  abstract_id,year,group,flag,title,reason,date
  123,2019,general_cdr_all,false,Carbonate formation on Mars,"planetary, not CDR",2026-10-26
  ```

  `group` is a query group (composites are recomputed from the groups), `flag` is true or false, and `title` is the start of the abstract's title, checked so a mistyped ID can't change the wrong abstract. Other columns are notes.
- `configs/section_crosswalk.csv`: which category each AGU section code (`program_code`, e.g. `A`, `GC`, `EP`) becomes in the web version of the data. One row per code:

  ```
  program_code_original,program_code_category,program_title_category
  A,A,
  EP,OTHER,Other
  PA,SY,SCIENCE AND SOCIETY (combined with PUBLIC AFFAIRS pre-2020)
  ```

  `process_for_web.py` keeps the original code in `program_code_original` and adds the category as `program_code_category`.

  The web file is not just the overridden file with simpler sections. `process_for_web.py` also replaces each general group with a flag that is true only when no more specific flag is (`match_general_srm`, `match_other_or_general_mcdr`, `match_general_cdr`; see `src/agu_abstracts/flag_postprocessing.py`), recomputes `match_all_climate_engineering` without general climate-engineering wording, and drops columns the web version doesn't need, including `program_code` and the abstract text.

## CDR and SRM topic definitions

We flag the following climate engineering topics (as documented in detail in `configs/config_queries.yaml`):

#### CDR

| Explorer tool topic | Flag in dataset | Includes |
|---|---|---|
| `ERW` | <code>match_<wbr>erw</code> | Enhanced rock weathering on land. Coastal enhanced weathering is counted as ocean alkalinity enhancement instead. |
| `OIF` | <code>match_<wbr>oif</code> | Ocean iron fertilization. |
| `OAE` | <code>match_<wbr>oae</code> | Ocean alkalinity enhancement, including coastal enhanced weathering and river alkalinity enhancement. |
| `OTHER MCDR` | <code>match_<wbr>other_<wbr>or_<wbr>general_<wbr>mcdr</code> | Other marine CDR approaches: direct ocean capture, marine biomass sinking, artificial upwelling for carbon removal, non-iron macronutrient fertilization, and seaweed (macroalgae) cultivation and sinking. This flag also captures references to marine CDR in general, when neither OAE nor OIF is flagged. |
| `BICRS` | <code>match_<wbr>bicrs</code> | Biomass carbon removal and storage (BiCRS), including bioenergy with carbon capture and storage (BECCS). |
| `BIOCHAR` | <code>match_<wbr>biochar</code> | Biochar for carbon removal. General abstracts about use of biochar for other purposes (e.g. only as a soil amendment or for contaminant remediation) are generally not included. |
| `DAC` | <code>match_<wbr>dac</code> | Direct air capture with storage (DACCS). |
| `OTHER CDR` | <code>match_<wbr>cdr_<wbr>other</code> | Other CDR approaches, including wood vaults and mineralization of atmospheric CO₂ (e.g. in mine tailings). |
| `GENERAL CDR` | <code>match_<wbr>general_<wbr>cdr</code> | CDR in general (e.g. "carbon dioxide removal", "negative emissions"), when no specific CDR approach above is flagged. Abstracts only about nature-based CDR (e.g. afforestation and reforestation) are not included. |

#### SRM

| Explorer tool topic | Flag in dataset | Includes |
|---|---|---|
| `SAI` | <code>match_<wbr>sai</code> | Stratospheric aerosol injection. |
| `MCB` | <code>match_<wbr>mcb</code> | Marine cloud brightening. |
| `CLOUD THINNING` | <code>match_<wbr>other_<wbr>cloud_<wbr>mods</code> | Other cloud modification for cooling: cirrus cloud thinning or seeding, and mixed-phase cloud thinning. |
| `OTHER SRM` | <code>match_<wbr>other_<wbr>srm</code> | Other SRM approaches: space sunshades and mirrors, sea-ice albedo enhancement, and surface albedo modification. |
| `GENERAL SRM` | <code>match_<wbr>general_<wbr>srm</code> | SRM in general (e.g. "solar radiation modification", "solar geoengineering"), when none of the SRM flags above is flagged. |

#### Other Earth system engineering topics

| Explorer tool topic | Flag in dataset | Includes |
|---|---|---|
| `WEATHER MODIFICATION` | <code>match_<wbr>weather_<wbr>modification</code> | Weather modification. |
| `ICE MODIFICATION` | <code>match_<wbr>cryosphere_<wbr>modification</code> | Glacier and sea-ice interventions: glacier interventions (e.g. seabed curtains, artificial sills, subglacial water extraction), sea-ice thickening and management and sea-ice albedo enhancement (which also counts under `match_other_srm`). |
| `METHANE REMOVAL` | <code>match_<wbr>methane_<wbr>removal</code> | Atmospheric methane removal. |

## How to run the analysis

The analysis starts from one file per meeting year in `output/raw/` (`abstracts_<year>.parquet`). [example_data/](example_data/README.md) has a one-row example of each step's file, showing its columns and format.

To run the analysis, run these steps in order. Each one reads an earlier step's output and writes a new file, never modifying its input.

```bash
uv run python src/agu_abstracts/scripts/compile.py                               # output/raw/ -> output/compiled/
uv run python src/agu_abstracts/scripts/filter.py                                # drop entries with no abstract text -> output/filtered/
uv run python src/agu_abstracts/scripts/flag.py configs/config_queries.yaml      # add match_<group> columns -> output/flagged/ (+ a copy of the config)
uv run python src/agu_abstracts/scripts/override.py configs/flag_overrides.csv   # apply manual overrides -> output/overridden/ (+ a report)
uv run python src/agu_abstracts/scripts/process_for_web.py configs/section_crosswalk.csv   # web version: simplified sections, web flags -> output/processed_for_web/
uv run python src/agu_abstracts/scripts/subset.py                                # keep only flagged rows -> output/subset_to_flagged/
```

## License

Code is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

> [!IMPORTANT]
> Data associated with this repository are subject to additional [terms of data access](TERMS_OF_DATA_ACCESS).

## About Us

CarbonPlan is a nonprofit organization that uses data and science for climate action. We aim to improve the transparency and scientific integrity of climate solutions through open data and tools. Find out more at [carbonplan.org](https://carbonplan.org/) or get in touch by [opening an issue](https://github.com/carbonplan/agu-abstract-analysis/issues/new) or [sending us an email](mailto:hello@carbonplan.org).
