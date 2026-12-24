from fastapi import FastAPI

from app.core.config import (
    APP_NAME,
    APP_VERSION,
    APP_DESCRIPTION,
    DEBUG,
)

from app.api.v1.football import router as football_router
from app.api.v1.auth import router as auth_router
from app.api.v1.sources import router as sources_router


app = FastAPI(
    title=APP_NAME,
    version=APP_VERSION,
    description=APP_DESCRIPTION,
    debug=DEBUG,
)


app.include_router(auth_router, prefix="/api/v1")
app.include_router(sources_router, prefix="/api/v1")
app.include_router(
    football_router,
    prefix="/api/v1",
)


@app.get("/")
def root():
    return {
        "message": "Bienvenido a Predictor Deportivo IA",
        "version": APP_VERSION,
        "status": "online",
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "application": APP_NAME,
    }
