import os
import hmac

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.core.auth import create_token

router = APIRouter(prefix="/auth", tags=["Autenticación"])


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=200)


@router.post("/login")
def login(request: LoginRequest):
    username = os.getenv("AUTH_USERNAME", "")
    password = os.getenv("AUTH_PASSWORD", "")

    if not username or not password:
        raise HTTPException(
            status_code=503,
            detail="Autenticación no configurada."
        )

    valid_user = hmac.compare_digest(request.username, username)
    valid_password = hmac.compare_digest(request.password, password)

    if not (valid_user and valid_password):
        raise HTTPException(
            status_code=401,
            detail="Usuario o contraseña incorrectos."
        )

    return {
        "access_token": create_token(username),
        "token_type": "bearer",
        "expires_in": 43200,
    }
