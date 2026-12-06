from unittest.mock import Mock, patch

import pytest
import requests

from jarvis_client import JarvisClient


@pytest.mark.parametrize(
    "base_url", ["https://example.test/api", "https://example.test/api/"]
)
@pytest.mark.parametrize("api_key", [None, "test-token"])
def test_send_command(base_url: str, api_key: str | None) -> None:
    response = Mock()
    response.json.return_value = {"reply": "ok"}
    headers = {"Authorization": "Bearer test-token"} if api_key else {}
    with patch("jarvis_client.requests.post", return_value=response) as post:
        result = JarvisClient(base_url, api_key).send_command("hello")
    post.assert_called_once_with(
        "https://example.test/api/command",
        json={"command": "hello"},
        headers=headers,
        timeout=30,
    )
    response.raise_for_status.assert_called_once_with()
    response.json.assert_called_once_with()
    assert result == {"reply": "ok"}


@pytest.mark.parametrize("api_key", [None, "test-token"])
def test_get_status(api_key: str | None) -> None:
    response = Mock()
    response.json.return_value = {"ready": True}
    headers = {"Authorization": "Bearer test-token"} if api_key else {}
    with patch("jarvis_client.requests.get", return_value=response) as get:
        result = JarvisClient("https://example.test/", api_key).get_status()
    get.assert_called_once_with(
        "https://example.test/status", headers=headers, timeout=10
    )
    response.raise_for_status.assert_called_once_with()
    response.json.assert_called_once_with()
    assert result == {"ready": True}


@pytest.mark.parametrize(
    "method,request_method,args",
    [
        ("send_command", "post", ("hello",)),
        ("get_status", "get", ()),
    ],
)
def test_http_errors_raise_before_json(
    method: str, request_method: str, args: tuple
) -> None:
    response = Mock()
    response.raise_for_status.side_effect = requests.HTTPError("bad status")
    with (
        patch(f"jarvis_client.requests.{request_method}", return_value=response),
        pytest.raises(requests.HTTPError, match="bad status"),
    ):
        getattr(JarvisClient("https://example.test"), method)(*args)
    response.json.assert_not_called()


@pytest.mark.parametrize(
    "method,request_method,args",
    [
        ("send_command", "post", ("hello",)),
        ("get_status", "get", ()),
    ],
)
def test_network_errors_propagate(
    method: str, request_method: str, args: tuple
) -> None:
    with (
        patch(f"jarvis_client.requests.{request_method}", side_effect=requests.Timeout),
        pytest.raises(requests.Timeout),
    ):
        getattr(JarvisClient("https://example.test"), method)(*args)


@pytest.mark.parametrize(
    "method,request_method,args",
    [
        ("send_command", "post", ("hello",)),
        ("get_status", "get", ()),
    ],
)
def test_invalid_json_propagates(method: str, request_method: str, args: tuple) -> None:
    response = Mock()
    response.json.side_effect = ValueError("invalid JSON")
    with (
        patch(f"jarvis_client.requests.{request_method}", return_value=response),
        pytest.raises(ValueError, match="invalid JSON"),
    ):
        getattr(JarvisClient("https://example.test"), method)(*args)
    response.raise_for_status.assert_called_once_with()
