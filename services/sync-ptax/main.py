#!/usr/bin/env python3
"""
Conector sync-ptax — Busca cotações oficiais PTAX (USD e EUR) na API pública do
Banco Central do Brasil (Olinda) e grava via MERGE no BigQuery (`dim_fx_rates`).

Uso:
  python main.py                    # mês corrente (USD e EUR)
  python main.py --month 2026-12    # mês específico
  python main.py --dry-run          # consulta BCB sem gravar no BigQuery
"""

from __future__ import annotations

import argparse
import calendar
import os
from datetime import date, datetime
from typing import Optional

import requests
from google.cloud import bigquery

BCB_PTAX_URL = (
    "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/"
    "CotacaoMoedaPeriodo(moeda=@moeda,dataInicial=@dataInicial,dataFinalCotacao=@dataFinalCotacao)"
)


def fetch_monthly_ptax(currency: str, year: int, month: int) -> Optional[dict]:
    """Busca a última cotação PTAX de fechamento (venda) disponível no mês."""
    last_day = calendar.monthrange(year, month)[1]
    today = date.today()
    end_dt = min(date(year, month, last_day), today)
    start_dt = date(year, month, 1)

    if start_dt > today:
        return None

    # OData do BCB exige @ e $ literais na query string (sem percent-encoding)
    url = (
        f"{BCB_PTAX_URL}"
        f"?@moeda='{currency}'"
        f"&@dataInicial='{start_dt.strftime('%m-%d-%Y')}'"
        f"&@dataFinalCotacao='{end_dt.strftime('%m-%d-%Y')}'"
        f"&$format=json&$orderby=dataHoraCotacao%20desc&$top=5"
    )
    resp = requests.get(url, timeout=20)
    resp.raise_for_status()
    items = resp.json().get("value", [])
    if not items:
        return None

    # Prioriza boletim de Fechamento; caso ainda não tenha fechado hoje, usa o mais recente
    chosen = next(
        (i for i in items if str(i.get("tipoBoletim", "")).lower().startswith("fechamento")),
        items[0],
    )
    return {
        "competence_month": f"{year:04d}-{month:02d}-01",
        "currency": currency,
        "rate_brl": round(float(chosen["cotacaoVenda"]), 4),
        "quote_timestamp": chosen.get("dataHoraCotacao"),
        "bulletin_type": chosen.get("tipoBoletim"),
        "source": "bcb_ptax",
    }


def upsert_fx_rate_bq(project_id: str, dataset_id: str, row: dict) -> None:
    client = bigquery.Client(project=project_id)
    table = f"`{project_id}.{dataset_id}.dim_fx_rates`"
    sql = f"""
    MERGE {table} T
    USING (
      SELECT
        DATE(@competence_month) AS competence_month,
        @currency AS currency,
        CAST(@rate_brl AS NUMERIC) AS rate_brl,
        @source AS source
    ) S
    ON T.competence_month = S.competence_month AND T.currency = S.currency
    WHEN MATCHED THEN
      UPDATE SET
        rate_brl = S.rate_brl,
        source = S.source,
        updated_at = CURRENT_TIMESTAMP()
    WHEN NOT MATCHED THEN
      INSERT (competence_month, currency, rate_brl, source, updated_at)
      VALUES (S.competence_month, S.currency, S.rate_brl, S.source, CURRENT_TIMESTAMP())
    """
    job_config = bigquery.QueryJobConfig(
        query_parameters=[
            bigquery.ScalarQueryParameter("competence_month", "STRING", row["competence_month"]),
            bigquery.ScalarQueryParameter("currency", "STRING", row["currency"]),
            bigquery.ScalarQueryParameter("rate_brl", "FLOAT64", row["rate_brl"]),
            bigquery.ScalarQueryParameter("source", "STRING", row["source"]),
        ]
    )
    client.query(sql, job_config=job_config).result()


def main() -> None:
    parser = argparse.ArgumentParser(description="Sincroniza cotações PTAX (BCB) para o BigQuery.")
    parser.add_argument("--month", help="Mês no formato YYYY-MM (padrão: mês atual)")
    parser.add_argument("--currencies", nargs="+", default=["USD", "EUR"])
    parser.add_argument("--project", default=os.getenv("GCP_PROJECT_ID", "metas-jospin"))
    parser.add_argument("--dataset", default=os.getenv("BQ_DATASET", "metas_jospin"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if args.month:
        dt = datetime.strptime(args.month, "%Y-%m")
        year, month = dt.year, dt.month
    else:
        today = date.today()
        year, month = today.year, today.month

    for cur in args.currencies:
        quote = fetch_monthly_ptax(cur.upper(), year, month)
        if not quote:
            print(f"[WARN] Nenhuma cotação PTAX encontrada para {cur} em {year:04d}-{month:02d}.")
            continue

        print(
            f"[PTAX] {quote['currency']} ({quote['competence_month']}): "
            f"R$ {quote['rate_brl']:.4f} ({quote['bulletin_type']} em {quote['quote_timestamp']})"
        )
        if not args.dry_run:
            upsert_fx_rate_bq(args.project, args.dataset, quote)
            print(f"[OK] Gravado em {args.project}.{args.dataset}.dim_fx_rates")


if __name__ == "__main__":
    main()
