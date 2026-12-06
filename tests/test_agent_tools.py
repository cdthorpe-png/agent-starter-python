from livekit.agents import inference, llm

from agent import Assistant
from specialists import BrowserSpecialist, NetworkSpecialist, TVSpecialist


def _tool_names(agent: object) -> set[str]:
    return {tool.info.name for tool in agent.tools}  # type: ignore[attr-defined]


def _set_test_credentials(monkeypatch) -> None:
    monkeypatch.setenv("LIVEKIT_API_KEY", "test-key")
    monkeypatch.setenv("LIVEKIT_API_SECRET", "test-secret")


def test_assistant_exposes_only_search_and_specialist_handoffs(
    monkeypatch,
) -> None:
    _set_test_credentials(monkeypatch)

    assert _tool_names(Assistant()) == {
        "search_web",
        "handoff_to_browser",
        "handoff_to_tv",
        "handoff_to_network",
    }


def test_specialists_only_expose_their_domain_tools(monkeypatch) -> None:
    _set_test_credentials(monkeypatch)
    model = inference.RealtimeModel(model="google/gemini-3.8-live", voice="Puck")
    chat_ctx = llm.ChatContext()
    browser_tools = _tool_names(BrowserSpecialist(chat_ctx=chat_ctx, model=model))
    tv_tools = _tool_names(TVSpecialist(chat_ctx=chat_ctx, model=model))
    network_tools = _tool_names(NetworkSpecialist(chat_ctx=chat_ctx, model=model))

    assert "browser_open" in browser_tools
    assert not any(name.startswith("tv_") for name in browser_tools)
    assert "tv_launch_app" in tv_tools
    assert not any(name.startswith("browser_") for name in tv_tools)
    assert "network_connections" in network_tools
    assert not any(name.startswith(("browser_", "tv_")) for name in network_tools)
