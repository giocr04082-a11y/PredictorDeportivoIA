import httpx
import pytest

from unittest.mock import Mock

from app.services import apisports_client
from app.services.apisports_client import APISportsClient


@pytest.fixture(autouse=True)
def isolate_client_cache():
    APISportsClient.clear_cache()
    yield
    APISportsClient.clear_cache()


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


def test_client_reuses_cached_response(monkeypatch):
    monkeypatch.setattr(
        apisports_client,
        "APISPORTS_API_KEY",
        "test-key",
    )

    response = Mock()
    response.json.return_value = {
        "response": [{"fixture": {"id": 123}}]
    }

    calls = []

    def fake_get(*args, **kwargs):
        calls.append(kwargs)
        return response

    monkeypatch.setattr(apisports_client.httpx, "get", fake_get)

    client = APISportsClient()
    params = {"league": 39, "season": 2024}

    first = client.get("fixtures", params)
    first["response"].append({"fixture": {"id": 456}})

    second = client.get("fixtures", params)

    assert len(calls) == 1
    assert len(second["response"]) == 1
    assert second["response"][0]["fixture"]["id"] == 123


def test_client_uses_separate_cache_for_different_params(monkeypatch):
    monkeypatch.setattr(
        apisports_client,
        "APISPORTS_API_KEY",
        "test-key",
    )

    calls = []

    def fake_get(*args, **kwargs):
        calls.append(kwargs["params"])
        response = Mock()
        response.json.return_value = {"response": []}
        return response

    monkeypatch.setattr(apisports_client.httpx, "get", fake_get)

    client = APISportsClient()

    client.get("fixtures", {"league": 39, "season": 2024})
    client.get("fixtures", {"league": 140, "season": 2024})

    assert len(calls) == 2


def test_client_does_not_cache_api_errors(monkeypatch):
    monkeypatch.setattr(
        apisports_client,
        "APISPORTS_API_KEY",
        "test-key",
    )

    calls = []

    def fake_get(*args, **kwargs):
        calls.append(kwargs)
        response = Mock()
        response.json.return_value = {
            "errors": {"season": "Invalid season"}
        }
        return response

    monkeypatch.setattr(apisports_client.httpx, "get", fake_get)

    client = APISportsClient()
    params = {"league": 39, "season": 2024}

    for _ in range(2):
        with pytest.raises(RuntimeError, match="API-Football informó errores"):
            client.get("fixtures", params)

    assert len(calls) == 2


def test_client_expires_cached_response(monkeypatch):
    monkeypatch.setattr(apisports_client, "APISPORTS_API_KEY", "test-key")

    clock = [100.0]
    monkeypatch.setattr(apisports_client.time, "monotonic", lambda: clock[0])

    calls = []

    def fake_get(*args, **kwargs):
        calls.append(kwargs)
        response = Mock()
        response.json.return_value = {"response": []}
        return response

    monkeypatch.setattr(apisports_client.httpx, "get", fake_get)

    client = APISportsClient()
    params = {"league": 39, "season": 2024}

    client.get("fixtures", params)
    clock[0] = 401.0
    client.get("fixtures", params)

    assert len(calls) == 2


def test_client_cache_respects_maximum_entries(monkeypatch):
    monkeypatch.setattr(apisports_client, "APISPORTS_API_KEY", "test-key")
    monkeypatch.setattr(APISportsClient, "MAX_CACHE_ENTRIES", 2)

    def fake_get(*args, **kwargs):
        response = Mock()
        response.json.return_value = {"response": []}
        return response

    monkeypatch.setattr(apisports_client.httpx, "get", fake_get)

    client = APISportsClient()

    client.get("fixtures", {"league": 39, "season": 2022})
    client.get("fixtures", {"league": 39, "season": 2023})
    client.get("fixtures", {"league": 39, "season": 2024})

    assert len(APISportsClient._cache) == 2


def test_client_classifies_plan_restriction(monkeypatch):
    monkeypatch.setattr(apisports_client, "APISPORTS_API_KEY", "test-key")
    response = Mock()
    response.json.return_value = {
        "errors": {
            "plan": "Free plans do not have access to this season"
        }
    }
    monkeypatch.setattr(
        apisports_client.httpx, "get",
        lambda *args, **kwargs: response,
    )

    with pytest.raises(apisports_client.APISportsError) as captured:
        APISportsClient().get(
            "fixtures", {"league": 262, "season": 2026}
        )

    assert isinstance(captured.value, RuntimeError)
    assert captured.value.code == "plan_restricted"


def test_client_classifies_other_provider_errors(monkeypatch):
    monkeypatch.setattr(apisports_client, "APISPORTS_API_KEY", "test-key")
    response = Mock()
    response.json.return_value = {
        "errors": {"general": "Unexpected provider error"}
    }
    monkeypatch.setattr(
        apisports_client.httpx, "get",
        lambda *args, **kwargs: response,
    )

    with pytest.raises(apisports_client.APISportsError) as captured:
        APISportsClient().get("fixtures")

    assert captured.value.code == "provider_error"



def test_get_retries_after_server_error(monkeypatch):
    import httpx
    from app.services.apisports_client import APISportsClient

    calls = []

    class Response:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"response": [{"id": 123}]}

    def fake_get(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            request = httpx.Request("GET", "https://example.com")
            response = httpx.Response(503, request=request)
            raise httpx.HTTPStatusError(
                "temporary error", request=request, response=response
            )
        return Response()

    monkeypatch.setattr("app.services.apisports_client.httpx.get", fake_get)
    monkeypatch.setattr("app.services.apisports_client.time.sleep", lambda _: None)

    client = APISportsClient()
    result = client.get("fixtures", {"id": 123})

    assert result == {"response": [{"id": 123}]}
    assert len(calls) == 2


def test_get_does_not_retry_client_error(monkeypatch):
    import httpx
    import pytest
    from app.services.apisports_client import APISportsClient, APISportsError

    calls = []

    def fake_get(*args, **kwargs):
        calls.append(1)
        request = httpx.Request("GET", "https://example.com")
        response = httpx.Response(403, request=request)
        raise httpx.HTTPStatusError(
            "forbidden", request=request, response=response
        )

    monkeypatch.setattr("app.services.apisports_client.httpx.get", fake_get)

    client = APISportsClient()

    with pytest.raises(APISportsError):
        client.get("fixtures", {"id": 456})

    assert len(calls) == 1
