"""Tests for baasha_pipeline.browser (shared headless-browser helpers)."""

import pytest

from baasha_pipeline import browser


class _FakeBrowserType:
    def __init__(self, name, fail=False):
        self.name = name
        self.fail = fail
        self.launched_with = None

    def launch(self, headless=True):
        if self.fail:
            raise RuntimeError(f"{self.name} launch failed")
        self.launched_with = headless
        return _FakeBrowser(self.name)


class _FakeBrowser:
    def __init__(self, name):
        self.name = name
        self.closed = False

    def close(self):
        self.closed = True


class _FakePlaywright:
    def __init__(self, fail=False):
        self.chromium = _FakeBrowserType("chromium", fail)
        self.firefox = _FakeBrowserType("firefox", fail)
        self.webkit = _FakeBrowserType("webkit", fail)
        self.stopped = False

    def stop(self):
        self.stopped = True


class _FakeSyncPlaywright:
    def __init__(self, pw):
        self._pw = pw

    def start(self):
        return self._pw


@pytest.fixture
def fake_playwright(monkeypatch):
    def install(fail=False):
        pw = _FakePlaywright(fail=fail)
        monkeypatch.setattr(browser, "_sync_playwright", lambda: _FakeSyncPlaywright(pw))
        return pw

    return install


def test_engine_defaults_to_chromium(monkeypatch):
    monkeypatch.delenv("BAASHA_BROWSER", raising=False)
    assert browser.engine_name() == "chromium"


def test_engine_can_be_overridden(monkeypatch):
    monkeypatch.setenv("BAASHA_BROWSER", " Firefox ")
    assert browser.engine_name() == "firefox"


def test_unknown_engine_is_rejected(monkeypatch):
    monkeypatch.setenv("BAASHA_BROWSER", "netscape")
    with pytest.raises(ValueError, match="netscape"):
        browser.engine_name()


def test_start_launches_selected_engine(monkeypatch, fake_playwright):
    monkeypatch.delenv("BAASHA_BROWSER", raising=False)
    pw = fake_playwright()
    started_pw, b = browser.start(headless=True)
    assert started_pw is pw
    assert b.name == "chromium"
    assert pw.chromium.launched_with is True


def test_start_stops_playwright_when_launch_fails(fake_playwright):
    # A half-started Playwright makes every later start() fail with
    # "Sync API inside the asyncio loop", hiding the real launch error.
    pw = fake_playwright(fail=True)
    with pytest.raises(RuntimeError, match="launch failed"):
        browser.start()
    assert pw.stopped is True


def test_session_closes_browser_and_playwright(fake_playwright):
    pw = fake_playwright()
    with browser.session() as b:
        assert not b.closed
    assert b.closed is True
    assert pw.stopped is True


def test_session_cleans_up_on_error(fake_playwright):
    pw = fake_playwright()
    with pytest.raises(KeyError):
        with browser.session() as b:
            raise KeyError("boom")
    assert b.closed is True
    assert pw.stopped is True


def test_lottie_script_tag_inlines_local_copy(monkeypatch, tmp_path):
    js = tmp_path / "lottie.min.js"
    js.write_text("var lottie={};/*</script>*/")
    monkeypatch.setattr(browser, "LOTTIE_LOCAL_PATH", str(js))
    browser.lottie_script_tag.cache_clear()
    tag = browser.lottie_script_tag()
    assert tag.startswith("<script>") and tag.endswith("</script>")
    assert "var lottie={};" in tag
    # an embedded closing tag must not terminate the inline script early
    assert tag.count("</script>") == 1
    browser.lottie_script_tag.cache_clear()


def test_lottie_script_tag_falls_back_to_cdn(monkeypatch, tmp_path):
    monkeypatch.setattr(browser, "LOTTIE_LOCAL_PATH", str(tmp_path / "missing.js"))
    browser.lottie_script_tag.cache_clear()
    assert browser.lottie_script_tag() == f'<script src="{browser.LOTTIE_CDN}"></script>'
    browser.lottie_script_tag.cache_clear()


def test_repo_ships_local_lottie_bundle():
    browser.lottie_script_tag.cache_clear()
    tag = browser.lottie_script_tag()
    assert "cdnjs" not in tag
    assert len(tag) > 100_000
