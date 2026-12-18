
import os
from dotenv import load_dotenv

load_dotenv()

APP_NAME = "Predictor Deportivo IA"
APP_VERSION = "1.0.0"
APP_DESCRIPTION = "Plataforma de análisis y predicción deportiva."

ENVIRONMENT = os.getenv("ENVIRONMENT", "development")
DEBUG = os.getenv("DEBUG", "true").lower() == "true"

APISPORTS_API_KEY = os.getenv("APISPORTS_API_KEY")
APISPORTS_BASE_URL = "https://v3.football.api-sports.io"

SUPPORTED_SPORTS = [
    "football",
    "basketball",
    "baseball",
    "tennis",
]

