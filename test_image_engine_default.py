"""Draft image engine must fall back to the configured [MODELS] IMAGE_ENGINE."""

import os

os.environ["TESTING"] = "True"

import server


def test_request_value_wins(monkeypatch):
    monkeypatch.setitem(server.baasha_pipeline_config.get(), "image_engine", "pollinations")
    assert server.resolve_image_engine("fal/flux", "cf_flux") == "fal/flux"


def test_cached_value_used_when_request_omits_it(monkeypatch):
    monkeypatch.setitem(server.baasha_pipeline_config.get(), "image_engine", "pollinations")
    assert server.resolve_image_engine(None, "cf_flux") == "cf_flux"


def test_configured_engine_used_when_nothing_else_set(monkeypatch):
    # draft v2 crashed with image_engine=None ('NoneType' has no attribute 'split')
    monkeypatch.setitem(server.baasha_pipeline_config.get(), "image_engine", "pollinations")
    assert server.resolve_image_engine(None, None) == "pollinations"
    assert server.resolve_image_engine("", None) == "pollinations"
