from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load_module(name: str, file_path: Path):
    spec = importlib.util.spec_from_file_location(name, file_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def run_tests() -> None:
    # 1. Testar mapeamento do Pierre Finance
    sys.path.insert(0, str(ROOT / "services" / "sync-pierre"))
    pierre_mapper = load_module("pierre_mapper", ROOT / "services" / "sync-pierre" / "mapper.py")
    pierre_main = load_module("pierre_main", ROOT / "services" / "sync-pierre" / "main.py")

    assert pierre_mapper.map_pierre_transaction("Salário", "Empresa XYZ", 15000.0) == ("RECEITA", "Salário")
    assert pierre_mapper.map_pierre_transaction("Supermercado", "Pão de Açúcar", -420.5) == ("CUSTO", "Alimentação")
    assert pierre_mapper.map_pierre_transaction("Transferência", "Pagamento de fatura cartão", -3200.0)[0] == "IGNORAR"
    assert pierre_mapper.map_pierre_transaction(
        "Streaming",
        "Netflix",
        -55.9,
        firestore_overrides={"Streaming": {"pl_group": "CUSTO", "pl_category": "Lazer"}},
    ) == ("CUSTO", "Lazer")

    norm_tx = pierre_main.normalize_transaction(
        {
            "id": "tx_123",
            "date": "2027-01-10T12:00:00Z",
            "amount": 180.0,
            "type": "DEBIT",
            "category": {"name": "Transporte"},
            "description": "Uber Aeroporto",
            "account": {"id": "acc_1", "name": "Nubank"},
        },
        overrides={},
    )
    assert norm_tx is not None
    assert norm_tx["amount_brl"] == -180.0
    assert norm_tx["pl_group"] == "CUSTO"
    assert norm_tx["pl_category"] == "Transporte"
    assert norm_tx["competence_month"] == "2027-01-01"

    # 2. Testar normalização do Strava (Zepp/Amazfit)
    strava_main = load_module("strava_main", ROOT / "services" / "sync-strava" / "main.py")
    act_gym = strava_main.normalize_activity(
        {
            "id": 987654321,
            "name": "Treino B - Costas e Bíceps",
            "sport_type": "WeightTraining",
            "start_date_local": "2027-01-12T07:30:00Z",
            "moving_time": 3600,
            "calories": 420,
            "average_heartrate": 132.4,
        },
        gym_sports=strava_main.DEFAULT_GYM_SPORTS,
    )
    assert act_gym["counts_as_gym"] is True
    assert act_gym["duration_minutes"] == 60.0
    assert act_gym["workout_date"] == "2027-01-12"

    act_run = strava_main.normalize_activity(
        {
            "id": 987654322,
            "name": "Corrida no Parque",
            "sport_type": "Run",
            "start_date_local": "2027-01-13T07:00:00Z",
            "moving_time": 1800,
        },
        gym_sports=strava_main.DEFAULT_GYM_SPORTS,
    )
    assert act_run["counts_as_gym"] is False

    print("[PASS] Todos os testes unitários dos conectores Pierre e Strava passaram!")


if __name__ == "__main__":
    run_tests()
