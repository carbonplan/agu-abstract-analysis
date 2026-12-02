import pandas as pd
import pytest

from agu_abstracts.config import QueryConfig, QueryGroup, QueryRule
from agu_abstracts.matcher import add_composite_flags, flag_abstracts, rule_matches
from agu_abstracts.phrase_matching import prepare


def make_config(query_groups) -> QueryConfig:
    return QueryConfig(query_groups=query_groups)


def test_flag_abstracts_adds_only_group_columns(make_abstract_record):
    df = pd.DataFrame(
        [
            make_abstract_record(
                abstract_id="1",
                title="Solar geoengineering study",
                abstract_text="We study SAI deployment.",
            )
        ]
    )
    config = make_config(
        [
            QueryGroup(
                name="solar_geo",
                rules=[QueryRule("solar geoengineering"), QueryRule("SAI")],
            )
        ]
    )

    result = flag_abstracts(df, config)

    assert "match_solar_geo" in result.columns
    assert result["match_solar_geo"].iloc[0]
    # No per-phrase columns -- flags are group-only now.
    assert "match_solar_geoengineering" not in result.columns
    assert "match_sai" not in result.columns


def test_flag_abstracts_group_flag_true_if_any_phrase_matches(make_abstract_record):
    df = pd.DataFrame(
        [
            make_abstract_record(
                abstract_id="1",
                title="SAI only",
                abstract_text="This mentions SAI but not the other phrase.",
            ),
            make_abstract_record(
                abstract_id="2",
                title="Neither phrase",
                abstract_text="Unrelated content.",
            ),
        ]
    )
    config = make_config(
        [
            QueryGroup(
                name="solar_geo",
                rules=[QueryRule("solar geoengineering"), QueryRule("SAI")],
            )
        ]
    )

    result = flag_abstracts(df, config)

    # OR logic: matching just one of the group's phrases is enough to set the
    # group flag; matching none leaves it False.
    assert list(result["match_solar_geo"]) == [True, False]


def test_flag_abstracts_false_when_no_phrase_matches(make_abstract_record):
    df = pd.DataFrame(
        [
            make_abstract_record(
                abstract_id="1",
                title="Ocean acidification",
                abstract_text="Unrelated content.",
            )
        ]
    )
    config = make_config(
        [
            QueryGroup(
                name="solar_geo",
                rules=[QueryRule("solar geoengineering"), QueryRule("SAI")],
            )
        ]
    )

    result = flag_abstracts(df, config)

    assert not result["match_solar_geo"].iloc[0]


def test_flag_abstracts_searches_title_and_abstract_text_only(make_abstract_record):
    df = pd.DataFrame(
        [
            make_abstract_record(
                abstract_id="1",
                title="Unrelated title",
                abstract_text="Unrelated body.",
                session_name="Solar Geoengineering Session",
                authors_affiliations_raw="<b>SAI Institute</b>, Somewhere",
            )
        ]
    )
    config = make_config(
        [
            QueryGroup(
                name="solar_geo",
                rules=[QueryRule("solar geoengineering"), QueryRule("SAI")],
            )
        ]
    )

    result = flag_abstracts(df, config)

    # session_name/authors_affiliations_raw must not be searched, per the
    # documented QUERY MATCHING RULES.
    assert not result["match_solar_geo"].iloc[0]


def test_flag_abstracts_handles_multiple_groups_independently(make_abstract_record):
    df = pd.DataFrame(
        [
            make_abstract_record(
                abstract_id="1",
                title="Enhanced rock weathering study",
                abstract_text="We study ERW deployment.",
            )
        ]
    )
    config = make_config(
        [
            QueryGroup(name="solar_geo", rules=[QueryRule("solar geoengineering")]),
            QueryGroup(
                name="enhanced_rock_weathering",
                rules=[QueryRule("enhanced rock weathering")],
            ),
        ]
    )

    result = flag_abstracts(df, config)

    assert not result["match_solar_geo"].iloc[0]
    assert result["match_enhanced_rock_weathering"].iloc[0]


# --- rules with also_needs_any / unless_any ---

WEATHERING_RULE = QueryRule(
    "enhanced weathering",
    also_needs_any=["co2 removal", "carbon dioxide removal"],
    unless_any=["paleoclimate"],
)


def test_rule_matches_plain_phrase():
    assert rule_matches(
        prepare("enhanced weathering of basalt"), QueryRule("enhanced weathering")
    )
    assert not rule_matches(
        prepare("ocean acidification"), QueryRule("enhanced weathering")
    )


def test_rule_needs_one_of_also_needs_any():
    assert rule_matches(prepare("enhanced weathering for CO2 removal"), WEATHERING_RULE)
    assert rule_matches(
        prepare("enhanced weathering for carbon dioxide removal"), WEATHERING_RULE
    )
    assert not rule_matches(prepare("enhanced weathering of basalt"), WEATHERING_RULE)


def test_rule_rejected_by_unless_any():
    assert not rule_matches(
        prepare("paleoclimate evidence of enhanced weathering and co2 removal"),
        WEATHERING_RULE,
    )


def test_rule_conditions_alone_never_match():
    # The context words without the rule's phrase aren't a match.
    assert not rule_matches(
        prepare("co2 removal by direct air capture"), WEATHERING_RULE
    )


