#!/usr/bin/env python3
"""
Conector sync-pierre — Sincroniza transações da API do Pierre Finance (Open Finance)
para o BigQuery (`metas_jospin.raw_pierre_transactions`) via MERGE idempotente.

Credencial:
  - Variável de ambiente `PIERRE_API_KEY` (ex: sk-...) OU
  - Google Secret Manager: secret `pierre-api-key` no projeto `metas-jospin`.

Uso:
  PIERRE_API_KEY="sk-..." python main.py --days 45 --dry-run
  PIERRE_API_KEY="sk-..." python main.py --start-date 2027-01-01
"""

from __future__ import annotations

import argparse
import os
from datetime import date, timedelta
from typing import Any, Optional

import requests
from dotenv import load_dotenv
from google.cloud import bigquery, firestore

from mapper import map_pierre_transaction

load_dotenv()
PIERRE_BASE_URL = os.getenv("PIERRE_BASE_URL", "https://www.pierre.finance")
PIERRE_CUTOFF_DATE = os.getenv("PIERRE_CUTOFF_DATE", "2026-12-01")


def get_secret(project_id: str, secret_id: str, env_var: str) -> str:
    val = os.getenv(env_var)
    if val:
        return val.strip()
    from google.cloud import secretmanager

    client = secretmanager.SecretManagerServiceClient()
    name = f"projects/{project_id}/secrets/{secret_id}/versions/latest"
    response = client.access_secret_version(request={"name": name})
    return response.payload.data.decode("utf-8").strip()


def load_firestore_category_overrides(project_id: str) -> dict[str, dict]:
    try:
        fs = firestore.Client(project=project_id)
        return {doc.id: doc.to_dict() for doc in fs.collection("category_mappings").stream()}
    except Exception as exc:
        print(f"[WARN] Não foi possível ler category_mappings do Firestore ({exc}); usando mapa padrão.")
        return {}


def fetch_pierre_transactions(api_key: str, start_date: str, end_date: Optional[str] = None) -> list[dict[str, Any]]:
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
    }
    params: dict[str, Any] = {"startDate": start_date, "format": "raw"}
    if end_date:
        params["endDate"] = end_date

    # Endpoint oficial REST da Pierre Finance (docs.pierre.finance)
    url = f"{PIERRE_BASE_URL.rstrip('/')}/tools/api/get-transactions"
    resp = requests.get(url, headers=headers, params=params, timeout=30)
    resp.raise_for_status()
    payload = resp.json()

    if isinstance(payload, list):
        return payload
    for key in ("transactions", "data", "items", "results"):
        if isinstance(payload.get(key), list):
            return payload[key]
    return []


def normalize_transaction(
    raw: dict[str, Any],
    overrides: dict[str, dict],
) -> Optional[dict[str, Any]]:
    tx_id = str(raw.get("id") or raw.get("transactionId") or "")
    tx_date_raw = str(raw.get("date") or raw.get("transactionDate") or raw.get("postedAt") or "")[:10]
    if not tx_id or len(tx_date_raw) != 10:
        return None

    amount = float(raw.get("amount") or raw.get("amountBrl") or 0.0)
    tx_type = str(raw.get("type") or "").upper()
    if tx_type in ("DEBIT", "EXPENSE", "OUTFLOW") and amount > 0:
        amount = -amount

    pierre_cat = raw.get("category")
    if isinstance(pierre_cat, dict):
        pierre_cat = pierre_cat.get("name") or pierre_cat.get("id")

    description = raw.get("description") or raw.get("merchant") or raw.get("title") or ""
    account = raw.get("account") if isinstance(raw.get("account"), dict) else {}
    account_id = str(raw.get("account_id") or raw.get("accountId") or account.get("id") or "")
    account_name = str(raw.get("account_name") or raw.get("accountName") or account.get("name") or "")

    pl_group, pl_category = map_pierre_transaction(
        pierre_category=str(pierre_cat or ""),
        description=str(description),
        amount_brl=amount,
        firestore_overrides=overrides,
    )

    return {
        "transaction_id": tx_id,
        "account_id": account_id or None,
        "account_name": account_name or None,
        "transaction_date": tx_date_raw,
        "competence_month": f"{tx_date_raw[:7]}-01",
        "description": str(description)[:500],
        "amount_brl": round(amount, 2),
        "pierre_category": str(pierre_cat or "") or None,
        "pl_group": pl_group,
        "pl_category": pl_category,
    }


