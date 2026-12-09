from __future__ import annotations

import sys
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "services" / "api"))

from app.gcp_repository import GCPRepository  # noqa: E402
from app.schemas import (  # noqa: E402
    AssetGroupCreate,
    BalanceAccountCreate,
    BalanceSnapshotBatchCreate,
    GoalCheckinCreate,
    GoalCreate,
    GoalUpdate,
    PLEntryUpsert,
    SnapshotEntryInput,
)


class FakeRow(dict):
    pass


class FakeQueryJob:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self._rows = [FakeRow(r) for r in rows]

    def result(self) -> list[FakeRow]:
        return self._rows


class FakeBigQueryClient:
    def __init__(self) -> None:
        self.queries: list[str] = []

    def query(self, sql: str, job_config: Any = None) -> FakeQueryJob:
        self.queries.append(sql)
        if "EXTRACT(YEAR FROM competence_month)" in sql:
            return FakeQueryJob([{"yr": 2026}])
        if "FROM `metas-jospin.metas_jospin.v_pl_by_category`" in sql:
            return FakeQueryJob(
                [
                    {
                        "competence_month": date(2026, 11, 1),
                        "pl_group": "RECEITA",
                        "pl_category": "Salário",
                        "total_brl": Decimal("15000.00"),
                    },
                    {
                        "competence_month": date(2026, 11, 1),
                        "pl_group": "CUSTO",
                        "pl_category": "Moradia",
                        "total_brl": Decimal("-3000.00"),
                    },
                ]
            )
        if "SELECT COALESCE(MAX(display_order), 0)" in sql:
            return FakeQueryJob([{"max_ord": 40}])
        if "SELECT group_id FROM `metas-jospin.metas_jospin.dim_asset_groups` WHERE group_id" in sql:
            # Simula grupo existente quando cria conta, inexistente quando cria grupo novo
            param_val = job_config.query_parameters[0].value if job_config and job_config.query_parameters else ""
            if param_val == "ativos_nacionais":
                return FakeQueryJob([{"group_id": "ativos_nacionais"}])
            return FakeQueryJob([])
        if "SELECT account_id FROM `metas-jospin.metas_jospin.dim_balance_accounts` WHERE account_id" in sql:
            return FakeQueryJob([])
        if "FROM `metas-jospin.metas_jospin.dim_asset_groups`" in sql and "WHERE is_active = TRUE" in sql:
            return FakeQueryJob(
                [
                    {
                        "group_id": "ativos_nacionais",
                        "group_name": "Ativos Nacionais",
                        "nature": "ATIVO",
                        "default_currency": "BRL",
                        "color_hex": "#10b981",
                        "display_order": 10,
                        "is_active": True,
                    }
                ]
            )
        if "FROM `metas-jospin.metas_jospin.dim_balance_accounts`" in sql and "JOIN" in sql:
            return FakeQueryJob(
                [
                    {
                        "account_id": "tesouro_direto",
                        "group_id": "ativos_nacionais",
                        "account_name": "Tesouro Direto",
                        "currency": "BRL",
                        "nature": "ATIVO",
                    }
                ]
            )
        if "FROM `metas-jospin.metas_jospin.dim_balance_accounts`" in sql:
            return FakeQueryJob(
                [
                    {
                        "account_id": "tesouro_direto",
                        "group_id": "ativos_nacionais",
                        "account_name": "Tesouro Direto",
                        "institution": "Corretora Principal",
                        "currency": "BRL",
                        "display_order": 10,
                        "is_active": True,
                    }
                ]
            )
        if "FROM `metas-jospin.metas_jospin.fact_balance_sheet_monthly`" in sql:
            return FakeQueryJob(
                [
                    {
                        "competence_month": date(2026, 11, 1),
                        "group_id": "ativos_nacionais",
                        "account_id": "tesouro_direto",
                        "account_name": "Tesouro Direto",
                        "nature": "ATIVO",
                        "currency": "BRL",
                        "amount_original": Decimal("100000.00"),
                        "fx_rate_brl": Decimal("1.0"),
                        "amount_brl": Decimal("100000.00"),
                    }
                ]
            )
        if "FROM `metas-jospin.metas_jospin.dim_fx_rates`" in sql:
            return FakeQueryJob(
                [{"competence_month": date(2026, 11, 1), "currency": "USD", "rate_brl": Decimal("5.57")}]
            )
        if "FROM `metas-jospin.metas_jospin.v_financial_indicators`" in sql:
            return FakeQueryJob(
                [
                    {
                        "competence_month": date(2026, 11, 1),
                        "total_assets_brl": Decimal("100000.00"),
                        "total_liabilities_brl": Decimal("0.00"),
                        "net_worth_brl": Decimal("100000.00"),
                        "monthly_delta_brl": Decimal("5000.00"),
                        "monthly_delta_pct": Decimal("0.05"),
                        "solvency_ratio": None,
                        "ebitda_to_net_pat": Decimal("2.4"),
                        "costs_to_pat": Decimal("-0.03"),
                        "roe_monthly": Decimal("0.05"),
                        "ebitda_to_net_pat_12m": Decimal("2.4"),
                        "costs_to_pat_12m": Decimal("-0.03"),
                        "roe_12m": Decimal("0.05"),
                        "ebitda": Decimal("12000.00"),
                        "costs": Decimal("-3000.00"),
                    }
                ]
            )
        if "SELECT net_worth_brl FROM `metas-jospin.metas_jospin.v_balance_sheet_monthly`" in sql:
            return FakeQueryJob([{"net_worth_brl": Decimal("235907.24")}])
        if "SELECT year, SUM(ebitda)" in sql:
            return FakeQueryJob([{"year": 2027, "total_ebitda": Decimal("12000.00"), "total_costs": Decimal("3000.00")}])
        if "FROM `metas-jospin.metas_jospin.fact_workouts`" in sql:
            return FakeQueryJob([{"yr": 2027, "sessions": 42}])
        return FakeQueryJob([])


