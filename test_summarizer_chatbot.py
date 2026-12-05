"""The grounding summarizer must follow the configured chain, not a hard-coded one."""

from baasha_pipeline import image_search_agent as isa
from baasha_pipeline.configs import app_config


class _Bot:
    def __init__(self, spec):
        self.spec = spec


def test_defaults_to_primary_chatbot(monkeypatch):
    monkeypatch.delenv("SUMMARIZE_CHATBOT", raising=False)
    monkeypatch.setitem(app_config.get(), "primary_chatbot", "nvidia, ollama#gemma3:4b")
    monkeypatch.setitem(app_config.get(), "chatbot_summarizer", "")
    monkeypatch.setattr(isa.Chatbot, "ChatInterface", _Bot)
    assert isa.new_summarizer_chatbot().spec == "nvidia, ollama#gemma3:4b"


def test_config_pref_overrides_primary(monkeypatch):
    monkeypatch.delenv("SUMMARIZE_CHATBOT", raising=False)
    monkeypatch.setitem(app_config.get(), "chatbot_summarizer", "groq")
    monkeypatch.setattr(isa.Chatbot, "ChatInterface", _Bot)
    assert isa.new_summarizer_chatbot().spec == "groq"


def test_env_overrides_config(monkeypatch):
    monkeypatch.setenv("SUMMARIZE_CHATBOT", "gemini_rest")
    monkeypatch.setitem(app_config.get(), "chatbot_summarizer", "groq")
    monkeypatch.setattr(isa.Chatbot, "ChatInterface", _Bot)
    assert isa.new_summarizer_chatbot().spec == "gemini_rest"


def test_init_failure_falls_back_to_caller(monkeypatch):
    monkeypatch.setenv("SUMMARIZE_CHATBOT", "gemini_rest")

    def boom(spec):
        raise Exception("no key")

    monkeypatch.setattr(isa.Chatbot, "ChatInterface", boom)
    caller = object()
    assert isa.new_summarizer_chatbot(caller) is caller
