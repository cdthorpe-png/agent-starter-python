from unittest.mock import patch

import pytest

from tools import _search_with_tavily


@pytest.mark.asyncio
async def test_search_with_tavily(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    expected = {
        "answer": "Test answer",
        "results": [{"title": "Test", "url": "https://example.com"}],
    }

    with patch("tools.TavilyClient") as client_type:
        client_type.return_value.search.return_value = expected
        result = await _search_with_tavily("test query")

    client_type.assert_called_once_with(api_key="test-key")
    client_type.return_value.search.assert_called_once_with(
        query="test query",
        search_depth="basic",
        max_results=5,
        include_answer=True,
    )
    assert result == expected


@pytest.mark.asyncio
async def test_search_with_tavily_requires_api_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)

    with pytest.raises(RuntimeError, match="TAVILY_API_KEY is not configured"):
        await _search_with_tavily("test query")
