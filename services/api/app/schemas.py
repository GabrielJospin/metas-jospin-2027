from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field


class AssetGroupCreate(BaseModel):
    group_name: str = Field(..., min_length=2, max_length=80)
    nature: Literal["ATIVO", "PASSIVO"] = "ATIVO"
    default_currency: Literal["BRL", "USD", "EUR"] = "BRL"
    color_hex: str = "#10b981"
    display_order: Optional[int] = None


class BalanceAccountCreate(BaseModel):
    group_id: str
    account_name: str = Field(..., min_length=2, max_length=80)
    institution: Optional[str] = "Corretora Principal"
    currency: Literal["BRL", "USD", "EUR"] = "BRL"
    display_order: Optional[int] = None


class SnapshotEntryInput(BaseModel):
    account_id: str
    amount_original: float
    notes: Optional[str] = None


class BalanceSnapshotBatchCreate(BaseModel):
    competence_month: str = Field(..., pattern=r"^\d{4}-\d{2}-01$")
    fx_usd_brl: float = Field(default=5.50, gt=0)
    fx_eur_brl: float = Field(default=6.00, gt=0)
    entries: list[SnapshotEntryInput]


class PLEntryUpsert(BaseModel):
    competence_month: str = Field(..., pattern=r"^\d{4}-\d{2}-01$")
    pl_group: Literal["RECEITA", "CUSTO"]
    pl_category: str = Field(..., min_length=2, max_length=80)
    amount_brl: float
    notes: Optional[str] = None


class GoalCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=140)
    category: Literal["FINANCEIRO", "SAUDE", "ESTUDO", "OUTROS"]
    period_type: Literal["ANUAL", "TRIMESTRAL", "CUSTOM"] = "ANUAL"
    start_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    metric_type: Literal["automatic_bq", "manual_checkin"] = "manual_checkin"
    metric_key: Optional[str] = None
    target_value: float
    current_value: float = 0.0
    unit: str = Field(..., min_length=1, max_length=24)
    direction: Literal["higher_is_better", "lower_is_better", "stay_under"] = "higher_is_better"
    notes: Optional[str] = None


class GoalUpdate(BaseModel):
    title: Optional[str] = None
    category: Optional[Literal["FINANCEIRO", "SAUDE", "ESTUDO", "OUTROS"]] = None
    period_type: Optional[Literal["ANUAL", "TRIMESTRAL", "CUSTOM"]] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    target_value: Optional[float] = None
    current_value: Optional[float] = None
    unit: Optional[str] = None
    direction: Optional[Literal["higher_is_better", "lower_is_better", "stay_under"]] = None
    notes: Optional[str] = None


class GoalCheckinCreate(BaseModel):
    checkin_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    value_delta: Optional[float] = None
    value_absolute: Optional[float] = None
    title: Optional[str] = None
    notes: Optional[str] = None