class FakeDocSnap:
    def __init__(self, doc_id: str, data: dict[str, Any] | None) -> None:
        self.id = doc_id
        self._data = data
        self.exists = data is not None

    def to_dict(self) -> dict[str, Any]:
        return dict(self._data or {})


class FakeDocRef:
    def __init__(self, store: dict[str, dict[str, Any]], doc_id: str) -> None:
        self._store = store
        self._id = doc_id
        self._subcollections: dict[str, dict[str, dict[str, Any]]] = {}

    def get(self) -> FakeDocSnap:
        return FakeDocSnap(self._id, self._store.get(self._id))

    def set(self, data: dict[str, Any]) -> None:
        self._store[self._id] = dict(data)

    def update(self, data: dict[str, Any]) -> None:
        self._store[self._id].update(data)

    def delete(self) -> None:
        self._store.pop(self._id, None)

    def collection(self, name: str) -> "FakeCollection":
        self._subcollections.setdefault(name, {})
        return FakeCollection(self._subcollections[name])


class FakeCollection:
    def __init__(self, store: dict[str, dict[str, Any]]) -> None:
        self._store = store

    def document(self, doc_id: str) -> FakeDocRef:
        return FakeDocRef(self._store, doc_id)

    def stream(self) -> list[FakeDocSnap]:
        return [FakeDocSnap(k, v) for k, v in self._store.items()]


class FakeFirestoreClient:
    def __init__(self) -> None:
        self._collections: dict[str, dict[str, dict[str, Any]]] = {}

    def collection(self, name: str) -> FakeCollection:
        self._collections.setdefault(name, {})
        return FakeCollection(self._collections[name])


def run_tests() -> None:
    bq = FakeBigQueryClient()
    fs = FakeFirestoreClient()
    repo = GCPRepository(project_id="metas-jospin", dataset_id="metas_jospin", bq_client=bq, fs_client=fs)

    # 1. P&L leitura e escrita
    pl = repo.get_pl(2026)
    assert pl["totals"]["net_revenue"] == 15000.0
    assert pl["totals"]["costs"] == -3000.0
    assert pl["totals"]["ebitda"] == 12000.0

    saved_pl = repo.upsert_pl_entry(
        PLEntryUpsert(competence_month="2026-12-01", pl_group="CUSTO", pl_category="Lazer", amount_brl=250.0)
    )
    assert saved_pl["amount_brl"] == -250.0

    # 2. Grupos dinâmicos, contas e snapshots
    grp = repo.create_asset_group(
        AssetGroupCreate(group_name="Criptoativos", nature="ATIVO", default_currency="USD", color_hex="#8b5cf6")
    )
    assert grp["group_id"] == "criptoativos"
    assert grp["display_order"] == 50

    acc = repo.create_balance_account(
        BalanceAccountCreate(group_id="ativos_nacionais", account_name="LCI", currency="BRL")
    )
    assert acc["account_id"] == "lci"

    snap_res = repo.upsert_balance_snapshots(
        BalanceSnapshotBatchCreate(
            competence_month="2026-12-01",
            fx_usd_brl=5.60,
            fx_eur_brl=6.10,
            entries=[SnapshotEntryInput(account_id="tesouro_direto", amount_original=105000.0)],
        )
    )
    assert snap_res["saved_accounts"] == 1

    bs = repo.get_balance_sheet()
    assert bs["latest"]["net_worth_brl"] == 100000.0

    # 3. Metas Firestore + sincronização automática de métricas BQ + check-in
    g_auto = repo.create_goal(
        GoalCreate(
            title="Academia 2027",
            category="SAUDE",
            period_type="ANUAL",
            start_date="2027-01-01",
            end_date="2027-12-31",
            metric_type="automatic_bq",
            metric_key="gym_sessions",
            target_value=180,
            current_value=0,
            unit="treinos",
        )
    )
    g_manual = repo.create_goal(
        GoalCreate(
            title="Ler 12 livros",
            category="ESTUDO",
            period_type="ANUAL",
            start_date="2027-01-01",
            end_date="2027-12-31",
            metric_type="manual_checkin",
            target_value=12,
            current_value=0,
            unit="livros",
        )
    )

    goals = repo.list_goals()
    gym_goal = [g for g in goals if g["goal_id"] == g_auto["goal_id"]][0]
    assert gym_goal["current_value"] == 42, gym_goal

    chk = repo.add_goal_checkin(
        g_manual["goal_id"],
        GoalCheckinCreate(checkin_date="2027-01-15", value_delta=2, title="2 livros lidos"),
    )
    assert chk["goal"]["current_value"] == 2.0

    upd = repo.update_goal(g_manual["goal_id"], GoalUpdate(target_value=10))
    assert upd["target_value"] == 10

    ov = repo.get_dashboard_overview(year=2027)
    assert ov["backend_mode"] == "gcp"
    assert ov["selected_year"] == 2027
    assert len(ov["goals"]) == 2

    repo.delete_goal(g_manual["goal_id"])
    assert len(repo.list_goals()) == 1

    print(f"[PASS] Todos os testes do GCPRepository passaram ({len(bq.queries)} queries BigQuery validadas)!")


if __name__ == "__main__":
    run_tests()
