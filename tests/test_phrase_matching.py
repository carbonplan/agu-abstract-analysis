from agu_abstracts.phrase_matching import phrase_matches, phrase_matches_any


def test_case_insensitive():
    assert phrase_matches("SOLAR GEOENGINEERING is a topic", "solar geoengineering")


def test_hyphen_normalized():
    assert phrase_matches("solar-geoengineering research", "solar geoengineering")


def test_false_when_absent():
    assert not phrase_matches("ocean acidification", "solar geoengineering")


def test_does_not_match_short_acronym_inside_unrelated_word():
    # Regression: bare substring matching let "SAI" match inside "mosaic",
    # "usaid", "said", "sail", "saint" -- real false positives seen in a live
    # run against the 2024 dataset before word-boundary matching was added.
    for word in ["mosaic", "usaid", "said", "sail", "saint", "saildrone"]:
        assert not phrase_matches(f"A paper about {word} data", "SAI")


def test_matches_short_acronym_as_its_own_word():
    assert phrase_matches("We evaluate SAI deployment scenarios", "SAI")


# --- explicit boundary-character coverage, per the exact spec given for matcher.py:
# a space or a symbol (., /, (, etc.) must sit on both sides -- another letter
# or digit must not.


def test_boundary_period():
    assert phrase_matches("Deployment of SAI.", "SAI")
    assert phrase_matches("Uses SAI.Injection methods", "SAI")


def test_boundary_parentheses():
    assert phrase_matches("stratospheric aerosol injection (SAI)", "SAI")
    assert phrase_matches("(SAI) deployment", "SAI")


def test_boundary_slash():
    assert phrase_matches("SAI/SRM comparison", "SAI")
    assert phrase_matches("comparison of SRM/SAI", "SAI")


def test_boundary_start_and_end_of_string():
    assert phrase_matches("SAI", "SAI")
    assert phrase_matches("SAI deployment", "SAI")
    assert phrase_matches("deployment of SAI", "SAI")


def test_no_match_when_adjacent_to_a_letter():
    assert not phrase_matches("SAId this would work", "SAI")
    assert not phrase_matches("USAID funded this project", "SAI")


def test_no_match_when_adjacent_to_a_digit():
    assert not phrase_matches("SAI5 deployment variant", "SAI")
    assert not phrase_matches("The 5SAI scenario", "SAI")


def test_phrase_matches_any_true_if_any_term_matches():
    assert phrase_matches_any(
        "marine cloud brightening study", ["SAI", "marine cloud brightening"]
    )


def test_phrase_matches_any_false_if_none_match():
    assert not phrase_matches_any(
        "ocean acidification", ["SAI", "marine cloud brightening"]
    )


# --- inside a word nothing extra is allowed: "geoengineering" matches only
# "geoengineering", and the split forms are caught by listing "geo engineering",
# which matches both "geo engineering" and "geo-engineering" (spaces/hyphens
# between words).


def test_fused_word_matches_bare_form():
    assert phrase_matches("a paper on geoengineering schemes", "geoengineering")


def test_fused_word_does_not_match_hyphenated_or_split_variant():
    assert not phrase_matches("a paper on geo-engineering schemes", "geoengineering")
    assert not phrase_matches("geo engineering", "geoengineering")


def test_split_phrase_matches_hyphenated_and_spaced_variants():
    assert phrase_matches("a paper on geo-engineering schemes", "geo engineering")
    assert phrase_matches("a paper on geo engineering schemes", "geo engineering")
    assert not phrase_matches("a paper on geoengineering schemes", "geo engineering")


def test_short_term_does_not_match_hyphenated_unit():
    # "g-1" (as in "mg g-1") is not GeoMIP's G1 -- it used to match.
    assert not phrase_matches("uptake of 3 mg g-1 biomass", "g1")


def test_multiword_phrase_matches_fully_hyphenated_variant():
    assert phrase_matches("uses direct-air-capture technology", "direct air capture")


def test_no_substring_false_positive():
    assert not phrase_matches("a paper about mosaic data", "SAI")


def test_letters_separated_by_spaces_do_not_match():
    assert not phrase_matches("the S A I index", "SAI")
    assert not phrase_matches("iro n fertilization", "iron fertilization")
    assert not phrase_matches("a DAC C unit", "dacc")


def test_words_may_be_separated_by_spaces_hyphens_or_newlines():
    assert phrase_matches("ocean iron-fertilization", "ocean iron fertilization")
    assert phrase_matches("ocean  iron\nfertilization", "ocean iron fertilization")
    assert phrase_matches("ocean-based alkalinity", "ocean based alkalinity")
    assert phrase_matches("ocean based alkalinity", "ocean-based alkalinity")


def test_phrase_with_punctuation():
    assert phrase_matches(
        "carbon dioxide (CO2) removal", "carbon dioxide (co2) removal"
    )


# --- every kind of dash counts as a hyphen


def test_unicode_dashes_match_like_a_hyphen():
    for dash in ["‐", "‑", "–", "—", "−", "­"]:
        assert phrase_matches(f"a paper on geo{dash}engineering", "geo engineering")


def test_unicode_dashes_between_words_match_like_a_hyphen():
    assert phrase_matches("ocean iron–fertilization", "ocean iron fertilization")
    assert phrase_matches("direct‐air‐capture", "direct air capture")


def test_unicode_dash_in_the_phrase_itself():
    assert phrase_matches("ocean-based alkalinity", "ocean‐based alkalinity")


def test_dash_is_still_a_word_boundary():
    assert phrase_matches("SRM–SAI comparison", "SAI")
    assert not phrase_matches("the S–A I index", "SAI")


# --- subscript digits count as plain digits


def test_subscript_digits_match_plain_digits():
    assert phrase_matches("atmospheric CO₂ removal", "co2 removal")
    assert phrase_matches("atmospheric CO2 removal", "co₂ removal")
    assert phrase_matches("SO₂ injections", "so2 injections")


def test_subscript_digit_is_not_a_word_boundary():
    assert not phrase_matches("CO₂₃ data", "co2")


# --- plurals are opt-in, marked with "(s)" or "(es)" right after a word


def test_optional_ending_matches_both_forms():
    assert phrase_matches("climate intervention research", "climate intervention(s)")
    assert phrase_matches("climate interventions research", "climate intervention(s)")
    assert phrase_matches("new approaches", "approach(es)")
    assert phrase_matches("one approach", "approach(es)")


def test_unmarked_phrase_does_not_match_plural():
    assert not phrase_matches("climate interventions research", "climate intervention")


def test_optional_ending_is_only_that_ending():
    assert not phrase_matches("approachs", "approach(es)")
    assert not phrase_matches("climate interventionist", "climate intervention(s)")


def test_optional_ending_on_a_middle_word():
    assert phrase_matches(
        "negative emissions technology", "negative emission(s) technology"
    )
    assert phrase_matches(
        "negative emission technology", "negative emission(s) technology"
    )


def test_optional_ending_with_hyphenated_text():
    assert phrase_matches("glacier-interventions", "glacier intervention(s)")


def test_literal_parentheses_still_work():
    assert phrase_matches(
        "carbon dioxide (CO2) removal", "carbon dioxide (co2) removal"
    )
