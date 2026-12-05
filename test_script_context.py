"""Research grounding must survive loose LLM query shapes and skip empty topics."""

import os

os.environ["TESTING"] = "True"

import pytest

import processor


@pytest.mark.parametrize("parsed,expected", [
    (["karna kunti", "ganga ghats"], ["karna kunti", "ganga ghats"]),
    ([{"query": "karna kunti"}, {"q": "ghats"}], ["karna kunti", "ghats"]),  # crashed .replace on dict
    ({"queries": ["a", "b"]}, ["a", "b"]),
    ("single query", ["single query"]),
    ([None, "", {"other": 1}, "ok"], ["ok"]),
    (None, []),
])
def test_query_strings(parsed, expected):
    assert processor._query_strings(parsed) == expected


def test_search_link_is_url_encoded():
    assert processor._search_link("karna & kunti?") == "https://duckduckgo.com/?q=karna+%26+kunti%3F&ia=web"


@pytest.mark.parametrize("script", ["", "   ", None])
def test_empty_script_skips_research(monkeypatch, script):
    # an empty topic searched DuckDuckGo for nothing and polluted the context
    def boom(*a, **k):
        raise AssertionError("no LLM call expected")

    monkeypatch.setattr(processor, "generate_data", boom)
    assert processor.build_script_context(None, script) == ""
