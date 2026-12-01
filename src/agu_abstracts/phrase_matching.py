from __future__ import annotations

import re
from functools import lru_cache

# Dash characters found in abstract text, all treated as a plain hyphen "-":
# soft hyphen, hyphen, non-breaking hyphen, figure dash, en dash, em dash,
# horizontal bar, minus sign. So "geo–engineering" (en dash) matches
# "geo engineering" just like "geo-engineering" does.
DASHES = "­‐‑‒–—―−"
# Subscript digits, turned into plain digits, so "CO₂" matches "co2".
SUBSCRIPT_DIGITS = "₀₁₂₃₄₅₆₇₈₉"
PREPARE_TABLE = str.maketrans(
    {dash: "-" for dash in DASHES}
    | {sub: str(digit) for digit, sub in enumerate(SUBSCRIPT_DIGITS)}
)


def prepare(text: str) -> str:
    """Lowercase, with every kind of dash turned into a plain hyphen and every
    subscript digit into a plain digit. Slow-ish (str.translate), so the
    flagging prepares each abstract once, not once per phrase."""
    return text.lower().translate(PREPARE_TABLE)


# An optional plural ending, marked in the config right after a word (plurals are opt-in per
# phrase rather than applied everywhere):
# "intervention(s)" matches "intervention" and "interventions", "approach(es)" matches "approach"
# and "approaches". Other parentheses are literal, e.g. "carbon dioxide (co2) removal".
OPTIONAL_ENDING = re.compile(r"^(.*[a-z])\((s|es)\)$")


@lru_cache(maxsize=None)
def _phrase_words(term: str) -> list[str]:
    """The phrase's words: split on spaces and hyphens, after prepare(). A word may still carry
    an optional-ending marker, e.g. "intervention(s)"."""
    return [w for w in re.split(r"[\s-]+", prepare(term)) if w]


def _word_pattern(word: str) -> str:
    """Regex for one word: literal, plus its optional ending if it has a "(s)"/"(es)" marker."""
    marked = OPTIONAL_ENDING.match(word)
    if marked:
        stem, ending = marked.groups()
        return re.escape(stem) + f"(?:{ending})?"
    return re.escape(word)


def _word_without_marker(word: str) -> str:
    marked = OPTIONAL_ENDING.match(word)
    return marked.group(1) if marked else word


@lru_cache(maxsize=None)
def _word_boundary_pattern(term: str) -> re.Pattern:
    """The regex for finding `term` as a whole phrase in prepare()d text.

    - Word boundaries: the character just before and after the phrase must NOT
      be a letter or digit. Without this, "SAI" matches inside "mosaic",
      "usaid", "said", "sail", "saint" -- a real false-positive flood found in
      a live run against the 2024 dataset.
    - Between the phrase's words: any run of spaces and/or hyphens, so "direct
      air capture" also matches "direct-air-capture", and "geo engineering"
      matches both "geo engineering" and "geo-engineering".
    - Inside a word: nothing extra. "geoengineering" matches only
      "geoengineering"; list "geo engineering" too to catch the split forms.
      (Allowing an optional hyphen between every pair of letters was tried and
      dropped: it was hard to reason about and let "g1" match the unit "g-1".)
    - Plurals: only where marked, e.g. "intervention(s)" (see OPTIONAL_ENDING).

    Cached: the same few hundred phrases are checked against every abstract."""
    words = [_word_pattern(w) for w in _phrase_words(term)]
    return re.compile(r"(?<![a-z0-9])" + r"[\s-]+".join(words) + r"(?![a-z0-9])")


def contains_phrase(prepared_text: str, term: str) -> bool:
    """True if `term` appears as a whole phrase in text that has already been
    through prepare().

    First a quick plain-text check that the phrase's longest word appears at
    all -- it must, for the phrase to match -- and only then the (much slower)
    regex. Almost every abstract fails the quick check."""
    longest_word = max((_word_without_marker(w) for w in _phrase_words(term)), key=len)
    if longest_word not in prepared_text:
        return False
    return bool(_word_boundary_pattern(term).search(prepared_text))


def phrase_matches(text: str, term: str) -> bool:
    """True if `term` appears in `text` as a whole phrase: case-insensitive,
    hyphen-tolerant between words, and not embedded inside another word."""
    return contains_phrase(prepare(text), term)


def phrase_matches_any(text: str, terms: list[str]) -> bool:
    prepared_text = prepare(text)
    return any(contains_phrase(prepared_text, term) for term in terms)
