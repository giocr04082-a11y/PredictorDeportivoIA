from fastapi import FastAPI

from app.core.config import (
    APP_NAME,
    APP_VERSION,
    APP_DESCRIPTION,
)

from app.api.v1.football import router as football_router


app = FastAPI(
    title=APP_NAME,
    version=APP_VERSION,
    description=APP_DESCRIPTION,
)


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
