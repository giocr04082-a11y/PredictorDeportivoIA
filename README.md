# Predictor Deportivo IA

## Integración ESPN para fútbol

El calendario de fútbol consulta las competiciones públicas configuradas en `backend/app/services/espn_data.py` (Liga MX, Premier League, LaLiga, Serie A, Bundesliga, Ligue 1, Eredivisie, Primeira Liga, MLS y competiciones UEFA/FIFA). Se pueden consultar todas en una fecha o limitar la consulta con `league_slug`.

- `GET /api/v1/football/matches?date=YYYY-MM-DD&source=espn`
- `GET /api/v1/football/matches?date=YYYY-MM-DD&source=espn&league_slug=eng.1`
- `POST /api/v1/football/predict/espn`

La predicción ESPN obtiene los dos equipos del resumen del evento y recupera hasta diez partidos finalizados por equipo desde el calendario de ESPN. El modelo de goles solo se calcula si existen diez partidos verificables para cada equipo. La referencia de goles de liga se identifica expresamente como una media combinada de las muestras recientes de ambos equipos; no se presenta como media oficial de toda la competición.

Los mercados colectivos de tiros, tiros a puerta, córners y tarjetas solo se calculan cuando las estadísticas aparecen en los resúmenes/eventos de ESPN y alcanzan el mínimo de diez observaciones. Los mercados individuales de tiros a puerta y el ajuste por árbitro permanecen no disponibles mientras no exista historial ESPN verificable suficiente para esos datos. No se sustituyen datos ausentes por ceros ni por valores inventados.

La pantalla de análisis se abre al tocar un partido y solicita automáticamente el análisis al backend. Se retiraron los campos manuales de promedios y los identificadores API-Football de esa pantalla.