def merge_transactions_bq(
    project_id: str,
    dataset_id: str,
    rows: list[dict[str, Any]],
    window_start_date: str,
) -> int:
    """
    Sincronização idempotente em janela deslizante (padrão 30 dias):
    - Carrega as transações da janela em tabela temporária via batch load (custo R$ 0).
    - Executa um único MERGE na `raw_pierre_transactions`:
      * Atualiza transações existentes na janela (preservando `is_manual_override = TRUE`).
      * Insere novas transações.
      * Remove transações que desapareceram da API dentro da janela (ex: pendentes canceladas).
    """
    client = bigquery.Client(project=project_id)
    table = f"`{project_id}.{dataset_id}.raw_pierre_transactions`"
    staging_id = f"{project_id}.{dataset_id}._staging_pierre_sync"

    schema = [
        bigquery.SchemaField("transaction_id", "STRING", mode="REQUIRED"),
        bigquery.SchemaField("account_id", "STRING"),
        bigquery.SchemaField("account_name", "STRING"),
        bigquery.SchemaField("transaction_date", "DATE", mode="REQUIRED"),
        bigquery.SchemaField("competence_month", "DATE", mode="REQUIRED"),
        bigquery.SchemaField("description", "STRING"),
        bigquery.SchemaField("amount_brl", "NUMERIC", mode="REQUIRED"),
        bigquery.SchemaField("pierre_category", "STRING"),
        bigquery.SchemaField("pl_group", "STRING"),
        bigquery.SchemaField("pl_category", "STRING"),
    ]

    job_config = bigquery.LoadJobConfig(
        schema=schema,
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
        source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
    )
    client.load_table_from_json(rows, staging_id, job_config=job_config).result()

    sql = f"""
    MERGE {table} T
    USING `{staging_id}` S
    ON T.transaction_id = S.transaction_id
    WHEN MATCHED AND T.is_manual_override = FALSE THEN
      UPDATE SET
        account_id = S.account_id,
        account_name = S.account_name,
        transaction_date = S.transaction_date,
        competence_month = S.competence_month,
        description = S.description,
        amount_brl = S.amount_brl,
        pierre_category = S.pierre_category,
        pl_group = S.pl_group,
        pl_category = S.pl_category,
        ingested_at = CURRENT_TIMESTAMP()
    WHEN NOT MATCHED BY TARGET THEN
      INSERT (transaction_id, account_id, account_name, transaction_date, competence_month, description, amount_brl, pierre_category, pl_group, pl_category, is_manual_override, ingested_at)
      VALUES (S.transaction_id, S.account_id, S.account_name, S.transaction_date, S.competence_month, S.description, S.amount_brl, S.pierre_category, S.pl_group, S.pl_category, FALSE, CURRENT_TIMESTAMP())
    WHEN NOT MATCHED BY SOURCE
      AND T.transaction_date >= DATE(@window_start_date)
      AND T.is_manual_override = FALSE THEN
      DELETE
    """
    merge_cfg = bigquery.QueryJobConfig(
        query_parameters=[
            bigquery.ScalarQueryParameter("window_start_date", "STRING", window_start_date),
        ]
    )
    client.query(sql, job_config=merge_cfg).result()
    client.delete_table(staging_id, not_found_ok=True)
    return len(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Sincroniza transações do Pierre Finance para o BigQuery.")
    parser.add_argument("--days", type=int, default=30, help="Janela deslizante de dias (padrão: 30)")
    parser.add_argument("--start-date", help="Data inicial YYYY-MM-DD (sobrescreve --days)")
    parser.add_argument(
        "--cutoff-date",
        default=PIERRE_CUTOFF_DATE,
        help="Data mínima para não sobrepor histórico migrado da planilha (padrão: 2026-12-01)",
    )
    parser.add_argument("--project", default=os.getenv("GCP_PROJECT_ID", "metas-jospin"))
    parser.add_argument("--dataset", default=os.getenv("BQ_DATASET", "metas_jospin"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    raw_start = args.start_date or (date.today() - timedelta(days=args.days)).isoformat()
    start_date = max(raw_start, args.cutoff_date) if args.cutoff_date else raw_start

    api_key = get_secret(args.project, "pierre-api-key", "PIERRE_API_KEY")
    overrides = load_firestore_category_overrides(args.project)

    print(f"[PIERRE] Janela deslizante: buscando transações desde {start_date} (cutoff={args.cutoff_date})...")
    raw_items = fetch_pierre_transactions(api_key, start_date=start_date)
    normalized = [
        n
        for item in raw_items
        if (n := normalize_transaction(item, overrides)) is not None
        and n["transaction_date"] >= start_date
    ]
    print(f"[PIERRE] {len(normalized)} transações normalizadas (de {len(raw_items)} retornadas).")

    if args.dry_run:
        for sample in normalized[:10]:
            print("  ", sample)
        return

    count = merge_transactions_bq(args.project, args.dataset, normalized, window_start_date=start_date)
    print(f"[OK] {count} transações sincronizadas (MERGE janela >= {start_date}) em {args.project}.{args.dataset}.raw_pierre_transactions")


if __name__ == "__main__":
    main()
