import pytest
import yaml
from agu_abstracts.config import (
    QueryRule,
    load_query_config,
)


VALID_QUERIES = {
    "queries": {
        "solar_geo": ["solar geoengineering", "marine cloud brightening"],
        "enhanced_rock_weathering": ["enhanced rock weathering"],
    },
}


def write_yaml(tmp_path, data, name):
    p = tmp_path / name
    p.write_text(yaml.dump(data))
    return p


@pytest.fixture
def queries_file(tmp_path):
    return write_yaml(tmp_path, VALID_QUERIES, "config_queries.yaml")


def test_query_groups_parsed(queries_file):
    cfg = load_query_config(queries_file)
    assert len(cfg.query_groups) == 2
    names = [g.name for g in cfg.query_groups]
    assert "solar_geo" in names
    assert "enhanced_rock_weathering" in names


def test_query_nesting_parsed(tmp_path):
    with_nesting = {
        **VALID_QUERIES,
        "query_nesting": {"climate_action": ["solar_geo", "enhanced_rock_weathering"]},
    }
    p = write_yaml(tmp_path, with_nesting, "config_queries.yaml")

    cfg = load_query_config(p)

    assert cfg.query_nesting == {
        "climate_action": ["solar_geo", "enhanced_rock_weathering"]
    }


def test_query_nesting_invalid_composite_name_raises(tmp_path):
    bad = {**VALID_QUERIES, "query_nesting": {"Climate Action": ["solar_geo"]}}
    p = write_yaml(tmp_path, bad, "config_queries.yaml")
    with pytest.raises(ValueError, match="lowercase"):
        load_query_config(p)


def test_query_nesting_name_colliding_with_group_raises(tmp_path):
    bad = {
        **VALID_QUERIES,
        "query_nesting": {"solar_geo": ["enhanced_rock_weathering"]},
    }
    p = write_yaml(tmp_path, bad, "config_queries.yaml")
    with pytest.raises(ValueError, match="collides"):
        load_query_config(p)


def test_query_nesting_empty_members_raises(tmp_path):
    bad = {**VALID_QUERIES, "query_nesting": {"climate_action": []}}
    p = write_yaml(tmp_path, bad, "config_queries.yaml")
    with pytest.raises(ValueError, match="at least one query group"):
        load_query_config(p)


def test_query_nesting_unknown_member_raises(tmp_path):
    bad = {**VALID_QUERIES, "query_nesting": {"climate_action": ["not_a_real_group"]}}
    p = write_yaml(tmp_path, bad, "config_queries.yaml")
    with pytest.raises(ValueError, match="unknown query group"):
        load_query_config(p)


def test_query_nesting_composite_can_reference_another_composite(tmp_path):
    # all_topics -> climate_action (a composite) -> solar_geo, enhanced_rock_weathering
    # (base groups). Nesting to any depth is allowed as long as there's no cycle.
    nested = {
        **VALID_QUERIES,
        "query_nesting": {
            "climate_action": ["solar_geo", "enhanced_rock_weathering"],
            "all_topics": ["climate_action"],
        },
    }
    p = write_yaml(tmp_path, nested, "config_queries.yaml")

    cfg = load_query_config(p)

    assert cfg.query_nesting["all_topics"] == ["climate_action"]


def test_query_nesting_direct_self_reference_raises(tmp_path):
    bad = {**VALID_QUERIES, "query_nesting": {"climate_action": ["climate_action"]}}
    p = write_yaml(tmp_path, bad, "config_queries.yaml")
    with pytest.raises(ValueError, match="cycle"):
        load_query_config(p)


def test_query_nesting_transitive_cycle_raises(tmp_path):
    # a -> b -> a
    bad = {
        **VALID_QUERIES,
        "query_nesting": {"a": ["b", "solar_geo"], "b": ["a"]},
    }
    p = write_yaml(tmp_path, bad, "config_queries.yaml")
    with pytest.raises(ValueError, match="cycle"):
        load_query_config(p)


