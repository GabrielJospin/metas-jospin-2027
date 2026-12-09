from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any, Optional

import requests

from .config import GCP_PROJECT_ID

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")


def _get_gemini_api_key() -> Optional[str]:
    key = os.getenv("GEMINI_API_KEY")
    if key:
        return key.strip()
    try:
        from google.cloud import secretmanager

        client = secretmanager.SecretManagerServiceClient()
        name = f"projects/{GCP_PROJECT_ID}/secrets/gemini-api-key/versions/latest"
        resp = client.access_secret_version(request={"name": name})
        return resp.payload.data.decode("utf-8").strip()
    except Exception:
        return None


def _build_deterministic_insights(
    year: int,
    overview: dict[str, Any],
    pl: dict[str, Any],
    bs: dict[str, Any],
) -> dict[str, Any]:
    totals = pl["totals"]
    latest_bs = bs.get("latest") or {}
    goals = overview.get("goals") or overview.get("all_goals") or []

    # Top 3 categorias de custo
    top_costs = sorted(pl["costs"], key=lambda c: c["total_annual"])[:3]
    top_costs_str = ", ".join(
        f"{c['pl_category']} (R$ {abs(c['total_annual']):,.2f})" for c in top_costs if c["total_annual"] < 0
    )

    ebitda = totals["ebitda"]
    margin = totals["ebitda_margin"]
    nw = latest_bs.get("net_worth_brl", 0.0)
    delta_pct = latest_bs.get("monthly_delta_pct", 0.0)
    solvency = latest_bs.get("solvency_ratio")

    highlights = [
        f"Patrimônio Líquido consolidado em R$ {nw:,.2f} (evolução recente de {delta_pct:+.1f}%).",
        f"EBITDA acumulado em {year}: R$ {ebitda:,.2f} com margem de {margin:.1f}%.",
    ]
    if solvency:
        highlights.append(f"Índice de solvência saudável em {solvency:.2f}x (ativos sobre passivos).")

    alerts = []
    if top_costs_str:
        alerts.append(f"Maiores centros de custo em {year}: {top_costs_str}.")
    low_progress = [g for g in goals if not g["achieved"] and g["progress_pct"] < 30]
    if low_progress:
        alerts.append(
            f"{len(low_progress)} meta(s) com progresso abaixo de 30%: "
            + ", ".join(g["title"] for g in low_progress[:3])
            + "."
        )
    if margin < 20 and totals["net_revenue"] > 0:
        alerts.append(f"Margem EBITDA ({margin:.1f}%) abaixo do patamar ideal de 20%+.")

    recommendations = [
        "Revisar os 2 maiores grupos de despesa do mês para proteger a margem EBITDA acima de 25%.",
        "Atualizar o fechamento mensal do Balanço Patrimonial todo dia 1º aproveitando o dólar PTAX automático.",
        "Registrar check-ins semanais nas metas manuais (peso, livros e projetos) para manter visibilidade de ritmo.",
    ]

    summary = (
        f"Em {year}, sua operação financeira acumula Receita Líquida de R$ {totals['net_revenue']:,.2f}, "
        f"EBITDA de R$ {ebitda:,.2f} ({margin:.1f}% de margem) e Patrimônio Líquido de R$ {nw:,.2f}. "
        f"Você tem {len(goals)} meta(s) acompanhadas neste painel."
    )

    return {
        "year": year,
        "source": "deterministic_fallback",
        "model": "analytics-engine-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "executive_summary": summary,
        "highlights": highlights,
        "alerts": alerts or ["Nenhum alerta crítico identificado no período."],
        "recommendations": recommendations,
    }


def generate_insights(
    year: int,
    overview: dict[str, Any],
    pl: dict[str, Any],
    bs: dict[str, Any],
) -> dict[str, Any]:
    api_key = _get_gemini_api_key()
    if not api_key:
        return _build_deterministic_insights(year, overview, pl, bs)

    top_costs = [
        {"categoria": c["pl_category"], "total_brl": c["total_annual"]}
        for c in sorted(pl["costs"], key=lambda x: x["total_annual"])[:5]
        if c["total_annual"] < 0
    ]
    compact_context = {
        "ano_referencia": year,
        "pl_totais": pl["totals"],
        "top_5_custos": top_costs,
        "ultimo_balanco": bs.get("latest"),
        "metas": [
            {
                "titulo": g["title"],
                "pilar": g["category"],
                "atual": g["current_value"],
                "alvo": g["target_value"],
                "unidade": g["unit"],
                "progresso_pct": g["progress_pct"],
                "atingida": g["achieved"],
            }
            for g in (overview.get("goals") or overview.get("all_goals") or [])
        ],
    }

    prompt = (
        "Você é o CFO e coach pessoal do proprietário deste painel. Analise os dados reais abaixo em JSON "
        "e responda EXCLUSIVAMENTE com um JSON válido no formato:\n"
        '{"executive_summary": "string (2-3 frases objetivas em português do Brasil)", '
        '"highlights": ["3 pontos positivos concretos com números"], '
        '"alerts": ["2-3 alertas reais de gasto, margem ou ritmo de metas"], '
        '"recommendations": ["3 ações práticas e diretas para os próximos 30 dias"]}\n\n'
        f"DADOS:\n{json.dumps(compact_context, ensure_ascii=False)}"
    )

    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
        resp = requests.post(
            url,
            headers={"x-goog-api-key": api_key},
            json={
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {
                    "temperature": 0.3,
                    "responseMimeType": "application/json",
                },
            },
            timeout=25,
        )
        resp.raise_for_status()
        text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(text)
        return {
            "year": year,
            "source": "gemini",
            "model": GEMINI_MODEL,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "executive_summary": parsed.get("executive_summary", ""),
            "highlights": parsed.get("highlights", []),
            "alerts": parsed.get("alerts", []),
            "recommendations": parsed.get("recommendations", []),
        }
    except Exception as exc:
        fallback = _build_deterministic_insights(year, overview, pl, bs)
        fallback["fallback_reason"] = str(exc)
        return fallback
