from __future__ import annotations

import pandas as pd

from .config import QueryConfig, QueryRule
from .phrase_matching import contains_phrase, prepare


def flag_abstracts(df: pd.DataFrame, config: QueryConfig) -> pd.DataFrame:
    """Add one match_<group> boolean column per config.query_groups to a copy
    of df, one row per abstract. Purely additive: no rows are dropped or
    reordered. Individual phrases are matched internally to decide the group
    flag, but no per-phrase column is written to the output.

    Rules:
    - Search fields: title + abstract_text only (not authors or session name).
    - A group's flag is True if ANY of its rules matches (rule_matches()).
    - Phrases match as whole phrases -- case-insensitive, hyphen-tolerant, and
      not embedded inside another word (phrase_matching.py).
    - No stemming: a phrase must appear verbatim (after normalization). Plurals
      only where the config marks them, e.g. "intervention(s)".
    """
    result = df.copy()
    # Prepared (lowercased etc.) once per abstract, not once per phrase -- this
    # used to be most of the run time.
    text = (df["title"].fillna("") + " " + df["abstract_text"].fillna("")).map(prepare)

    for group in config.query_groups:
        matches_per_rule = [
            text.apply(lambda t, r=rule: rule_matches(t, r)) for rule in group.rules
        ]
        result[group.group_flag] = (
            pd.concat(matches_per_rule, axis=1).any(axis=1)
            if matches_per_rule
            else pd.Series(False, index=df.index)
        )

    return result


def rule_matches(prepared_text: str, rule: QueryRule) -> bool:
    """True if the rule's phrase appears in the text, AND at least one of its
    also_needs_any phrases appears (if it has any), AND none of its unless_any
    phrases appear. The text must already be through phrase_matching.prepare()."""
    if not contains_phrase(prepared_text, rule.phrase):
        return False
    if rule.also_needs_any and not any(
        contains_phrase(prepared_text, term) for term in rule.also_needs_any
    ):
        return False
    if any(contains_phrase(prepared_text, term) for term in rule.unless_any):
        return False
    return True


def add_composite_flags(
    df: pd.DataFrame, query_nesting: dict[str, list[str]]
) -> pd.DataFrame:
    """Add one match_<composite> column per config_queries.yaml's query_nesting section,
    each ORing together the match_<group> columns of its member groups (e.g.
    query_nesting.all_srm: [sai, mcb, ...] -> match_all_srm).

    A member may itself be another composite (query_nesting can nest to any
    depth, e.g. all_cdr: [mcdr, ...] where mcdr: [oif, oae, ...] is itself a
    composite) -- composites are resolved in dependency order (a composite's
    own match_<composite> column is only computed once every member, base
    group or composite, is already available), so nesting order in the YAML
    doesn't matter. load_query_config()'s validation already guarantees every
    query_nesting member names a real query group or composite and that there
    are no cycles, so within a single resolution pass a composite that can
    never become computable means df wasn't flagged with a config matching
    this query_nesting -- that's a caller bug, so this raises rather than
    silently treating it as no-match."""
    result = df.copy()
    remaining = dict(query_nesting)

    while remaining:
        composite_names_pending = set(remaining)
        ready = [
            name
            for name, members in remaining.items()
            if composite_names_pending.isdisjoint(members)
        ]
        if not ready:
            raise ValueError(
                "query_nesting could not be resolved -- composite(s) "
                f"{sorted(remaining)} depend on each other in a cycle"
            )
        for composite_name in ready:
            member_cols = [f"match_{name}" for name in remaining[composite_name]]
            missing = [c for c in member_cols if c not in result.columns]
            if missing:
                raise ValueError(
                    f"Cannot compute match_{composite_name}: missing column(s) "
                    f"{missing} -- was df flagged with a config matching this "
                    "query_nesting?"
                )
            result[f"match_{composite_name}"] = result[member_cols].any(axis=1)
            del remaining[composite_name]

    return result
