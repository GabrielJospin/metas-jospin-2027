from __future__ import annotations

import re
import sqlite3
import unicodedata
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from .config import BQ_DATASET, DATA_BACKEND, GCP_PROJECT_ID, LOCAL_DB_PATH
from .schemas import (
    AssetGroupCreate,
    BalanceAccountCreate,
    BalanceSnapshotBatchCreate,
    GoalCheckinCreate,
    GoalCreate,
    GoalUpdate,
    PLEntryUpsert,
)

PL_REVENUE_ORDER = ["Salário", "Outros"]
PL_COST_ORDER = [
    "Educação",
    "Transporte",
    "Saúde e Bem-estar",
    "Alimentação",
    "Moradia",
    "Compras",
    "Finanças",
    "Lazer",
    "Doações",
    "Serviços-Digitais",
    "Seguros",
    "Impostos e taxas",
    "Outros",
]


def slugify(text: str) -> str:
    norm = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", norm.lower()).strip("_")
    return slug or f"item_{uuid.uuid4().hex[:6]}"


def safe_div(num: Optional[float], den: Optional[float]) -> Optional[float]:
    if num is None or den is None or den == 0:
        return None
    return num / den


def compute_goal_progress(goal: dict[str, Any]) -> dict[str, Any]:
    target = float(goal["target_value"])
    current = float(goal["current_value"])
    direction = goal.get("direction", "higher_is_better")
    usage_pct: Optional[float] = None

    if direction == "stay_under":
        usage_pct = round((current / target) * 100.0, 1) if target > 0 else 0.0
        if current <= target:
            pct = 100.0
            achieved = True
            remaining = target - current  # margem ainda disponível abaixo do teto
        else:
            over_pct = ((current - target) / target) * 100.0 if target > 0 else 100.0
            pct = max(0.0, 100.0 - over_pct)
            achieved = False
            remaining = current - target  # quanto estourou acima do teto
    elif direction == "lower_is_better":
        if current <= target:
            pct = 100.0
        else:
            pct = max(0.0, min(100.0, (target / current) * 100.0)) if current > 0 else 0.0
        achieved = current <= target
        remaining = current - target
    else:
        pct = max(0.0, min(150.0, (current / target) * 100.0)) if target > 0 else 0.0
        achieved = current >= target
        remaining = target - current

    return {
        **goal,
        "progress_pct": round(pct, 1),
        "usage_pct": usage_pct,
        "remaining": round(remaining, 2),
        "achieved": achieved,
    }