def test_group_matches_if_any_rule_matches(make_abstract_record):
    df = pd.DataFrame(
        [
            make_abstract_record(
                abstract_id="1", abstract_text="enhanced rock weathering"
            ),
            make_abstract_record(
                abstract_id="2", abstract_text="enhanced weathering for co2 removal"
            ),
            make_abstract_record(
                abstract_id="3",
                abstract_text="enhanced weathering in the paleoclimate record",
            ),
        ]
    )
    config = make_config(
        [
            QueryGroup(
                name="erw",
                rules=[QueryRule("enhanced rock weathering"), WEATHERING_RULE],
            )
        ]
    )

    result = flag_abstracts(df, config)

    assert list(result["match_erw"]) == [True, True, False]


def test_rule_conditions_can_be_in_title_or_abstract(make_abstract_record):
    df = pd.DataFrame(
        [
            make_abstract_record(
                title="Carbon dioxide removal field trial",
                abstract_text="We measure enhanced weathering rates.",
            )
        ]
    )
    config = make_config([QueryGroup(name="erw", rules=[WEATHERING_RULE])])

    assert flag_abstracts(df, config)["match_erw"].iloc[0]


# --- add_composite_flags ---


def test_add_composite_flags_ors_present_member_columns():
    df = pd.DataFrame(
        {
            "match_sai": [True, False, False],
            "match_mcb": [False, False, False],
            "match_erw": [False, True, False],
        }
    )

    result = add_composite_flags(
        df, query_nesting={"all_geo": ["sai", "mcb"], "all_cdr": ["erw"]}
    )

    assert list(result["match_all_geo"]) == [True, False, False]
    assert list(result["match_all_cdr"]) == [False, True, False]


def test_add_composite_flags_raises_if_a_member_column_is_missing():
    # "mcb" isn't a column in this df -- load_query_config() would never produce a
    # query_nesting referencing a group that isn't in query_groups, so a
    # mismatch here means df wasn't flagged with a matching config.
    df = pd.DataFrame({"match_sai": [True, False]})

    with pytest.raises(ValueError, match="match_mcb"):
        add_composite_flags(df, query_nesting={"all_geo": ["sai", "mcb"]})


def test_add_composite_flags_raises_if_no_members_present():
    df = pd.DataFrame({"match_sai": [True]})

    with pytest.raises(ValueError, match="match_erw"):
        add_composite_flags(df, query_nesting={"all_cdr": ["erw", "mcdr"]})


def test_add_composite_flags_empty_query_nesting_adds_nothing():
    df = pd.DataFrame({"match_sai": [True]})

    result = add_composite_flags(df, query_nesting={})

    assert list(result.columns) == ["match_sai"]


def test_add_composite_flags_resolves_nested_composite_in_reverse_yaml_order():
    # Same as above, but the composite-of-a-composite is listed FIRST in the
    # dict, to prove resolution order doesn't depend on dict iteration order.
    df = pd.DataFrame({"match_oif": [False, True], "match_oae": [True, False]})

    result = add_composite_flags(
        df,
        query_nesting={
            "all_cdr": ["mcdr"],
            "mcdr": ["oif", "oae"],
        },
    )

    assert list(result["match_mcdr"]) == [True, True]
    assert list(result["match_all_cdr"]) == [True, True]


def test_add_composite_flags_three_levels_deep():
    df = pd.DataFrame({"match_oif": [True, False]})

    result = add_composite_flags(
        df,
        query_nesting={
            "mcdr": ["oif"],
            "all_cdr": ["mcdr"],
            "everything": ["all_cdr"],
        },
    )

    assert list(result["match_everything"]) == [True, False]


def test_add_composite_flags_raises_on_cycle():
    df = pd.DataFrame({"match_sai": [True]})

    with pytest.raises(ValueError, match="cycle"):
        add_composite_flags(df, query_nesting={"a": ["b"], "b": ["a"]})


def test_add_composite_flags_integrates_with_flag_abstracts_and_config_query_nesting(
    make_abstract_record,
):
    # End-to-end: query_nesting comes from the same config passed to
    # flag_abstracts(), rather than a hardcoded module-level constant.
    df = pd.DataFrame(
        [
            make_abstract_record(
                abstract_id="1",
                title="Marine cloud brightening study",
                abstract_text="MCB deployment.",
            ),
            make_abstract_record(
                abstract_id="2",
                title="Direct air capture study",
                abstract_text="DAC deployment.",
            ),
            make_abstract_record(
                abstract_id="3", title="Unrelated", abstract_text="Unrelated."
            ),
        ]
    )
    config = make_config(
        [
            QueryGroup(
                name="sai", rules=[QueryRule("stratospheric aerosol injection")]
            ),
            QueryGroup(name="mcb", rules=[QueryRule("marine cloud brightening")]),
            QueryGroup(name="dac", rules=[QueryRule("direct air capture")]),
        ]
    )
    config.query_nesting = {"all_geo": ["sai", "mcb"], "all_cdr": ["dac"]}

    result = add_composite_flags(flag_abstracts(df, config), config.query_nesting)

    assert list(result["match_all_geo"]) == [True, False, False]
    assert list(result["match_all_cdr"]) == [False, True, False]
