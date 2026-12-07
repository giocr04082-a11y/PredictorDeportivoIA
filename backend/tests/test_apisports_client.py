import httpx
import pytest

from unittest.mock import Mock

from app.services import apisports_client
from app.services.apisports_client import APISportsClient


def test_client_get_success(monkeypatch):
    monkeypatch.setattr(
        apisports_client,
        "APISPORTS_API_KEY",
        "test-key",
    )

    response = Mock()
    response.json.return_value = {
        "response": [{"fixture": {"id": 123}}]
    }

    monkeypatch.setattr(
        apisports_client.httpx,
        "get",
        lambda *args, **kwargs: response,
    )

    client = APISportsClient()
    result = client.get("fixtures")

    assert result["response"][0]["fixture"]["id"] == 123


def test_client_rejects_missing_api_key(monkeypatch):
    monkeypatch.setattr(
        apisports_client,
        "APISPORTS_API_KEY",
        None,
    )

    with pytest.raises(RuntimeError):
        APISportsClient()


def test_client_handles_http_error(monkeypatch):
    monkeypatch.setattr(
        apisports_client,
        "APISPORTS_API_KEY",
        "test-key",
    )

    response = Mock()
    response.raise_for_status.side_effect = httpx.HTTPStatusError(
        "Unauthorized",
        request=httpx.Request("GET", "https://example.com"),
        response=httpx.Response(401),
    )

    monkeypatch.setattr(
        apisports_client.httpx,
        "get",
        lambda *args, **kwargs: response,
    )

    client = APISportsClient()

    with pytest.raises(RuntimeError, match="401"):
        client.get("fixtures")
def test_client_handles_connection_error(monkeypatch):
    monkeypatch.setattr(
        apisports_client,
        "APISPORTS_API_KEY",
        "test-key",
    )

    def raise_connection_error(*args, **kwargs):
        raise httpx.ConnectError(
            "Connection failed",
            request=httpx.Request("GET", "https://example.com"),
        )

    monkeypatch.setattr(
        apisports_client.httpx,
        "get",
        raise_connection_error,
    )

    client = APISportsClient()

    with pytest.raises(RuntimeError, match="Error de conexión"):
        client.get("fixtures")


def test_client_handles_invalid_json(monkeypatch):
    monkeypatch.setattr(
        apisports_client,
        "APISPORTS_API_KEY",
        "test-key",
    )

    response = Mock()
    response.json.side_effect = ValueError("Invalid JSON")

    monkeypatch.setattr(
        apisports_client.httpx,
        "get",
        lambda *args, **kwargs: response,
    )

    client = APISportsClient()

    with pytest.raises(RuntimeError, match="JSON inválida"):
        client.get("fixtures")


def test_client_handles_api_errors(monkeypatch):
    monkeypatch.setattr(
        apisports_client,
        "APISPORTS_API_KEY",
        "test-key",
    )

    response = Mock()
    response.json.return_value = {
        "errors": {"season": "Invalid season"}
    }

    monkeypatch.setattr(
        apisports_client.httpx,
        "get",
        lambda *args, **kwargs: response,
    )

    client = APISportsClient()

    with pytest.raises(
        RuntimeError,
        match="API-Football informó errores",
    ):
        client.get("fixtures")