class LocalSQLiteRepository:
    def __init__(self, db_path: Path = LOCAL_DB_PATH) -> None:
        self.db_path = db_path

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def get_available_years(self) -> list[int]:
        current_year = datetime.now().year
        years: set[int] = {current_year, current_year + 1}
        with self._conn() as conn:
            for query in (
                "SELECT DISTINCT CAST(substr(competence_month, 1, 4) AS INTEGER) FROM fact_pl_manual_entries",
                "SELECT DISTINCT CAST(substr(competence_month, 1, 4) AS INTEGER) FROM fact_balance_sheet_monthly",
                "SELECT DISTINCT CAST(substr(start_date, 1, 4) AS INTEGER) FROM goals",
                "SELECT DISTINCT CAST(substr(end_date, 1, 4) AS INTEGER) FROM goals",
            ):
                for row in conn.execute(query).fetchall():
                    if row[0]:
                        years.add(int(row[0]))
        return sorted(years)

    # -------------------------------------------------------------------------
    # P&L Mensal
    # -------------------------------------------------------------------------
    def get_pl(self, year: Optional[int] = None) -> dict[str, Any]:
        target_year = year or datetime.now().year
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT competence_month, pl_group, pl_category, SUM(amount_brl) AS total_brl
                FROM fact_pl_manual_entries
                WHERE substr(competence_month, 1, 4) = ?
                GROUP BY 1, 2, 3
                ORDER BY 1
                """,
                (str(target_year),),
            ).fetchall()

        months = sorted({r["competence_month"] for r in rows})
        if not months:
            months = [f"{target_year}-{m:02d}-01" for m in range(1, 13)]

        by_cat: dict[tuple[str, str], dict[str, float]] = defaultdict(dict)
        for r in rows:
            by_cat[(r["pl_group"], r["pl_category"])][r["competence_month"]] = round(float(r["total_brl"]), 2)

        def build_section(group_name: str, default_order: list[str]) -> list[dict[str, Any]]:
            present = {cat for (grp, cat) in by_cat if grp == group_name}
            ordered = list(default_order) + sorted(present - set(default_order))
            result = []
            for cat in ordered:
                monthly_vals = {m: by_cat[(group_name, cat)].get(m, 0.0) for m in months}
                total = round(sum(monthly_vals.values()), 2)
                active_months = [v for v in monthly_vals.values() if v != 0]
                avg = round(total / len(active_months), 2) if active_months else 0.0
                result.append(
                    {
                        "pl_group": group_name,
                        "pl_category": cat,
                        "monthly": monthly_vals,
                        "total_annual": total,
                        "monthly_avg": avg,
                    }
                )
            return result

        revenues = build_section("RECEITA", PL_REVENUE_ORDER)
        costs = build_section("CUSTO", PL_COST_ORDER)

        monthly_summary = []
        for m in months:
            rev = round(sum(item["monthly"][m] for item in revenues), 2)
            cst = round(sum(item["monthly"][m] for item in costs), 2)
            ebitda = round(rev + cst, 2)
            margin = safe_div(ebitda, rev)
            monthly_summary.append(
                {
                    "competence_month": m,
                    "net_revenue": rev,
                    "costs": cst,
                    "ebitda": ebitda,
                    "ebitda_margin": round(margin * 100, 1) if margin is not None else 0.0,
                }
            )

        total_rev = round(sum(m["net_revenue"] for m in monthly_summary), 2)
        total_costs = round(sum(m["costs"] for m in monthly_summary), 2)
        total_ebitda = round(total_rev + total_costs, 2)
        total_margin = safe_div(total_ebitda, total_rev)

        return {
            "year": target_year,
            "available_years": self.get_available_years(),
            "months": months,
            "revenues": revenues,
            "costs": costs,
            "monthly_summary": monthly_summary,
            "totals": {
                "net_revenue": total_rev,
                "costs": total_costs,
                "ebitda": total_ebitda,
                "ebitda_margin": round(total_margin * 100, 1) if total_margin is not None else 0.0,
            },
        }

    def upsert_pl_entry(self, payload: PLEntryUpsert) -> dict[str, Any]:
        now_iso = datetime.now(timezone.utc).isoformat()
        amount = abs(payload.amount_brl) if payload.pl_group == "RECEITA" else -abs(payload.amount_brl)
        entry_id = f"{payload.competence_month[:7]}_{payload.pl_group.lower()}_{slugify(payload.pl_category)}"
        with self._conn() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO fact_pl_manual_entries
                (entry_id, competence_month, pl_group, pl_category, amount_brl, source, notes, updated_at)
                VALUES (?, ?, ?, ?, ?, 'ajuste_manual', ?, ?)
                """,
                (
                    entry_id,
                    payload.competence_month,
                    payload.pl_group,
                    payload.pl_category,
                    round(amount, 2),
                    payload.notes,
                    now_iso,
                ),
            )
            conn.commit()
        return {"entry_id": entry_id, "amount_brl": round(amount, 2), "status": "saved"}

    # -------------------------------------------------------------------------
    # Grupos de Ativos, Contas e Balanço Patrimonial Dinâmico
    # -------------------------------------------------------------------------
    def list_asset_groups(self) -> list[dict[str, Any]]:
        with self._conn() as conn:
            groups = conn.execute(
                """
                SELECT group_id, group_name, nature, default_currency, color_hex, display_order, is_active
                FROM dim_asset_groups
                WHERE is_active = 1
                ORDER BY display_order ASC, group_name ASC
                """
            ).fetchall()
            accounts = conn.execute(
                """
                SELECT account_id, group_id, account_name, institution, currency, display_order, is_active
                FROM dim_balance_accounts
                WHERE is_active = 1
                ORDER BY display_order ASC, account_name ASC
                """
            ).fetchall()

        acc_by_group: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for a in accounts:
            acc_by_group[a["group_id"]].append(dict(a))

        return [{**dict(g), "accounts": acc_by_group[g["group_id"]]} for g in groups]

    def create_asset_group(self, payload: AssetGroupCreate) -> dict[str, Any]:
        now_iso = datetime.now(timezone.utc).isoformat()
        base_id = slugify(payload.group_name)
        with self._conn() as conn:
            exists = conn.execute(
                "SELECT 1 FROM dim_asset_groups WHERE group_id = ?", (base_id,)
            ).fetchone()
            group_id = f"{base_id}_{uuid.uuid4().hex[:4]}" if exists else base_id
            if payload.display_order is None:
                max_order = conn.execute("SELECT COALESCE(MAX(display_order), 0) FROM dim_asset_groups").fetchone()[0]
                display_order = int(max_order) + 10
            else:
                display_order = payload.display_order

            conn.execute(
                """
                INSERT INTO dim_asset_groups
                (group_id, group_name, nature, default_currency, color_hex, display_order, is_active, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (
                    group_id,
                    payload.group_name.strip(),
                    payload.nature,
                    payload.default_currency,
                    payload.color_hex,
                    display_order,
                    now_iso,
                    now_iso,
                ),
            )
            conn.commit()
        return {
            "group_id": group_id,
            "group_name": payload.group_name.strip(),
            "nature": payload.nature,
            "default_currency": payload.default_currency,
            "color_hex": payload.color_hex,
            "display_order": display_order,
            "is_active": 1,
            "accounts": [],
        }

    def create_balance_account(self, payload: BalanceAccountCreate) -> dict[str, Any]:
        now_iso = datetime.now(timezone.utc).isoformat()
        base_id = slugify(payload.account_name)
        with self._conn() as conn:
            group = conn.execute(
                "SELECT group_id FROM dim_asset_groups WHERE group_id = ?", (payload.group_id,)
            ).fetchone()
            if not group:
                raise ValueError(f"Grupo '{payload.group_id}' não encontrado.")

            exists = conn.execute(
                "SELECT 1 FROM dim_balance_accounts WHERE account_id = ?", (base_id,)
            ).fetchone()
            account_id = f"{base_id}_{uuid.uuid4().hex[:4]}" if exists else base_id
            if payload.display_order is None:
                max_order = conn.execute(
                    "SELECT COALESCE(MAX(display_order), 0) FROM dim_balance_accounts WHERE group_id = ?",
                    (payload.group_id,),
                ).fetchone()[0]
                display_order = int(max_order) + 10
            else:
                display_order = payload.display_order

            conn.execute(
                """
                INSERT INTO dim_balance_accounts
                (account_id, group_id, account_name, institution, currency, display_order, is_active, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (
                    account_id,
                    payload.group_id,
                    payload.account_name.strip(),
                    payload.institution,
                    payload.currency,
                    display_order,
                    now_iso,
                    now_iso,
                ),
            )
            conn.commit()
        return {
            "account_id": account_id,
            "group_id": payload.group_id,
            "account_name": payload.account_name.strip(),
            "institution": payload.institution,
            "currency": payload.currency,
            "display_order": display_order,
            "is_active": 1,
        }

    def upsert_balance_snapshots(self, payload: BalanceSnapshotBatchCreate) -> dict[str, Any]:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._conn() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO dim_fx_rates (competence_month, currency, rate_brl, source, updated_at)
                VALUES (?, 'USD', ?, 'manual', ?)
                """,
                (payload.competence_month, payload.fx_usd_brl, now_iso),
            )
            conn.execute(
                """
                INSERT OR REPLACE INTO dim_fx_rates (competence_month, currency, rate_brl, source, updated_at)
                VALUES (?, 'EUR', ?, 'manual', ?)
                """,
                (payload.competence_month, payload.fx_eur_brl, now_iso),
            )

            acc_rows = conn.execute(
                """
                SELECT a.account_id, a.group_id, a.account_name, a.currency, g.nature
                FROM dim_balance_accounts a
                JOIN dim_asset_groups g ON g.group_id = a.group_id
                """
            ).fetchall()
            acc_map = {r["account_id"]: dict(r) for r in acc_rows}

            saved = 0
            for entry in payload.entries:
                acc = acc_map.get(entry.account_id)
                if not acc:
                    continue
                currency = acc["currency"]
                fx = 1.0 if currency == "BRL" else (payload.fx_usd_brl if currency == "USD" else payload.fx_eur_brl)
                amount_orig = round(float(entry.amount_original), 2)
                amount_brl = round(amount_orig * fx, 2)
                snapshot_id = f"{payload.competence_month[:7]}_{acc['account_id']}"
                conn.execute(
                    """
                    INSERT OR REPLACE INTO fact_balance_sheet_monthly
                    (snapshot_id, competence_month, group_id, account_id, account_name, nature, currency, amount_original, fx_rate_brl, amount_brl, notes, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        snapshot_id,
                        payload.competence_month,
                        acc["group_id"],
                        acc["account_id"],
                        acc["account_name"],
                        acc["nature"],
                        currency,
                        amount_orig,
                        round(fx, 4),
                        amount_brl,
                        entry.notes,
                        now_iso,
                    ),
                )
                saved += 1
            conn.commit()
        return {"competence_month": payload.competence_month, "saved_accounts": saved}

    def get_balance_sheet(self) -> dict[str, Any]:
        groups = self.list_asset_groups()
        with self._conn() as conn:
            snaps = conn.execute(
                """
                SELECT competence_month, group_id, account_id, account_name, nature, currency,
                       amount_original, fx_rate_brl, amount_brl
                FROM fact_balance_sheet_monthly
                ORDER BY competence_month ASC
                """
            ).fetchall()
            fx_rows = conn.execute(
                "SELECT competence_month, currency, rate_brl FROM dim_fx_rates ORDER BY competence_month ASC"
            ).fetchall()
            pl_rows = conn.execute(
                """
                SELECT competence_month,
                       SUM(CASE WHEN pl_group = 'RECEITA' THEN amount_brl ELSE 0 END) AS net_revenue,
                       SUM(CASE WHEN pl_group = 'CUSTO' THEN amount_brl ELSE 0 END) AS costs,
                       SUM(amount_brl) AS ebitda
                FROM fact_pl_manual_entries
                GROUP BY competence_month
                """
            ).fetchall()

        months = sorted({r["competence_month"] for r in snaps})
        fx_map: dict[str, dict[str, float]] = defaultdict(dict)
        for r in fx_rows:
            fx_map[r["competence_month"]][r["currency"]] = float(r["rate_brl"])

        pl_map = {r["competence_month"]: dict(r) for r in pl_rows}

        # account_id -> month -> {original, brl}
        acc_month_map: dict[str, dict[str, dict[str, float]]] = defaultdict(dict)
        group_month_totals: dict[str, dict[str, dict[str, float]]] = defaultdict(
            lambda: defaultdict(lambda: {"original": 0.0, "brl": 0.0})
        )
        for s in snaps:
            m = s["competence_month"]
            acc_month_map[s["account_id"]][m] = {
                "original": round(float(s["amount_original"]), 2),
                "brl": round(float(s["amount_brl"]), 2),
            }
            group_month_totals[s["group_id"]][m]["original"] += float(s["amount_original"])
            group_month_totals[s["group_id"]][m]["brl"] += float(s["amount_brl"])

        enriched_groups = []
        for g in groups:
            gid = g["group_id"]
            subtotals = {
                m: {
                    "original": round(group_month_totals[gid][m]["original"], 2),
                    "brl": round(group_month_totals[gid][m]["brl"], 2),
                }
                for m in months
            }
            enriched_accounts = []
            for a in g["accounts"]:
                aid = a["account_id"]
                enriched_accounts.append(
                    {
                        **a,
                        "monthly": {
                            m: acc_month_map[aid].get(m, {"original": 0.0, "brl": 0.0})
                            for m in months
                        },
                    }
                )
            enriched_groups.append(
                {
                    **g,
                    "accounts": enriched_accounts,
                    "subtotals": subtotals,
                }
            )

        monthly_summary = []
        prev_nw: Optional[float] = None
        for idx, m in enumerate(months):
            total_assets = round(
                sum(
                    g["subtotals"][m]["brl"]
                    for g in enriched_groups
                    if g["nature"] == "ATIVO"
                ),
                2,
            )
            total_liabilities = round(
                sum(
                    g["subtotals"][m]["brl"]
                    for g in enriched_groups
                    if g["nature"] == "PASSIVO"
                ),
                2,
            )
            net_worth = round(total_assets - total_liabilities, 2)
            delta_brl = round(net_worth - prev_nw, 2) if prev_nw is not None else 0.0
            delta_pct = safe_div(delta_brl, prev_nw) if prev_nw is not None else 0.0

            pl = pl_map.get(m, {"net_revenue": 0.0, "costs": 0.0, "ebitda": 0.0})
            ebitda = round(float(pl["ebitda"]), 2)
            costs = round(float(pl["costs"]), 2)

            monthly_summary.append(
                {
                    "competence_month": m,
                    "fx_usd_brl": fx_map[m].get("USD"),
                    "total_assets_brl": total_assets,
                    "total_liabilities_brl": total_liabilities,
                    "net_worth_brl": net_worth,
                    "monthly_delta_brl": delta_brl,
                    "monthly_delta_pct": round((delta_pct or 0.0) * 100, 2),
                    "solvency_ratio": round(safe_div(total_assets, total_liabilities), 2)
                    if total_liabilities > 0
                    else None,
                    "ebitda_to_net_pat": round(safe_div(ebitda, delta_brl) * 100, 1)
                    if delta_brl != 0 and idx > 0
                    else None,
                    "costs_to_pat": round(safe_div(costs, net_worth) * 100, 1)
                    if net_worth > 0
                    else None,
                    "roe_monthly": round(safe_div(delta_brl, net_worth) * 100, 1)
                    if net_worth > 0 and idx > 0
                    else 0.0,
                    "ebitda": ebitda,
                    "costs": costs,
                }
            )
            prev_nw = net_worth

        # Janela móvel 12m
        for idx, item in enumerate(monthly_summary):
            window = monthly_summary[max(0, idx - 11) : idx + 1]
            sum_ebitda = sum(w["ebitda"] for w in window)
            sum_costs = sum(w["costs"] for w in window)
            sum_delta = sum(w["monthly_delta_brl"] for w in window)
            sum_nw = sum(w["net_worth_brl"] for w in window)
            item["ebitda_to_net_pat_12m"] = (
                round(safe_div(sum_ebitda, sum_delta) * 100, 1) if sum_delta != 0 and idx > 0 else None
            )
            item["costs_to_pat_12m"] = (
                round(safe_div(sum_costs, sum_nw) * 100, 1) if sum_nw > 0 else None
            )
            item["roe_12m"] = (
                round(safe_div(sum_delta, sum_nw) * 100, 1) if sum_nw > 0 else 0.0
            )

        return {
            "months": months,
            "groups": enriched_groups,
            "monthly_summary": monthly_summary,
            "latest": monthly_summary[-1] if monthly_summary else None,
        }

    # -------------------------------------------------------------------------
    # Metas 2027 & Check-ins
    # -------------------------------------------------------------------------
    def list_goals(self, category: Optional[str] = None, period_type: Optional[str] = None) -> list[dict[str, Any]]:
        query = "SELECT * FROM goals WHERE 1=1"
        params: list[Any] = []
        if category:
            query += " AND category = ?"
            params.append(category)
        if period_type:
            query += " AND period_type = ?"
            params.append(period_type)
        query += " ORDER BY category ASC, created_at ASC"

        with self._conn() as conn:
            rows = conn.execute(query, params).fetchall()
            checkins = conn.execute(
                "SELECT * FROM fact_goal_checkins ORDER BY checkin_date DESC, created_at DESC"
            ).fetchall()

        checkins_by_goal: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for c in checkins:
            checkins_by_goal[c["goal_id"]].append(dict(c))

        # Sincronizar valor atual da meta de patrimônio se existir snapshot recente
        latest_bs = self.get_balance_sheet().get("latest")
        result = []
        for r in rows:
            g = dict(r)
            if g.get("metric_key") == "net_worth_brl" and latest_bs:
                g["current_value"] = latest_bs["net_worth_brl"]
            enriched = compute_goal_progress(g)
            enriched["recent_checkins"] = checkins_by_goal[g["goal_id"]][:5]
            result.append(enriched)
        return result

    def create_goal(self, payload: GoalCreate) -> dict[str, Any]:
        now_iso = datetime.now(timezone.utc).isoformat()
        goal_id = f"{payload.category.lower()}_{slugify(payload.title)[:24]}_{uuid.uuid4().hex[:4]}"
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO goals
                (goal_id, title, category, period_type, start_date, end_date, metric_type, metric_key,
                 target_value, current_value, unit, direction, notes, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    goal_id,
                    payload.title.strip(),
                    payload.category,
                    payload.period_type,
                    payload.start_date,
                    payload.end_date,
                    payload.metric_type,
                    payload.metric_key,
                    payload.target_value,
                    payload.current_value,
                    payload.unit,
                    payload.direction,
                    payload.notes,
                    now_iso,
                    now_iso,
                ),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM goals WHERE goal_id = ?", (goal_id,)).fetchone()
        return compute_goal_progress(dict(row))

    def update_goal(self, goal_id: str, payload: GoalUpdate) -> dict[str, Any]:
        updates = payload.model_dump(exclude_none=True)
        if not updates:
            raise ValueError("Nenhum campo fornecido para atualização.")
        updates["updated_at"] = datetime.now(timezone.utc).isoformat()
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        values = list(updates.values()) + [goal_id]
        with self._conn() as conn:
            cur = conn.execute(f"UPDATE goals SET {set_clause} WHERE goal_id = ?", values)
            if cur.rowcount == 0:
                raise KeyError(f"Meta '{goal_id}' não encontrada.")
            conn.commit()
            row = conn.execute("SELECT * FROM goals WHERE goal_id = ?", (goal_id,)).fetchone()
        return compute_goal_progress(dict(row))

    def delete_goal(self, goal_id: str) -> None:
        with self._conn() as conn:
            cur = conn.execute("DELETE FROM goals WHERE goal_id = ?", (goal_id,))
            conn.execute("DELETE FROM fact_goal_checkins WHERE goal_id = ?", (goal_id,))
            conn.commit()
            if cur.rowcount == 0:
                raise KeyError(f"Meta '{goal_id}' não encontrada.")

    def add_goal_checkin(self, goal_id: str, payload: GoalCheckinCreate) -> dict[str, Any]:
        now_iso = datetime.now(timezone.utc).isoformat()
        checkin_id = f"chk_{uuid.uuid4().hex[:10]}"
        with self._conn() as conn:
            goal = conn.execute("SELECT * FROM goals WHERE goal_id = ?", (goal_id,)).fetchone()
            if not goal:
                raise KeyError(f"Meta '{goal_id}' não encontrada.")

            new_val = float(goal["current_value"])
            if payload.value_absolute is not None:
                new_val = float(payload.value_absolute)
            elif payload.value_delta is not None:
                new_val = round(new_val + float(payload.value_delta), 2)

            conn.execute(
                """
                INSERT INTO fact_goal_checkins
                (checkin_id, goal_id, category, checkin_date, value_delta, value_absolute, title, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    checkin_id,
                    goal_id,
                    goal["category"],
                    payload.checkin_date,
                    payload.value_delta,
                    payload.value_absolute,
                    payload.title,
                    payload.notes,
                    now_iso,
                ),
            )
            conn.execute(
                "UPDATE goals SET current_value = ?, updated_at = ? WHERE goal_id = ?",
                (new_val, now_iso, goal_id),
            )
            conn.commit()
            updated_goal = conn.execute("SELECT * FROM goals WHERE goal_id = ?", (goal_id,)).fetchone()

        return {
            "checkin_id": checkin_id,
            "goal": compute_goal_progress(dict(updated_goal)),
        }

    def get_dashboard_overview(self, year: Optional[int] = None) -> dict[str, Any]:
        current_year = datetime.now().year
        selected_year = year or current_year
        available_years = self.get_available_years()
        all_goals = self.list_goals()
        pl_year = self.get_pl(selected_year)
        bs = self.get_balance_sheet()

        def goal_matches_year(g: dict[str, Any], yr: int) -> bool:
            start_y = int(str(g["start_date"])[:4])
            end_y = int(str(g["end_date"])[:4])
            return start_y <= yr <= end_y

        year_goals = [g for g in all_goals if goal_matches_year(g, selected_year)]

        pillars = {}
        for cat in ("FINANCEIRO", "SAUDE", "ESTUDO", "OUTROS"):
            cat_goals = [g for g in year_goals if g["category"] == cat]
            avg_prog = round(sum(g["progress_pct"] for g in cat_goals) / len(cat_goals), 1) if cat_goals else 0.0
            pillars[cat] = {
                "count": len(cat_goals),
                "avg_progress_pct": avg_prog,
                "achieved_count": sum(1 for g in cat_goals if g["achieved"]),
            }

        return {
            "backend_mode": "local",
            "gcp_project_id": GCP_PROJECT_ID,
            "current_year": current_year,
            "selected_year": selected_year,
            "available_years": available_years,
            "goals": year_goals,
            "all_goals": all_goals,
            "pillars": pillars,
            "pl_totals": pl_year["totals"],
            "latest_balance_sheet": bs["latest"],
            "asset_groups_count": len([g for g in bs["groups"] if g["nature"] == "ATIVO"]),
        }


def get_repository() -> Any:
    if DATA_BACKEND == "gcp":
        from .gcp_repository import GCPRepository

        return GCPRepository()
    return LocalSQLiteRepository()
