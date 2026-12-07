
import httpx

from app.core.config import (
    APISPORTS_API_KEY,
    APISPORTS_BASE_URL,
)


class APISportsClient:
    def __init__(self):
        if not APISPORTS_API_KEY:
            raise RuntimeError(
                "No se encontró APISPORTS_API_KEY en .env"
            )

        self.base_url = APISPORTS_BASE_URL.rstrip("/")
        self.headers = {
            "x-apisports-key": APISPORTS_API_KEY
        }

    def get(self, endpoint: str, params: dict | None = None):
        url = f"{self.base_url}/{endpoint.lstrip('/')}"

        try:
            response = httpx.get(
                url,
                headers=self.headers,
                params=params,
                timeout=20.0,
            )
            response.raise_for_status()
            data = response.json()

        except httpx.HTTPStatusError as exc:
            raise RuntimeError(
                f"Error HTTP de API-Football: "
                f"{exc.response.status_code}"
            ) from None

        except httpx.RequestError as exc:
            raise RuntimeError(
                f"Error de conexión: {type(exc).__name__}: {exc}"
            ) from None

        except ValueError:
            raise RuntimeError(
                "API-Football devolvió una respuesta JSON inválida"
            ) from None

        if data.get("errors"):
            raise RuntimeError(
                f"API-Football informó errores: {data['errors']}"
            )

        return data

    def check_connection(self):
        return self.get("status")
