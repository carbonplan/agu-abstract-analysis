import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .phrase_matching import OPTIONAL_ENDING, _phrase_words

# configs/config_queries.yaml (QueryConfig): query groups + query_nesting, used only by
# scripts/flag.py (matcher).


@dataclass
class QueryRule:
    """One entry in a query group. It counts as a match if `phrase` appears,
    AND at least one of `also_needs_any` appears (if any are given),
    AND none of `unless_any` appear.

    In config_queries.yaml, a plain phrase is a rule with no conditions:
        - enhanced rock weathering
        - phrase: enhanced weathering
          also_needs_any: [co2 removal, carbon dioxide removal]
          unless_any: [paleoclimate]
    """

    phrase: str
    also_needs_any: list[str] = field(default_factory=list)
    unless_any: list[str] = field(default_factory=list)


@dataclass
class QueryGroup:
    name: str
    rules: list[QueryRule]  # the group matches if ANY of its rules matches

    @property
    def group_flag(self) -> str:
        return f"match_{self.name}"


@dataclass
class QueryConfig:
    query_groups: list[QueryGroup]
    # Composite flags (e.g. all_srm: [sai, mcb, ...]) from the optional
    # query_nesting section.
    query_nesting: dict[str, list[str]] = field(default_factory=dict)


def _read_yaml(path: str | Path) -> dict:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")
    with open(path) as f:
        return yaml.safe_load(f) or {}


def load_query_config(path: str | Path) -> QueryConfig:
    raw = _read_yaml(path)
    _validate_queries(raw)

    query_groups = []
    for name, entries in raw["queries"].items():
        rules = []
        for entry in entries:
            if isinstance(entry, str):
                rules.append(QueryRule(phrase=entry))  # a plain phrase
            else:
                rules.append(
                    QueryRule(
                        phrase=entry["phrase"],
                        also_needs_any=entry.get("also_needs_any", []),
                        unless_any=entry.get("unless_any", []),
                    )
                )
        query_groups.append(QueryGroup(name=name, rules=rules))

    return QueryConfig(
        query_groups=query_groups,
        query_nesting=raw.get("query_nesting") or {},
    )


def _validate_queries(raw: dict) -> None:
    if "queries" not in raw or not raw["queries"]:
        raise ValueError("Config must have at least one query group under 'queries'")
    for name, entries in raw["queries"].items():
        if not re.match(r"^[a-z][a-z0-9_]*$", name):
            raise ValueError(
                f"Query group name {name!r} must be lowercase letters, digits, "
                "and underscores, starting with a letter"
            )
        if not entries or not isinstance(entries, list):
            raise ValueError(
                f"Query group {name!r} must be a list of at least one phrase"
            )
        for entry in entries:
            _validate_query_entry(name, entry)

    query_names = set(raw["queries"].keys())
    query_nesting = raw.get("query_nesting") or {}
    composite_names = set(query_nesting.keys())
    for composite_name, members in query_nesting.items():
        if not re.match(r"^[a-z][a-z0-9_]*$", composite_name):
            raise ValueError(
                f"query_nesting composite name {composite_name!r} must be lowercase "
                "letters, digits, and underscores, starting with a letter"
            )
        if composite_name in query_names:
            raise ValueError(
                f"query_nesting composite name {composite_name!r} collides with an "
                "existing query group name -- composites and groups must be named "
                "distinctly"
            )
        if not members:
            raise ValueError(
                f"query_nesting.{composite_name} must list at least one query group"
            )
        # A member may be a base query group OR another composite (so
        # composites can nest to any depth, e.g. all_cdr: [mcdr, ...] where
        # mcdr: [oif, oae, ...] is itself a composite) -- cycles are checked
        # separately below.
        unknown = [
            m for m in members if m not in query_names and m not in composite_names
        ]
        if unknown:
            raise ValueError(
                f"query_nesting.{composite_name} references unknown query group or "
                f"composite: {unknown}"
            )

    _check_no_composite_cycles(query_nesting)


def _validate_query_entry(group: str, entry) -> None:
    """An entry is a plain phrase, or a rule with a `phrase` and optional
    `also_needs_any` / `unless_any` lists of phrases. Anything else (a typo'd
    key, an empty list, a number) is an error, so a mistake can't silently
    change what gets flagged."""
    if isinstance(entry, str):
        if not entry.strip():
            raise ValueError(f"Query group {group!r} has an empty phrase")
        entry = {"phrase": entry}  # check it like a rule with no conditions
    if not isinstance(entry, dict):
        raise ValueError(
            f"Query group {group!r}: each entry must be a phrase or a rule with a "
            f"'phrase' key, got {entry!r}"
        )

    unknown_keys = set(entry) - {"phrase", "also_needs_any", "unless_any"}
    if unknown_keys:
        raise ValueError(
            f"Query group {group!r}: unknown key(s) {sorted(unknown_keys)} in {entry!r} "
            "-- allowed keys are phrase, also_needs_any, unless_any"
        )
    if not isinstance(entry.get("phrase"), str) or not entry["phrase"].strip():
        raise ValueError(f"Query group {group!r}: rule {entry!r} needs a 'phrase'")
    for key in ("also_needs_any", "unless_any"):
        if key not in entry:
            continue
        values = entry[key]
        if (
            not isinstance(values, list)
            or not values
            or not all(isinstance(v, str) and v.strip() for v in values)
        ):
            raise ValueError(
                f"Query group {group!r}: {key} for {entry['phrase']!r} must be a "
                "non-empty list of phrases"
            )

    # A phrase with no letters or digits (e.g. "-") would match almost any text.
    phrases = (
        [entry["phrase"]]
        + entry.get("also_needs_any", [])
        + entry.get("unless_any", [])
    )
    for phrase in phrases:
        if not re.search(r"[a-z0-9]", phrase.lower()):
            raise ValueError(
                f"Query group {group!r}: phrase {phrase!r} has no letters or digits"
            )
        # Parentheses right after a word must be an optional ending, "(s)" or "(es)"
        # (phrase_matching.OPTIONAL_ENDING); anything else there, or a marker standing on its
        # own ("intervention (s)"), is almost surely a typo. Literal parentheses that start a
        # word, like "(co2)" in "carbon dioxide (co2) removal", are fine.
        for word in _phrase_words(phrase):
            misplaced_marker = word in ("(s)", "(es)")
            glued_parens = "(" in word and not word.startswith("(")
            if misplaced_marker or (glued_parens and not OPTIONAL_ENDING.match(word)):
                raise ValueError(
                    f"Query group {group!r}: phrase {phrase!r} has a malformed optional "
                    f"ending in {word!r} -- write it right after the word, as (s) or (es), "
                    "e.g. intervention(s)"
                )


def _check_no_composite_cycles(query_nesting: dict[str, list[str]]) -> None:
    """A composite may reference another composite, but never itself, even
    transitively (e.g. a -> b -> a). Without this check, add_composite_flags()
    would just raise a generic 'could not be resolved' error with no
    indication of which composites are involved."""
    composite_names = set(query_nesting.keys())

    def visit(name: str, path: list[str]) -> None:
        if name in path:
            cycle = " -> ".join(path[path.index(name) :] + [name])
            raise ValueError(f"query_nesting has a cycle: {cycle}")
        if name not in composite_names:
            return
        for member in query_nesting[name]:
            visit(member, path + [name])

    for composite_name in composite_names:
        visit(composite_name, [])
