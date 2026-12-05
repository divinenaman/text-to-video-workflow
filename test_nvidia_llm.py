"""Tests for the NVIDIA NIM (build.nvidia.com) free LLM provider."""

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


@pytest.fixture
def posts(monkeypatch):
    """Queue of responses; records every request made."""
    state = {"queue": [], "calls": []}

    def fake_post(url, headers=None, json=None, timeout=None):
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
    bot = chatbot.ChatInterface("nvidia#mistralai/mistral-large-4-1t-a52b")
    bot.rate_limiter = None
    bot.fetch_text("hello")
    assert [c["json"]["model"] for c in posts["calls"]] == ["mistralai/mistral-large-4-1t-a52b"]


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
