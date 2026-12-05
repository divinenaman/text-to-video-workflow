"""Render scripts must honor config.secrets.ini overrides, like the API server."""

import importlib.util
import os

import pytest

ROOT = os.path.dirname(os.path.abspath(__file__))


def _load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "scripts", f"{name}.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("script", ["render_ffmpeg_simplistic", "render_lottie_local"])
def test_secrets_override_database_settings(tmp_path, monkeypatch, script):
    mod = _load(script)
    (tmp_path / "config.ini").write_text("[DATABASE-DEV]\nHOST = localhost\nPORT = 5001\n")
    (tmp_path / "config.secrets.ini").write_text("[DATABASE-DEV]\nPORT = 5432\n")
    monkeypatch.setattr(mod, "ROOT", str(tmp_path))
    db = mod.load_config()["DATABASE-DEV"]
    assert db["PORT"] == "5432" and db["HOST"] == "localhost"


@pytest.mark.parametrize("script", ["render_ffmpeg_simplistic", "render_lottie_local"])
def test_works_without_secrets_file(tmp_path, monkeypatch, script):
    mod = _load(script)
    (tmp_path / "config.ini").write_text("[DATABASE-DEV]\nPORT = 5001\n")
    monkeypatch.setattr(mod, "ROOT", str(tmp_path))
    assert mod.load_config()["DATABASE-DEV"]["PORT"] == "5001"
