import os
import hmac
import json
import time
import base64
import hashlib

from fastapi import HTTPException, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

security = HTTPBearer(auto_error=False)


def _encode(data):
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _decode(data):
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def create_token(username):
    secret = os.getenv("AUTH_SECRET", "")
    if len(secret) < 32:
        raise RuntimeError("AUTH_SECRET debe tener al menos 32 caracteres.")

    payload = {
        "sub": username,
        "exp": int(time.time()) + 43200,
    }
    body = _encode(json.dumps(payload, separators=(",", ":")).encode())
    signature = hmac.new(
        secret.encode(), body.encode(), hashlib.sha256
    ).digest()

    return body + "." + _encode(signature)


def verify_token(token):
    try:
        secret = os.getenv("AUTH_SECRET", "")
        if len(secret) < 32:
            return False

        body, signature = token.split(".", 1)
        expected = hmac.new(
            secret.encode(), body.encode(), hashlib.sha256
        ).digest()

        if not hmac.compare_digest(_decode(signature), expected):
            return False

        payload = json.loads(_decode(body))
        return (
            payload.get("sub") == os.getenv("AUTH_USERNAME")
            and isinstance(payload.get("exp"), int)
            and payload["exp"] > int(time.time())
        )
    except Exception:
        return False


def require_auth(
    credentials: HTTPAuthorizationCredentials = Security(security),
):
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Autenticación requerida.")

    if not verify_token(credentials.credentials):
        raise HTTPException(status_code=401, detail="Sesión inválida o vencida.")

    return True