def test_missing_file_raises():
    with pytest.raises(FileNotFoundError):
        load_query_config("nonexistent.yaml")


def test_empty_queries_raises(tmp_path):
    bad = {**VALID_QUERIES, "queries": {}}
    p = write_yaml(tmp_path, bad, "config_queries.yaml")
    with pytest.raises(ValueError, match="at least one query group"):
        load_query_config(p)


def test_invalid_group_name_raises(tmp_path):
    bad = {**VALID_QUERIES, "queries": {"Solar Geo": ["solar geoengineering"]}}
    p = write_yaml(tmp_path, bad, "config_queries.yaml")
    with pytest.raises(ValueError, match="lowercase"):
        load_query_config(p)


# --- rules: a plain phrase, or phrase + also_needs_any / unless_any ---


def test_plain_phrase_becomes_rule_without_conditions(queries_file):
    cfg = load_query_config(queries_file)
    erw = next(g for g in cfg.query_groups if g.name == "enhanced_rock_weathering")
    assert erw.rules == [QueryRule("enhanced rock weathering")]


def test_rule_with_conditions_parsed(tmp_path):
    rule = {
        "phrase": "enhanced weathering",
        "also_needs_any": ["co2 removal"],
        "unless_any": ["paleoclimate", "glacial"],
    }
    p = write_yaml(
        tmp_path, {"queries": {"erw": ["enhanced rock weathering", rule]}}, "q.yaml"
    )
    erw = load_query_config(p).query_groups[0]
    assert erw.rules == [
        QueryRule("enhanced rock weathering"),
        QueryRule(
            "enhanced weathering",
            also_needs_any=["co2 removal"],
            unless_any=["paleoclimate", "glacial"],
        ),
    ]


@pytest.mark.parametrize(
    "bad_entry, message",
    [
        ({"phrase": "x", "unles_any": ["y"]}, "unknown key"),  # typo'd key
        ({"also_needs_any": ["y"]}, "needs a 'phrase'"),
        ({"phrase": "x", "unless_any": []}, "non-empty list"),
        ({"phrase": "x", "also_needs_any": "y"}, "non-empty list"),  # not a list
        ({"phrase": "x", "unless_any": [""]}, "non-empty list"),
        ("", "empty phrase"),
        (5, "must be a phrase or a rule"),
        ("-", "no letters or digits"),
        ({"phrase": "x", "unless_any": ["--"]}, "no letters or digits"),
        ({"phrase": "x", "also_needs_any": ["y", "()"]}, "no letters or digits"),
        # optional endings must be (s) or (es), written right after the word
        ("climate intervention (s)", "malformed optional ending"),
        ("technolog(ies)", "malformed optional ending"),
        ({"phrase": "x", "unless_any": ["boreholes(s"]}, "malformed optional ending"),
        (
            {"phrase": "x", "also_needs_any": ["co2(g) removal"]},
            "malformed optional ending",
        ),
    ],
)
def test_invalid_rule_raises(tmp_path, bad_entry, message):
    p = write_yaml(tmp_path, {"queries": {"erw": [bad_entry]}}, "q.yaml")
    with pytest.raises(ValueError, match=message):
        load_query_config(p)


def test_optional_ending_and_literal_parentheses_are_accepted(tmp_path):
    p = write_yaml(
        tmp_path,
        {
            "queries": {
                "cdr": [
                    "co2 removal(s)",
                    "carbon dioxide (co2) removal",
                    "approach(es)",
                ]
            }
        },
        "q.yaml",
    )
    phrases = [r.phrase for r in load_query_config(p).query_groups[0].rules]
    assert phrases == ["co2 removal(s)", "carbon dioxide (co2) removal", "approach(es)"]


def test_group_that_is_not_a_list_raises(tmp_path):
    p = write_yaml(tmp_path, {"queries": {"erw": "enhanced weathering"}}, "q.yaml")
    with pytest.raises(ValueError, match="must be a list"):
        load_query_config(p)
