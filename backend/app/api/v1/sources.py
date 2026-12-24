from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.auth import require_auth
from app.services.public_sources import (
    get_catalog,
    sync_source,
    PublicSourceError,
)

router = APIRouter(
    prefix="/football/sources",
    tags=["Football Data Sources"],
    dependencies=[Depends(require_auth)],
)


@router.get("/catalog")
def public_sources_catalog():
    return get_catalog()


@router.get("/sync")
def sync_public_source(
    source: str = Query(..., min_length=3),
    competition: str | None = None,
    season: str | None = None,
    dataset: str | None = None,
    match_id: str | None = None,
    url: str | None = None,
):
    try:
        return sync_source(
            source,
            competition=competition,
            season=season,
            dataset=dataset,
            match_id=match_id,
            url=url,
        )
    except PublicSourceError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Error recuperando datos de {source}: {exc}",
        )
