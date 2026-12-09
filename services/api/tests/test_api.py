from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "services" / "api"))
sys.path.insert(0, str(ROOT / "data" / "migration"))

from fastapi.testclient import TestClient  # noqa: E402
from app import main  # noqa: E402
from app.repository import LocalSQLiteRepository, compute_goal_progress  # noqa: E402
import migrate_2026  # noqa: E402


def run_tests() -> None:
    seed_path = ROOT / "data" / "migration" / "seed_example.json"
    with seed_path.open("r", encoding="utf-8") as f:
        seed = json.load(f)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_db = Path(tmpdir) / "test.db"
        rows = migrate_2026.build_rows(seed)
        migrate_2026.migrate_to_sqlite(tmp_db, rows)

        main.repo = LocalSQLiteRepository(db_path=tmp_db)
        client = TestClient(main.app)

        # 1. Health
        r = client.get("/api/health")
        assert r.status_code == 200, r.text

        # 2. P&L (dados fictícios do seed_example.json)
        r = client.get("/api/pl?year=2026")
        assert r.status_code == 200, r.text
        totals = r.json()["totals"]
        assert totals["net_revenue"] == 20000.0, totals
        assert totals["costs"] == -9000.0, totals
        assert totals["ebitda"] == 11000.0, totals

        # 3. Balanço Patrimonial (conversão USD -> BRL: 12000 + 1000*5.6 - 1600 = 16000)
        r = client.get("/api/balance-sheet")
        assert r.status_code == 200, r.text
        latest = r.json()["latest"]
        assert latest["competence_month"] == "2026-02-01"
        assert abs(latest["net_worth_brl"] - 16000.0) < 0.01, latest

        # 4. Criar novo Grupo de Ativos dinamicamente + Nova Conta + Snapshot
        r = client.post(
            "/api/balance-sheet/groups",
            json={
                "group_name": "Criptoativos",
                "nature": "ATIVO",
                "default_currency": "USD",
                "color_hex": "#8b5cf6",
            },
        )
        assert r.status_code == 201, r.text
        gid = r.json()["group_id"]

        r = client.post(
            "/api/balance-sheet/accounts",
            json={
                "group_id": gid,
                "account_name": "Bitcoin",
                "institution": "Hardware Wallet",
                "currency": "USD",
            },
        )
        assert r.status_code == 201, r.text
        aid = r.json()["account_id"]

        r = client.post(
            "/api/balance-sheet/snapshots",
            json={
                "competence_month": "2026-03-01",
                "fx_usd_brl": 5.50,
                "fx_eur_brl": 6.00,
                "entries": [{"account_id": aid, "amount_original": 1000.0}],
            },
        )
        assert r.status_code == 200, r.text

        # 5. Regra stay_under (teto de orçamento)
        g_ok = compute_goal_progress({"target_value": 10000, "current_value": 8000, "direction": "stay_under"})
        assert g_ok["achieved"] is True and g_ok["progress_pct"] == 100.0 and g_ok["usage_pct"] == 80.0
        g_over = compute_goal_progress({"target_value": 10000, "current_value": 12000, "direction": "stay_under"})
        assert g_over["achieved"] is False and g_over["progress_pct"] == 80.0 and g_over["usage_pct"] == 120.0

        # 6. Criar meta e check-in
        r = client.post(
            "/api/goals",
            json={
                "title": "Certificação Cloud",
                "category": "ESTUDO",
                "period_type": "TRIMESTRAL",
                "start_date": "2027-01-01",
                "end_date": "2027-03-31",
                "metric_type": "manual_checkin",
                "target_value": 1,
                "current_value": 0,
                "unit": "certificado",
                "direction": "higher_is_better",
            },
        )
        assert r.status_code == 201, r.text
        goal_id = r.json()["goal_id"]

        r = client.post(
            f"/api/goals/{goal_id}/checkins",
            json={"checkin_date": "2027-02-15", "value_delta": 1, "title": "Concluído"},
        )
        assert r.status_code == 201, r.text
        assert r.json()["goal"]["achieved"] is True

        print("[PASS] Todos os testes de integração da API passaram com sucesso!")


if __name__ == "__main__":
    run_tests()
