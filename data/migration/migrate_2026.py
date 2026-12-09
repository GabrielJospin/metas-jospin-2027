#!/usr/bin/env python3
"""
Migração do histórico 2026 (Planilha Google Sheets -> BigQuery / SQLite Local).

Uso:
  python3 data/migration/migrate_2026.py --target local
  python3 data/migration/migrate_2026.py --target bigquery --project metas-jospin --dataset metas_jospin
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
SEED_PATH = ROOT_DIR / "data" / "migration" / "seed_2026.json"
DEFAULT_SQLITE_PATH = ROOT_DIR / "data" / "local_dev.db"


def load_seed() -> dict:
    with SEED_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def build_rows(seed: dict) -> dict[str, list[dict]]:
    now_iso = datetime.now(timezone.utc).isoformat()
    months: list[str] = seed["months"]
    fx_usd: list[float] = seed["fx_usd_brl"]

    group_by_id = {g["group_id"]: g for g in seed["asset_groups"]}

    dim_asset_groups = [
        {
            "group_id": g["group_id"],
            "group_name": g["group_name"],
            "nature": g["nature"],
            "default_currency": g["default_currency"],
            "color_hex": g["color_hex"],
            "display_order": g["display_order"],
            "is_active": True,
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        for g in seed["asset_groups"]
    ]

    dim_balance_accounts = [
        {
            "account_id": a["account_id"],
            "group_id": a["group_id"],
            "account_name": a["account_name"],
            "institution": a.get("institution"),
            "currency": a["currency"],
            "display_order": a["display_order"],
            "is_active": True,
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        for a in seed["balance_accounts"]
    ]

    dim_fx_rates = [
        {
            "competence_month": m,
            "currency": "USD",
            "rate_brl": round(rate, 4),
            "source": "migracao_2026",
            "updated_at": now_iso,
        }
        for m, rate in zip(months, fx_usd)
    ]

    fact_pl_manual_entries: list[dict] = []
    for item in seed["pl_entries"]:
        pl_group = item["pl_group"]
        pl_category = item["pl_category"]
        for m, val in zip(months, item["values_2026"]):
            if val == 0:
                continue
            slug = f"2026_{m[:7]}_{pl_group.lower()}_{pl_category.lower().replace(' ', '_')}"
            fact_pl_manual_entries.append(
                {
                    "entry_id": slug,
                    "competence_month": m,
                    "pl_group": pl_group,
                    "pl_category": pl_category,
                    "amount_brl": round(float(val), 2),
                    "source": "migracao_2026",
                    "notes": "Migrado da planilha 2026",
                    "updated_at": now_iso,
                }
            )

    fact_balance_sheet_monthly: list[dict] = []
    for acc in seed["balance_accounts"]:
        group = group_by_id[acc["group_id"]]
        currency = acc["currency"]
        for idx, (m, val) in enumerate(zip(months, acc["values_2026"])):
            fx = 1.0 if currency == "BRL" else float(fx_usd[idx])
            amount_orig = round(float(val), 2)
            amount_brl = round(amount_orig * fx, 2)
            fact_balance_sheet_monthly.append(
                {
                    "snapshot_id": f"{m[:7]}_{acc['account_id']}",
                    "competence_month": m,
                    "group_id": acc["group_id"],
                    "account_id": acc["account_id"],
                    "account_name": acc["account_name"],
                    "nature": group["nature"],
                    "currency": currency,
                    "amount_original": amount_orig,
                    "fx_rate_brl": round(fx, 4),
                    "amount_brl": amount_brl,
                    "notes": "Migrado da planilha 2026 (USD convertido corretamente para BRL)",
                    "updated_at": now_iso,
                }
            )

    return {
        "dim_asset_groups": dim_asset_groups,
        "dim_balance_accounts": dim_balance_accounts,
        "dim_fx_rates": dim_fx_rates,
        "fact_pl_manual_entries": fact_pl_manual_entries,
        "fact_balance_sheet_monthly": fact_balance_sheet_monthly,
        "initial_goals_2027": seed["initial_goals_2027"],
    }


def migrate_to_sqlite(db_path: Path, rows: dict[str, list[dict]]) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS dim_asset_groups (
          group_id TEXT PRIMARY KEY,
          group_name TEXT NOT NULL,
          nature TEXT NOT NULL,
          default_currency TEXT NOT NULL DEFAULT 'BRL',
          color_hex TEXT DEFAULT '#10b981',
          display_order INTEGER NOT NULL DEFAULT 100,
          is_active INTEGER NOT NULL DEFAULT 1,
          created_at TEXT,
          updated_at TEXT
        );

        CREATE TABLE IF NOT EXISTS dim_balance_accounts (
          account_id TEXT PRIMARY KEY,
          group_id TEXT NOT NULL,
          account_name TEXT NOT NULL,
          institution TEXT,
          currency TEXT NOT NULL DEFAULT 'BRL',
          display_order INTEGER NOT NULL DEFAULT 100,
          is_active INTEGER NOT NULL DEFAULT 1,
          created_at TEXT,
          updated_at TEXT
        );

        CREATE TABLE IF NOT EXISTS dim_fx_rates (
          competence_month TEXT NOT NULL,
          currency TEXT NOT NULL,
          rate_brl REAL NOT NULL,
          source TEXT,
          updated_at TEXT,
          PRIMARY KEY (competence_month, currency)
        );

        CREATE TABLE IF NOT EXISTS fact_pl_manual_entries (
          entry_id TEXT PRIMARY KEY,
          competence_month TEXT NOT NULL,
          pl_group TEXT NOT NULL,
          pl_category TEXT NOT NULL,
          amount_brl REAL NOT NULL,
          source TEXT NOT NULL,
          notes TEXT,
          updated_at TEXT
        );

        CREATE TABLE IF NOT EXISTS fact_balance_sheet_monthly (
          snapshot_id TEXT PRIMARY KEY,
          competence_month TEXT NOT NULL,
          group_id TEXT NOT NULL,
          account_id TEXT NOT NULL,
          account_name TEXT NOT NULL,
          nature TEXT NOT NULL,
          currency TEXT NOT NULL,
          amount_original REAL NOT NULL,
          fx_rate_brl REAL NOT NULL,
          amount_brl REAL NOT NULL,
          notes TEXT,
          updated_at TEXT
        );

        CREATE TABLE IF NOT EXISTS goals (
          goal_id TEXT PRIMARY KEY,
          title TEXT NOT NULL,
          category TEXT NOT NULL,
          period_type TEXT NOT NULL,
          start_date TEXT NOT NULL,
          end_date TEXT NOT NULL,
          metric_type TEXT NOT NULL,
          metric_key TEXT,
          target_value REAL NOT NULL,
          current_value REAL NOT NULL DEFAULT 0,
          unit TEXT NOT NULL,
          direction TEXT NOT NULL DEFAULT 'higher_is_better',
          notes TEXT,
          created_at TEXT,
          updated_at TEXT
        );

        CREATE TABLE IF NOT EXISTS fact_goal_checkins (
          checkin_id TEXT PRIMARY KEY,
          goal_id TEXT NOT NULL,
          category TEXT NOT NULL,
          checkin_date TEXT NOT NULL,
          value_delta REAL,
          value_absolute REAL,
          title TEXT,
          notes TEXT,
          created_at TEXT
        );
        """
    )

    cur.executemany(
        """
        INSERT OR REPLACE INTO dim_asset_groups
        (group_id, group_name, nature, default_currency, color_hex, display_order, is_active, created_at, updated_at)
        VALUES (:group_id, :group_name, :nature, :default_currency, :color_hex, :display_order, 1, :created_at, :updated_at)
        """,
        rows["dim_asset_groups"],
    )

    cur.executemany(
        """
        INSERT OR REPLACE INTO dim_balance_accounts
        (account_id, group_id, account_name, institution, currency, display_order, is_active, created_at, updated_at)
        VALUES (:account_id, :group_id, :account_name, :institution, :currency, :display_order, 1, :created_at, :updated_at)
        """,
        rows["dim_balance_accounts"],
    )

    cur.executemany(
        """
        INSERT OR REPLACE INTO dim_fx_rates
        (competence_month, currency, rate_brl, source, updated_at)
        VALUES (:competence_month, :currency, :rate_brl, :source, :updated_at)
        """,
        rows["dim_fx_rates"],
    )

    cur.executemany(
        """
        INSERT OR REPLACE INTO fact_pl_manual_entries
        (entry_id, competence_month, pl_group, pl_category, amount_brl, source, notes, updated_at)
        VALUES (:entry_id, :competence_month, :pl_group, :pl_category, :amount_brl, :source, :notes, :updated_at)
        """,
        rows["fact_pl_manual_entries"],
    )

    cur.executemany(
        """
        INSERT OR REPLACE INTO fact_balance_sheet_monthly
        (snapshot_id, competence_month, group_id, account_id, account_name, nature, currency, amount_original, fx_rate_brl, amount_brl, notes, updated_at)
        VALUES (:snapshot_id, :competence_month, :group_id, :account_id, :account_name, :nature, :currency, :amount_original, :fx_rate_brl, :amount_brl, :notes, :updated_at)
        """,
        rows["fact_balance_sheet_monthly"],
    )

    now_iso = datetime.now(timezone.utc).isoformat()
    for g in rows["initial_goals_2027"]:
        cur.execute(
            """
            INSERT OR IGNORE INTO goals
            (goal_id, title, category, period_type, start_date, end_date, metric_type, metric_key, target_value, current_value, unit, direction, notes, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                g["goal_id"],
                g["title"],
                g["category"],
                g["period_type"],
                g["start_date"],
                g["end_date"],
                g["metric_type"],
                g.get("metric_key"),
                g["target_value"],
                g["current_value"],
                g["unit"],
                g["direction"],
                g.get("notes"),
                now_iso,
                now_iso,
            ),
        )

    conn.commit()
    conn.close()
    print(f"[OK] SQLite local populado em: {db_path}")
    print(f"     - {len(rows['dim_asset_groups'])} grupos de ativos/passivos")
    print(f"     - {len(rows['dim_balance_accounts'])} contas patrimoniais")
    print(f"     - {len(rows['fact_pl_manual_entries'])} lançamentos de P&L 2026")
    print(f"     - {len(rows['fact_balance_sheet_monthly'])} snapshots mensais de balanço 2026")
    print(f"     - {len(rows['initial_goals_2027'])} metas iniciais 2027")


def migrate_to_bigquery_via_cli(project_id: str, dataset_id: str, rows: dict[str, list[dict]]) -> None:
    import subprocess
    import tempfile

    tables = [
        "dim_asset_groups",
        "dim_balance_accounts",
        "dim_fx_rates",
        "fact_pl_manual_entries",
        "fact_balance_sheet_monthly",
    ]
    with tempfile.TemporaryDirectory() as tmpdir:
        for table_name in tables:
            ndjson_path = Path(tmpdir) / f"{table_name}.ndjson"
            with ndjson_path.open("w", encoding="utf-8") as f:
                for row in rows[table_name]:
                    f.write(json.dumps(row, ensure_ascii=False) + "\n")
            table_ref = f"{project_id}:{dataset_id}.{table_name}"
            cmd = [
                "bq",
                f"--project_id={project_id}",
                "--location=southamerica-east1",
                "load",
                "--replace",
                "--source_format=NEWLINE_DELIMITED_JSON",
                table_ref,
                str(ndjson_path),
            ]
            subprocess.run(cmd, check=True)
            print(f"[OK] BigQuery {table_ref}: {len(rows[table_name])} registros carregados via bq load (custo R$ 0).")


def migrate_to_bigquery(project_id: str, dataset_id: str, rows: dict[str, list[dict]]) -> None:
    try:
        from google.auth.exceptions import DefaultCredentialsError
        from google.cloud import bigquery

        client = bigquery.Client(project=project_id)
    except (ImportError, DefaultCredentialsError):
        print("[INFO] ADC não configurado; usando 'bq load' (credencial do gcloud auth login)...")
        migrate_to_bigquery_via_cli(project_id, dataset_id, rows)
        return

    tables = [
        "dim_asset_groups",
        "dim_balance_accounts",
        "dim_fx_rates",
        "fact_pl_manual_entries",
        "fact_balance_sheet_monthly",
    ]
    for table_name in tables:
        table_ref = f"{project_id}.{dataset_id}.{table_name}"
        job_config = bigquery.LoadJobConfig(
            write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
            source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
        )
        load_job = client.load_table_from_json(rows[table_name], table_ref, job_config=job_config)
        load_job.result()
        print(f"[OK] BigQuery {table_ref}: {len(rows[table_name])} registros carregados (batch load, custo R$ 0).")


def seed_firestore_goals(project_id: str, goals: list[dict]) -> None:
    from google.cloud import firestore

    client = firestore.Client(project=project_id)
    now_iso = datetime.now(timezone.utc).isoformat()
    created = 0
    for g in goals:
        ref = client.collection("goals").document(g["goal_id"])
        if ref.get().exists:
            continue
        ref.set(
            {
                **g,
                "recent_checkins": [],
                "created_at": now_iso,
                "updated_at": now_iso,
            }
        )
        created += 1
    print(f"[OK] Firestore ({project_id}): {created} metas iniciais criadas ({len(goals) - created} já existiam).")


def main() -> None:
    parser = argparse.ArgumentParser(description="Migra dados 2026 para SQLite local, BigQuery ou Firestore.")
    parser.add_argument("--target", choices=["local", "bigquery", "firestore", "gcp-all"], default="local")
    parser.add_argument("--project", default="metas-jospin")
    parser.add_argument("--dataset", default="metas_jospin")
    parser.add_argument("--db-path", type=Path, default=DEFAULT_SQLITE_PATH)
    args = parser.parse_args()

    seed = load_seed()
    rows = build_rows(seed)

    if args.target == "local":
        migrate_to_sqlite(args.db_path, rows)
    elif args.target == "bigquery":
        migrate_to_bigquery(args.project, args.dataset, rows)
    elif args.target == "firestore":
        seed_firestore_goals(args.project, rows["initial_goals_2027"])
    elif args.target == "gcp-all":
        migrate_to_bigquery(args.project, args.dataset, rows)
        seed_firestore_goals(args.project, rows["initial_goals_2027"])


if __name__ == "__main__":
    main()
