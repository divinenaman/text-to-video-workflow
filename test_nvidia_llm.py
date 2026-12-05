"""Tests for the NVIDIA NIM (build.nvidia.com) free LLM provider."""

import json

import pytest

from baasha_pipeline import chatbot, free_llms
from baasha_pipeline.configs import app_config


class _Resp:
    def __init__(self, status=200, content="ok", text=""):
        self.status_code = status
        self._content = content
        self.text = text or str(content)

    def json(self):
        return {"choices": [{"message": {"content": self._content}, "finish_reason": "stop"}]}

    def iter_content(self, chunk_size=None):
        body = json.dumps(self.json()) if self.status_code == 200 else self.text
        yield body.encode()

    def close(self):
        pass


class _Trickle(_Resp):
    """Sends a byte at a time forever, like a proxy keeping a dead request alive."""

    def __init__(self, clock):
        super().__init__()
        self.clock = clock

    def iter_content(self, chunk_size=None):
        while True:
            self.clock["now"] += 30
            yield b" "


@pytest.fixture
def posts(monkeypatch):
    """Queue of responses; records every request made."""
    state = {"queue": [], "calls": []}

    def fake_post(url, headers=None, json=None, timeout=None, stream=False):
        state["calls"].append({"url": url, "headers": headers, "json": json})
        return state["queue"].pop(0) if state["queue"] else _Resp()

    monkeypatch.setattr(free_llms.requests, "post", fake_post)
    return state


def test_request_shape(posts):
    out = free_llms.nvidia_fetch_text("nvapi-x", None, "hello", model="z/model")
    call = posts["calls"][0]
    assert out == "ok"
    assert call["url"] == "https://integrate.api.nvidia.com/v1/chat/completions"
    assert call["headers"]["Authorization"] == "Bearer nvapi-x"
    assert call["json"]["model"] == "z/model"
    assert call["json"]["messages"][-1] == {"role": "user", "content": "hello"}
    # reasoning models spend tokens thinking; a small budget returns no answer
    assert call["json"]["max_tokens"] >= 4096


def test_text_requests_disable_thinking(posts):
    # thinking made nemotron 10x slower and timed out on pipeline-sized prompts
    free_llms.nvidia_fetch_text("k", None, "hi")
    assert posts["calls"][0]["json"]["chat_template_kwargs"] == {"enable_thinking": False}


def test_vision_requests_keep_model_defaults(posts):
    free_llms.nvidia_fetch_text("k", None, "what is this", imgs=[b"\x89PNG"])
    assert "chat_template_kwargs" not in posts["calls"][0]["json"]


def test_trickling_response_is_cut_at_deadline_and_next_model_tried(posts, monkeypatch):
    clock = {"now": 0.0}
    monkeypatch.setattr(free_llms.time, "monotonic", lambda: clock["now"])
    posts["queue"] = [_Trickle(clock), _Resp(200, "fast answer")]
    assert free_llms.nvidia_fetch_text("k", None, "hi") == "fast answer"
    assert len(posts["calls"]) == 2


def test_each_model_failure_is_logged(posts, caplog):
    posts["queue"] = [_Resp(503, text="Overloaded"), _Resp(200, "ok")]
    with caplog.at_level("WARNING"):
        free_llms.nvidia_fetch_text("k", None, "hi")
    assert "Overloaded" in caplog.text
    assert free_llms.NVIDIA_TEXT_MODELS[0] in caplog.text


def test_default_text_model_falls_back_through_chain(posts):
    posts["queue"] = [_Resp(503, text="Overloaded"), _Resp(200, "from second")]
    out = free_llms.nvidia_fetch_text("k", None, "hi")
    models = [c["json"]["model"] for c in posts["calls"]]
    assert out == "from second"
    assert models == free_llms.NVIDIA_TEXT_MODELS[:2]


def test_empty_answer_counts_as_failure(posts):
    posts["queue"] = [_Resp(200, ""), _Resp(200, "real answer")]
    assert free_llms.nvidia_fetch_text("k", None, "hi") == "real answer"
    assert len(posts["calls"]) == 2


def test_images_route_to_vision_models(posts):
    free_llms.nvidia_fetch_text("k", None, "what is this", imgs=[b"\x89PNG"])
    call = posts["calls"][0]
    assert call["json"]["model"] == free_llms.NVIDIA_VISION_MODELS[0]
    content = call["json"]["messages"][-1]["content"]
    assert content[1]["image_url"]["url"].startswith("data:image/png;base64,")


def test_explicit_model_has_no_fallbacks(posts):
    posts["queue"] = [_Resp(404, text="Not found for account")]
    with pytest.raises(Exception, match="Not found for account"):
        free_llms.nvidia_fetch_text("k", None, "hi", model="google/gemma-3-12b-it")
    assert len(posts["calls"]) == 1


def test_all_candidates_failing_raises_last_error(posts):
    posts["queue"] = [_Resp(503, text=f"busy {i}") for i in range(10)]
    with pytest.raises(Exception, match="nvidia exhausted"):
        free_llms.nvidia_fetch_text("k", None, "hi")


@pytest.fixture
def nvidia_key(monkeypatch):
    auth = dict(app_config.get().get("auth") or {})
    auth["nvidia_key"] = ["nvapi-test"]
    monkeypatch.setitem(app_config.get(), "auth", auth)


def test_chat_interface_uses_configured_key_and_default_model(nvidia_key, posts):
    bot = chatbot.ChatInterface("nvidia")
    assert bot.llm_service == chatbot.LLM_NVIDIA
    assert bot.llm == "nvapi-test"
    bot.rate_limiter = None  # no throttling in unit tests
    assert bot.fetch_text("hello") == "ok"
    assert posts["calls"][0]["headers"]["Authorization"] == "Bearer nvapi-test"
    assert posts["calls"][0]["json"]["model"] == free_llms.NVIDIA_TEXT_MODELS[0]


def test_chat_interface_pinned_model(nvidia_key, posts):
    bot = chatbot.ChatInterface("nvidia#minimaxai/minimax-m3.1-flash")
    bot.rate_limiter = None
    bot.fetch_text("hello")
    assert [c["json"]["model"] for c in posts["calls"]] == ["minimaxai/minimax-m3.1-flash"]


def test_chat_interface_without_key_raises(monkeypatch):
    auth = dict(app_config.get().get("auth") or {})
    auth["nvidia_key"] = []
    monkeypatch.setitem(app_config.get(), "auth", auth)
    with pytest.raises(Exception, match="NVIDIA_KEY"):
        chatbot.ChatInterface("nvidia")


def test_nvidia_is_a_valid_fallback_chain_member(nvidia_key):
    bot = chatbot.ChatInterface("nvidia, pollinations")
    assert bot.llm_service == chatbot.LLM_NVIDIA
    assert bot.llm_fallback is not None
    assert bot.llm_fallback.llm_service == chatbot.LLM_POLLINATIONS
