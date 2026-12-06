"""选题、写作和场景描述的思考开关来自 LLM_THINKING。"""
import sys

from app.services.llm_service import LLMService


def _clients(monkeypatch, thinking):
    created = []

    class FakeChat:
        def __init__(self, **kwargs):
            created.append(kwargs)

    monkeypatch.setenv("LLM_THINKING", thinking)
    llm_module = sys.modules["app.services.llm_service"]
    monkeypatch.setattr(llm_module, "ChatOpenAI", FakeChat)
    service = LLMService()
    service.llm
    service.llm_fast
    service.llm_extract
    return created


def test_disabled_thinking_is_not_sent(monkeypatch):
    created = _clients(monkeypatch, "disabled")
    assert len(created) == 3
    for kwargs in created:
        assert "extra_body" not in kwargs


def test_enabled_thinking_reaches_every_chat_client(monkeypatch):
    created = _clients(monkeypatch, "enabled")
    assert len(created) == 3
    for kwargs in created:
        assert kwargs["extra_body"] == {"thinking": {"type": "enabled"}}
