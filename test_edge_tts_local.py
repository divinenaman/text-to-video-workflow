"""Tests for baasha_pipeline.edge_tts_local (free Microsoft Edge neural TTS)."""

import ssl

import aiohttp
import pytest

from baasha_pipeline import edge_tts_local


class _FakeCommunicate:
    """Stands in for edge_tts.Communicate; records the voice it was given."""

    calls = []
    fail_with = []  # exceptions to raise on successive calls, then succeed

    def __init__(self, text, voice, boundary="SentenceBoundary"):
        self.text = text
        self.voice = voice
        self.boundary = boundary
        _FakeCommunicate.calls.append(self)

    async def stream(self):
        if _FakeCommunicate.fail_with:
            raise _FakeCommunicate.fail_with.pop(0)
        yield {"type": "audio", "data": b"ID3fake"}
        yield {"type": "WordBoundary", "offset": 1_000_000, "duration": 3_750_000, "text": "Hello"}
        yield {"type": "audio", "data": b"-more"}
        yield {"type": "WordBoundary", "offset": 4_875_000, "duration": 3_250_000, "text": "there"}


@pytest.fixture(autouse=True)
def fake_edge(monkeypatch):
    _FakeCommunicate.calls = []
    _FakeCommunicate.fail_with = []
    monkeypatch.setattr(edge_tts_local, "_communicate_cls", lambda: _FakeCommunicate)
    monkeypatch.setattr(edge_tts_local, "_use_system_trust", lambda: True)
    return _FakeCommunicate


def test_tts_writes_audio_and_returns_word_timepoints_in_seconds(tmp_path):
    out = tmp_path / "a.mp3"
    path, timepoints = edge_tts_local.tts("Hello there", str(out))
    assert path == str(out)
    assert out.read_bytes() == b"ID3fake-more"
    assert timepoints == [("Hello", 0.1, 0.475), ("there", 0.4875, 0.8125)]


def test_tts_requests_word_boundaries(tmp_path):
    edge_tts_local.tts("Hello there", str(tmp_path / "a.mp3"))
    assert _FakeCommunicate.calls[-1].boundary == "WordBoundary"


def test_explicit_edge_voice_is_used(tmp_path):
    edge_tts_local.tts("Hi", str(tmp_path / "a.mp3"), voice="en-GB-RyanNeural")
    assert _FakeCommunicate.calls[-1].voice == "en-GB-RyanNeural"


@pytest.mark.parametrize("voice", [None, "", "gtts", "Fenrir"])
def test_non_edge_voice_falls_back_to_language_default(tmp_path, voice):
    edge_tts_local.tts("Namaste", str(tmp_path / "a.mp3"), voice=voice, lang="hi")
    assert _FakeCommunicate.calls[-1].voice == edge_tts_local.DEFAULT_VOICES["hi"]


def test_unknown_language_uses_english_default(tmp_path):
    edge_tts_local.tts("Hi", str(tmp_path / "a.mp3"), lang="xx")
    assert _FakeCommunicate.calls[-1].voice == edge_tts_local.DEFAULT_VOICES["en"]


def test_certificate_error_retries_with_system_trust(tmp_path):
    # Corporate TLS-inspecting proxies (e.g. Zscaler) re-sign traffic with a root
    # that is in the OS trust store but not in certifi.
    err = aiohttp.ClientConnectorCertificateError(None, ssl.SSLCertVerificationError("self-signed"))
    _FakeCommunicate.fail_with = [err]
    path, timepoints = edge_tts_local.tts("Hello there", str(tmp_path / "a.mp3"))
    assert path is not None
    assert len(_FakeCommunicate.calls) == 2
    assert timepoints[0][0] == "Hello"


def test_failure_returns_none_so_caller_can_fall_back(tmp_path):
    _FakeCommunicate.fail_with = [aiohttp.ClientError("down"), aiohttp.ClientError("down")]
    assert edge_tts_local.tts("Hello", str(tmp_path / "a.mp3")) == (None, None)


def test_empty_audio_is_treated_as_failure(tmp_path, monkeypatch):
    class _Silent(_FakeCommunicate):
        async def stream(self):
            yield {"type": "WordBoundary", "offset": 0, "duration": 1, "text": "x"}

    monkeypatch.setattr(edge_tts_local, "_communicate_cls", lambda: _Silent)
    assert edge_tts_local.tts("Hello", str(tmp_path / "a.mp3")) == (None, None)


def test_works_when_called_inside_a_running_event_loop(tmp_path):
    import asyncio

    async def caller():
        return edge_tts_local.tts("Hello there", str(tmp_path / "a.mp3"))

    path, timepoints = asyncio.run(caller())
    assert path is not None and len(timepoints) == 2
