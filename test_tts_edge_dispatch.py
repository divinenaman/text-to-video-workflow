"""text_to_speech dispatch for the edge_tts toolkit, including its gTTS fallback."""

import pytest

from baasha_pipeline import utils


@pytest.fixture
def pipeline(monkeypatch, tmp_path):
    calls = {"gtts": 0, "stt": 0, "edge_voice": None}

    def fake_chat(*a, **kw):
        raise RuntimeError("no LLM in unit tests")  # spell-out step is optional

    def fake_upload(bucket, filepath, name, acl=None, client=None):
        return f"http://s3.local/{name}"

    def fake_gtts(text, outfile, lang="en"):
        calls["gtts"] += 1
        open(outfile, "wb").write(b"gtts-audio")
        return outfile

    def fake_stt(path):
        calls["stt"] += 1
        return [("hello", 0.0, 0.4), ("there", 0.5, 0.9)]

    monkeypatch.setattr(utils, "ChatInterface", fake_chat)
    monkeypatch.setattr(utils.object_storage, "upload_file", fake_upload)
    monkeypatch.setattr(utils.gtts, "tts", fake_gtts)
    monkeypatch.setattr(utils.groq, "stt", fake_stt)
    monkeypatch.setattr(utils, "get_outpath", lambda ext="mp3", config=None: str(tmp_path / f"o.{ext}"))
    return calls


CONFIG = {"tts_toolkit": "edge_tts", "tts_lang": "en"}


def test_edge_audio_and_timepoints_are_used(monkeypatch, pipeline):
    def fake_edge(text, outfile, voice=None, lang="en"):
        pipeline["edge_voice"] = voice
        open(outfile, "wb").write(b"edge-audio")
        return outfile, [("Hello", 0.1, 0.47), ("there", 0.49, 0.81)]

    monkeypatch.setattr(utils.edge_tts_local, "tts", fake_edge)
    audio_info, word_timepoints = utils.text_to_speech(CONFIG, ["Hello there"], voice_key="en-GB-RyanNeural")

    url, path, timepoints = audio_info[0]
    assert url.startswith("http://s3.local/")
    assert open(path, "rb").read() == b"edge-audio"
    assert [w for w, *_ in timepoints] == ["Hello", "there"]
    assert word_timepoints is True
    assert pipeline["edge_voice"] == "en-GB-RyanNeural"
    assert pipeline["gtts"] == 0 and pipeline["stt"] == 0  # no STT pass needed


def test_edge_failure_falls_back_to_gtts(monkeypatch, pipeline):
    monkeypatch.setattr(utils.edge_tts_local, "tts", lambda *a, **kw: (None, None))
    audio_info, _ = utils.text_to_speech(CONFIG, ["Hello there"])

    _, path, timepoints = audio_info[0]
    assert open(path, "rb").read() == b"gtts-audio"
    assert pipeline["gtts"] == 1
    assert pipeline["stt"] == 1  # timings recovered via speech-to-text
    assert len(timepoints) == 2
