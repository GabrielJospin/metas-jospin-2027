from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from .auth import AUTH_ENABLED, verify_request_auth
from .config import CORS_ORIGINS, DATA_BACKEND, GCP_PROJECT_ID
from .insights import generate_insights
from .repository import get_repository
from .schemas import (
    AssetGroupCreate,
    BalanceAccountCreate,
    BalanceSnapshotBatchCreate,
    GoalCheckinCreate,
    GoalCreate,
    GoalUpdate,
    PLEntryUpsert,
)

app = FastAPI(
    title="Metas Jospin API",
    version="1.1.0",
    description="API pessoal multi-ano para Metas, P&L Mensal, Balanço Patrimonial dinâmico e Insights IA.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS + ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

repo = get_repository()

# Todas as rotas de dados passam pelo middleware de autenticação Firebase
protected = APIRouter(prefix="/api", dependencies=[Depends(verify_request_auth)])


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "backend": DATA_BACKEND,
        "gcp_project_id": GCP_PROJECT_ID,
        "auth_enabled": AUTH_ENABLED,
    }


@protected.get("/dashboard/overview")
def dashboard_overview(year: Optional[int] = Query(default=None, ge=2020, le=2099)) -> dict:
    return repo.get_dashboard_overview(year=year)


@protected.get("/insights")
def get_insights(year: Optional[int] = Query(default=None, ge=2020, le=2099)) -> dict:
    ov = repo.get_dashboard_overview(year=year)
    target_year = ov["selected_year"]
    pl = repo.get_pl(year=target_year)
    bs = repo.get_balance_sheet()
    return generate_insights(year=target_year, overview=ov, pl=pl, bs=bs)


@protected.get("/pl")
def get_pl(year: Optional[int] = Query(default=None, ge=2020, le=2099)) -> dict:
    return repo.get_pl(year=year)


@protected.post("/pl/entries")
def upsert_pl_entry(payload: PLEntryUpsert) -> dict:
    return repo.upsert_pl_entry(payload)


@protected.get("/balance-sheet")
def get_balance_sheet() -> dict:
    return repo.get_balance_sheet()


@protected.get("/balance-sheet/groups")
def list_asset_groups() -> list[dict]:
    return repo.list_asset_groups()


@protected.post("/balance-sheet/groups", status_code=201)
def create_asset_group(payload: AssetGroupCreate) -> dict:
    return repo.create_asset_group(payload)


@protected.post("/balance-sheet/accounts", status_code=201)
def create_balance_account(payload: BalanceAccountCreate) -> dict:
    try:
        return repo.create_balance_account(payload)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@protected.post("/balance-sheet/snapshots")
def upsert_balance_snapshots(payload: BalanceSnapshotBatchCreate) -> dict:
    return repo.upsert_balance_snapshots(payload)


@protected.get("/goals")
def list_goals(
    category: Optional[str] = Query(default=None),
    period_type: Optional[str] = Query(default=None),
) -> list[dict]:
    return repo.list_goals(category=category, period_type=period_type)


@protected.post("/goals", status_code=201)
def create_goal(payload: GoalCreate) -> dict:
    return repo.create_goal(payload)


@protected.patch("/goals/{goal_id}")
def update_goal(goal_id: str, payload: GoalUpdate) -> dict:
    try:
        return repo.update_goal(goal_id, payload)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@protected.delete("/goals/{goal_id}", status_code=204)
def delete_goal(goal_id: str) -> None:
    try:
        repo.delete_goal(goal_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@protected.post("/goals/{goal_id}/checkins", status_code=201)
def add_goal_checkin(goal_id: str, payload: GoalCheckinCreate) -> dict:
    try:
        return repo.add_goal_checkin(goal_id, payload)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


app.include_router(protected)
