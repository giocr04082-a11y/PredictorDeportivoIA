import copy
import hashlib
import json
import threading
import time

import httpx

from app.core.config import (
    APISPORTS_API_KEY,
    APISPORTS_BASE_URL,
)


class APISportsError(RuntimeError):
    """Error de API-Football con categoría identificable."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


class APISportsClient:
    _cache = {}
    _cache_lock = threading.Lock()
    MAX_CACHE_ENTRIES = 500

    CACHE_TTL = {
        "countries": 86400,
        "leagues": 21600,
        "leagues/seasons": 86400,
        "teams": 21600,
        "standings": 900,
        "fixtures": 300,
        "fixtures/statistics": 86400,
        "fixtures/players": 86400,
        "fixtures/lineups": 900,
        "injuries": 600,
    }

    def __init__(self):
        if not APISPORTS_API_KEY:
            raise RuntimeError(
                "No se encontró APISPORTS_API_KEY en .env"
            )

        self.base_url = APISPORTS_BASE_URL.rstrip("/")
        self.headers = {
            "x-apisports-key": APISPORTS_API_KEY
        }

    @classmethod
    def clear_cache(cls):
        with cls._cache_lock:
            cls._cache.clear()

    @classmethod
    def _remove_expired_entries(cls, now=None):
        current_time = time.monotonic() if now is None else now

        expired_keys = [
            key
            for key, (expires_at, _) in cls._cache.items()
            if expires_at <= current_time
        ]

        for key in expired_keys:
            del cls._cache[key]

    @classmethod
    def _store_cache(cls, key, data, ttl):
        now = time.monotonic()

        with cls._cache_lock:
            cls._remove_expired_entries(now)

            if key not in cls._cache:
                while len(cls._cache) >= cls.MAX_CACHE_ENTRIES:
                    oldest_key = min(
                        cls._cache,
                        key=lambda item: cls._cache[item][0],
                    )
                    del cls._cache[oldest_key]

            cls._cache[key] = (
                now + ttl,
                copy.deepcopy(data),
            )

    def _cache_key(self, endpoint, params):
        normalized_params = params or {}
        raw_key = json.dumps(
            {
                "base_url": self.base_url,
                "endpoint": endpoint.lstrip("/"),
                "params": normalized_params,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()

    def get(self, endpoint: str, params: dict | None = None):
        normalized_endpoint = endpoint.lstrip("/")
        ttl = self.CACHE_TTL.get(normalized_endpoint, 0)
        cache_key = self._cache_key(
            normalized_endpoint,
            params,
        )

        if ttl > 0:
            with self._cache_lock:
                cached = self._cache.get(cache_key)

                if cached is not None:
                    expires_at, cached_data = cached

                    if expires_at > time.monotonic():
                        return copy.deepcopy(cached_data)

                    del self._cache[cache_key]

        url = f"{self.base_url}/{normalized_endpoint}"

        max_attempts = 3
        data = None

        for attempt in range(max_attempts):
            try:
                response = httpx.get(
                    url,
                    headers=self.headers,
                    params=params,
                    timeout=20.0,
                )
                response.raise_for_status()
                data = response.json()
                break

            except httpx.HTTPStatusError as exc:
                status_code = exc.response.status_code
                retryable = status_code == 429 or status_code >= 500

                if retryable and attempt < max_attempts - 1:
                    time.sleep(0.4 * (attempt + 1))
                    continue

                raise APISportsError(
                    "http_error",
                    f"Error HTTP de API-Football: {status_code}",
                ) from None

            except httpx.RequestError as exc:
                if attempt < max_attempts - 1:
                    time.sleep(0.4 * (attempt + 1))
                    continue

                raise APISportsError(
                    "connection_error",
                    f"Error de conexión: {type(exc).__name__}: {exc}",
                ) from None

            except ValueError:
                raise APISportsError(
                    "invalid_response",
                    "API-Football devolvió una respuesta JSON inválida",
                ) from None

        if not isinstance(data, dict):
            raise APISportsError(
                "invalid_response",
                "API-Football devolvió una respuesta inesperada",
            )

        if data.get("errors"):
            provider_errors = data["errors"]
            normalized_errors = str(provider_errors).lower()

            restricted = (
                "free plans" in normalized_errors
                or (
                    "plan" in normalized_errors
                    and "season" in normalized_errors
                )
            )
            code = "plan_restricted" if restricted else "provider_error"

            raise APISportsError(
                code,
                f"API-Football informó errores: {provider_errors}",
            )

        if ttl > 0 and not (
            normalized_endpoint == "fixtures/statistics"
            and not data.get("response")
        ):
            self._store_cache(cache_key, data, ttl)

        return data

    def check_connection(self):
        return self.get("status")
