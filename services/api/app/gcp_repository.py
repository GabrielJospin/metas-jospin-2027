from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Optional

from google.cloud import bigquery, firestore

from .config import BQ_DATASET, GCP_PROJECT_ID
from .schemas import (
    AssetGroupCreate,
    BalanceAccountCreate,
    BalanceSnapshotBatchCreate,
    GoalCheckinCreate,
    GoalCreate,
    GoalUpdate,
    PLEntryUpsert,
)


def _to_float(val: Any) -> float:
    if val is None:
        return 0.0
    if isinstance(val, Decimal):
        return float(val)
    return float(val)


def _to_iso_date(val: Any) -> str:
    if hasattr(val, "isoformat"):
        return val.isoformat()[:10]
    return str(val)[:10]


class GCPRepository:
    """
    Repositório de produção no Google Cloud Platform (BigQuery + Firestore).
    Projeto: `metas-jospin` | Dataset: `metas_jospin` (southamerica-east1).
    Todas as escritas no BigQuery usam DML (INSERT/MERGE) para manter custo R$ 0.
    """

    def __init__(
        self,
        project_id: str = GCP_PROJECT_ID,
        dataset_id: str = BQ_DATASET,
        bq_client: Optional[bigquery.Client] = None,
        fs_client: Optional[firestore.Client] = None,
    ) -> None:
        self.project_id = project_id
        self.dataset_id = dataset_id
        self.bq = bq_client or bigquery.Client(project=self.project_id)
        self.fs = fs_client or firestore.Client(project=self.project_id)

    def _tbl(self, name: str) -> str:
        return f"`{self.project_id}.{self.dataset_id}.{name}`"

    def _query(self, sql: str, params: Optional[list[Any]] = None) -> list[dict[str, Any]]:
        job_config = bigquery.QueryJobConfig(query_parameters=params or [])
        result = self.bq.query(sql, job_config=job_config).result()
        return [dict(row.items()) for row in result]

    # -------------------------------------------------------------------------
    # Anos disponíveis (Multi-ano)
    # -------------------------------------------------------------------------
    def get_available_years(self) -> list[int]:
        current_year = datetime.now().year
        years: set[int] = {current_year, current_year + 1}

        sql = f"""
        SELECT DISTINCT EXTRACT(YEAR FROM competence_month) AS yr
        FROM {self._tbl('v_pl_by_category')}
        UNION DISTINCT
        SELECT DISTINCT EXTRACT(YEAR FROM competence_month) AS yr
        FROM {self._tbl('fact_balance_sheet_monthly')}
        """
        for row in self._query(sql):
            if row.get("yr"):
                years.add(int(row["yr"]))

        for doc in self.fs.collection("goals").stream():
            data = doc.to_dict() or {}
            for key in ("start_date", "end_date"):
                val = data.get(key)
                if val and len(str(val)) >= 4:
                    years.add(int(str(val)[:4]))

        return sorted(years)

    # -------------------------------------------------------------------------
    # P&L Mensal
    # -------------------------------------------------------------------------
    def get_pl(self, year: Optional[int] = None) -> dict[str, Any]:
        from .repository import PL_COST_ORDER, PL_REVENUE_ORDER, safe_div

        target_year = year or datetime.now().year
        sql = f"""
        SELECT competence_month, pl_group, pl_category, total_brl
        FROM {self._tbl('v_pl_by_category')}
        WHERE year = @year
        ORDER BY competence_month ASC
        """
        rows = self._query(
            sql,
            [bigquery.ScalarQueryParameter("year", "INT64", target_year)],
        )

        months = sorted({_to_iso_date(r["competence_month"]) for r in rows})
        if not months:
            months = [f"{target_year}-{m:02d}-01" for m in range(1, 13)]

        by_cat: dict[tuple[str, str], dict[str, float]] = defaultdict(dict)
        for r in rows:
            m = _to_iso_date(r["competence_month"])
            by_cat[(r["pl_group"], r["pl_category"])][m] = round(_to_float(r["total_brl"]), 2)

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
        from .repository import slugify

        amount = abs(payload.amount_brl) if payload.pl_group == "RECEITA" else -abs(payload.amount_brl)
        entry_id = f"{payload.competence_month[:7]}_{payload.pl_group.lower()}_{slugify(payload.pl_category)}"

        sql = f"""
        MERGE {self._tbl('fact_pl_manual_entries')} T
        USING (
          SELECT
            @entry_id AS entry_id,
            DATE(@competence_month) AS competence_month,
            @pl_group AS pl_group,
            @pl_category AS pl_category,
            CAST(@amount_brl AS NUMERIC) AS amount_brl,
            'ajuste_manual' AS source,
            @notes AS notes,
            CURRENT_TIMESTAMP() AS updated_at
        ) S
        ON T.entry_id = S.entry_id
        WHEN MATCHED THEN
          UPDATE SET
            amount_brl = S.amount_brl,
            notes = S.notes,
            updated_at = S.updated_at
        WHEN NOT MATCHED THEN
          INSERT (entry_id, competence_month, pl_group, pl_category, amount_brl, source, notes, updated_at)
          VALUES (S.entry_id, S.competence_month, S.pl_group, S.pl_category, S.amount_brl, S.source, S.notes, S.updated_at)
        """
        self._query(
            sql,
            [
                bigquery.ScalarQueryParameter("entry_id", "STRING", entry_id),
                bigquery.ScalarQueryParameter("competence_month", "STRING", payload.competence_month),
                bigquery.ScalarQueryParameter("pl_group", "STRING", payload.pl_group),
                bigquery.ScalarQueryParameter("pl_category", "STRING", payload.pl_category),
                bigquery.ScalarQueryParameter("amount_brl", "FLOAT64", round(amount, 2)),
                bigquery.ScalarQueryParameter("notes", "STRING", payload.notes),
            ],
        )
        return {"entry_id": entry_id, "amount_brl": round(amount, 2), "status": "saved"}

    # -------------------------------------------------------------------------
    # Grupos de Ativos, Contas e Balanço Patrimonial Dinâmico
    # -------------------------------------------------------------------------
    def list_asset_groups(self) -> list[dict[str, Any]]:
        groups = self._query(
            f"""
            SELECT group_id, group_name, nature, default_currency, color_hex, display_order, is_active
            FROM {self._tbl('dim_asset_groups')}
            WHERE is_active = TRUE
            ORDER BY display_order ASC, group_name ASC
            """
        )
        accounts = self._query(
            f"""
            SELECT account_id, group_id, account_name, institution, currency, display_order, is_active
            FROM {self._tbl('dim_balance_accounts')}
            WHERE is_active = TRUE
            ORDER BY display_order ASC, account_name ASC
            """
        )
        acc_by_group: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for a in accounts:
            acc_by_group[a["group_id"]].append(a)
        return [{**g, "accounts": acc_by_group[g["group_id"]]} for g in groups]

    def create_asset_group(self, payload: AssetGroupCreate) -> dict[str, Any]:
        from .repository import slugify

        base_id = slugify(payload.group_name)
        existing = self._query(
            f"SELECT group_id FROM {self._tbl('dim_asset_groups')} WHERE group_id = @gid",
            [bigquery.ScalarQueryParameter("gid", "STRING", base_id)],
        )
        group_id = f"{base_id}_{uuid.uuid4().hex[:4]}" if existing else base_id

        if payload.display_order is None:
            res = self._query(f"SELECT COALESCE(MAX(display_order), 0) AS max_ord FROM {self._tbl('dim_asset_groups')}")
            display_order = int(res[0]["max_ord"]) + 10
        else:
            display_order = payload.display_order

        sql = f"""
        INSERT INTO {self._tbl('dim_asset_groups')}
        (group_id, group_name, nature, default_currency, color_hex, display_order, is_active, created_at, updated_at)
        VALUES (@group_id, @group_name, @nature, @default_currency, @color_hex, @display_order, TRUE, CURRENT_TIMESTAMP(), CURRENT_TIMESTAMP())
        """
        self._query(
            sql,
            [
                bigquery.ScalarQueryParameter("group_id", "STRING", group_id),
                bigquery.ScalarQueryParameter("group_name", "STRING", payload.group_name.strip()),
                bigquery.ScalarQueryParameter("nature", "STRING", payload.nature),
                bigquery.ScalarQueryParameter("default_currency", "STRING", payload.default_currency),
                bigquery.ScalarQueryParameter("color_hex", "STRING", payload.color_hex),
                bigquery.ScalarQueryParameter("display_order", "INT64", display_order),
            ],
        )
        return {
            "group_id": group_id,
            "group_name": payload.group_name.strip(),
            "nature": payload.nature,
            "default_currency": payload.default_currency,
            "color_hex": payload.color_hex,
            "display_order": display_order,
            "is_active": True,
            "accounts": [],
        }

    def create_balance_account(self, payload: BalanceAccountCreate) -> dict[str, Any]:
        from .repository import slugify

        grp = self._query(
            f"SELECT group_id FROM {self._tbl('dim_asset_groups')} WHERE group_id = @gid",
            [bigquery.ScalarQueryParameter("gid", "STRING", payload.group_id)],
        )
        if not grp:
            raise ValueError(f"Grupo '{payload.group_id}' não encontrado.")

        base_id = slugify(payload.account_name)
        existing = self._query(
            f"SELECT account_id FROM {self._tbl('dim_balance_accounts')} WHERE account_id = @aid",
            [bigquery.ScalarQueryParameter("aid", "STRING", base_id)],
        )
        account_id = f"{base_id}_{uuid.uuid4().hex[:4]}" if existing else base_id

        if payload.display_order is None:
            res = self._query(
                f"SELECT COALESCE(MAX(display_order), 0) AS max_ord FROM {self._tbl('dim_balance_accounts')} WHERE group_id = @gid",
                [bigquery.ScalarQueryParameter("gid", "STRING", payload.group_id)],
            )
            display_order = int(res[0]["max_ord"]) + 10
        else:
            display_order = payload.display_order

        sql = f"""
        INSERT INTO {self._tbl('dim_balance_accounts')}
        (account_id, group_id, account_name, institution, currency, display_order, is_active, created_at, updated_at)
        VALUES (@account_id, @group_id, @account_name, @institution, @currency, @display_order, TRUE, CURRENT_TIMESTAMP(), CURRENT_TIMESTAMP())
        """
        self._query(
            sql,
            [
                bigquery.ScalarQueryParameter("account_id", "STRING", account_id),
                bigquery.ScalarQueryParameter("group_id", "STRING", payload.group_id),
                bigquery.ScalarQueryParameter("account_name", "STRING", payload.account_name.strip()),
                bigquery.ScalarQueryParameter("institution", "STRING", payload.institution),
                bigquery.ScalarQueryParameter("currency", "STRING", payload.currency),
                bigquery.ScalarQueryParameter("display_order", "INT64", display_order),
            ],
        )
        return {
            "account_id": account_id,
            "group_id": payload.group_id,
            "account_name": payload.account_name.strip(),
            "institution": payload.institution,
            "currency": payload.currency,
            "display_order": display_order,
            "is_active": True,
        }

    def upsert_balance_snapshots(self, payload: BalanceSnapshotBatchCreate) -> dict[str, Any]:
        # 1. Upsert FX rates (USD & EUR)
        for cur_code, rate in (("USD", payload.fx_usd_brl), ("EUR", payload.fx_eur_brl)):
            fx_sql = f"""
            MERGE {self._tbl('dim_fx_rates')} T
            USING (
              SELECT DATE(@m) AS competence_month, @cur AS currency, CAST(@rate AS NUMERIC) AS rate_brl
            ) S
            ON T.competence_month = S.competence_month AND T.currency = S.currency
            WHEN MATCHED THEN
              UPDATE SET rate_brl = S.rate_brl, source = 'manual', updated_at = CURRENT_TIMESTAMP()
            WHEN NOT MATCHED THEN
              INSERT (competence_month, currency, rate_brl, source, updated_at)
              VALUES (S.competence_month, S.currency, S.rate_brl, 'manual', CURRENT_TIMESTAMP())
            """
            self._query(
                fx_sql,
                [
                    bigquery.ScalarQueryParameter("m", "STRING", payload.competence_month),
                    bigquery.ScalarQueryParameter("cur", "STRING", cur_code),
                    bigquery.ScalarQueryParameter("rate", "FLOAT64", round(rate, 4)),
                ],
            )

        # 2. Carrega metadados das contas
        acc_rows = self._query(
            f"""
            SELECT a.account_id, a.group_id, a.account_name, a.currency, g.nature
            FROM {self._tbl('dim_balance_accounts')} a
            JOIN {self._tbl('dim_asset_groups')} g USING (group_id)
            """
        )
        acc_map = {r["account_id"]: r for r in acc_rows}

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

            snap_sql = f"""
            MERGE {self._tbl('fact_balance_sheet_monthly')} T
            USING (
              SELECT
                @snapshot_id AS snapshot_id,
                DATE(@competence_month) AS competence_month,
                @group_id AS group_id,
                @account_id AS account_id,
                @account_name AS account_name,
                @nature AS nature,
                @currency AS currency,
                CAST(@amount_original AS NUMERIC) AS amount_original,
                CAST(@fx_rate_brl AS NUMERIC) AS fx_rate_brl,
                CAST(@amount_brl AS NUMERIC) AS amount_brl,
                @notes AS notes
            ) S
            ON T.snapshot_id = S.snapshot_id
            WHEN MATCHED THEN
              UPDATE SET
                amount_original = S.amount_original,
                fx_rate_brl = S.fx_rate_brl,
                amount_brl = S.amount_brl,
                notes = S.notes,
                updated_at = CURRENT_TIMESTAMP()
            WHEN NOT MATCHED THEN
              INSERT (snapshot_id, competence_month, group_id, account_id, account_name, nature, currency, amount_original, fx_rate_brl, amount_brl, notes, updated_at)
              VALUES (S.snapshot_id, S.competence_month, S.group_id, S.account_id, S.account_name, S.nature, S.currency, S.amount_original, S.fx_rate_brl, S.amount_brl, S.notes, CURRENT_TIMESTAMP())
            """
            self._query(
                snap_sql,
                [
                    bigquery.ScalarQueryParameter("snapshot_id", "STRING", snapshot_id),
                    bigquery.ScalarQueryParameter("competence_month", "STRING", payload.competence_month),
                    bigquery.ScalarQueryParameter("group_id", "STRING", acc["group_id"]),
                    bigquery.ScalarQueryParameter("account_id", "STRING", acc["account_id"]),
                    bigquery.ScalarQueryParameter("account_name", "STRING", acc["account_name"]),
                    bigquery.ScalarQueryParameter("nature", "STRING", acc["nature"]),
                    bigquery.ScalarQueryParameter("currency", "STRING", currency),
                    bigquery.ScalarQueryParameter("amount_original", "FLOAT64", amount_orig),
                    bigquery.ScalarQueryParameter("fx_rate_brl", "FLOAT64", round(fx, 4)),
                    bigquery.ScalarQueryParameter("amount_brl", "FLOAT64", amount_brl),
                    bigquery.ScalarQueryParameter("notes", "STRING", entry.notes),
                ],
            )
            saved += 1

        return {"competence_month": payload.competence_month, "saved_accounts": saved}

    def get_balance_sheet(self) -> dict[str, Any]:
        from .repository import safe_div

        groups = self.list_asset_groups()
        snaps = self._query(
            f"""
            SELECT competence_month, group_id, account_id, account_name, nature, currency,
                   amount_original, fx_rate_brl, amount_brl
            FROM {self._tbl('fact_balance_sheet_monthly')}
            ORDER BY competence_month ASC
            """
        )
        fx_rows = self._query(
            f"SELECT competence_month, currency, rate_brl FROM {self._tbl('dim_fx_rates')} ORDER BY competence_month ASC"
        )
        ind_rows = self._query(
            f"SELECT * FROM {self._tbl('v_financial_indicators')} ORDER BY competence_month ASC"
        )

        months = sorted({_to_iso_date(r["competence_month"]) for r in snaps})
        fx_map: dict[str, dict[str, float]] = defaultdict(dict)
        for r in fx_rows:
            fx_map[_to_iso_date(r["competence_month"])][r["currency"]] = _to_float(r["rate_brl"])

        acc_month_map: dict[str, dict[str, dict[str, float]]] = defaultdict(dict)
        group_month_totals: dict[str, dict[str, dict[str, float]]] = defaultdict(
            lambda: defaultdict(lambda: {"original": 0.0, "brl": 0.0})
        )
        for s in snaps:
            m = _to_iso_date(s["competence_month"])
            orig = round(_to_float(s["amount_original"]), 2)
            brl = round(_to_float(s["amount_brl"]), 2)
            acc_month_map[s["account_id"]][m] = {"original": orig, "brl": brl}
            group_month_totals[s["group_id"]][m]["original"] += orig
            group_month_totals[s["group_id"]][m]["brl"] += brl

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
            enriched_accounts = [
                {
                    **a,
                    "monthly": {
                        m: acc_month_map[a["account_id"]].get(m, {"original": 0.0, "brl": 0.0})
                        for m in months
                    },
                }
                for a in g["accounts"]
            ]
            enriched_groups.append({**g, "accounts": enriched_accounts, "subtotals": subtotals})

        monthly_summary = []
        for idx, row in enumerate(ind_rows):
            m = _to_iso_date(row["competence_month"])
            delta_brl = round(_to_float(row.get("monthly_delta_brl")), 2) if idx > 0 else 0.0
            delta_pct = round(_to_float(row.get("monthly_delta_pct")) * 100, 2) if idx > 0 else 0.0
            solv = row.get("solvency_ratio")
            eb_np = row.get("ebitda_to_net_pat")
            c_pat = row.get("costs_to_pat")
            roe_m = row.get("roe_monthly")
            eb_np_12 = row.get("ebitda_to_net_pat_12m")
            c_pat_12 = row.get("costs_to_pat_12m")
            roe_12 = row.get("roe_12m")

            monthly_summary.append(
                {
                    "competence_month": m,
                    "fx_usd_brl": fx_map[m].get("USD"),
                    "total_assets_brl": round(_to_float(row.get("total_assets_brl")), 2),
                    "total_liabilities_brl": round(_to_float(row.get("total_liabilities_brl")), 2),
                    "net_worth_brl": round(_to_float(row.get("net_worth_brl")), 2),
                    "monthly_delta_brl": delta_brl,
                    "monthly_delta_pct": delta_pct,
                    "solvency_ratio": round(_to_float(solv), 2) if solv is not None else None,
                    "ebitda_to_net_pat": round(_to_float(eb_np) * 100, 1) if eb_np is not None else None,
                    "costs_to_pat": round(_to_float(c_pat) * 100, 1) if c_pat is not None else None,
                    "roe_monthly": round(_to_float(roe_m) * 100, 1) if roe_m is not None else 0.0,
                    "ebitda_to_net_pat_12m": round(_to_float(eb_np_12) * 100, 1) if eb_np_12 is not None else None,
                    "costs_to_pat_12m": round(_to_float(c_pat_12) * 100, 1) if c_pat_12 is not None else None,
                    "roe_12m": round(_to_float(roe_12) * 100, 1) if roe_12 is not None else 0.0,
                    "ebitda": round(_to_float(row.get("ebitda")), 2),
                    "costs": round(_to_float(row.get("costs")), 2),
                }
            )

        return {
            "months": months,
            "groups": enriched_groups,
            "monthly_summary": monthly_summary,
            "latest": monthly_summary[-1] if monthly_summary else None,
        }

    # -------------------------------------------------------------------------
    # Metas & Check-ins (Firestore + BigQuery)
    # -------------------------------------------------------------------------
    def _sync_automatic_metrics(self, goals: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not any(g.get("metric_type") == "automatic_bq" for g in goals):
            return goals

        latest_nw: Optional[float] = None
        nw_rows = self._query(
            f"SELECT net_worth_brl FROM {self._tbl('v_balance_sheet_monthly')} ORDER BY competence_month DESC LIMIT 1"
        )
        if nw_rows:
            latest_nw = round(_to_float(nw_rows[0]["net_worth_brl"]), 2)

        ebitda_by_year: dict[int, float] = {}
        costs_by_year: dict[int, float] = {}
        for row in self._query(
            f"SELECT year, SUM(ebitda) AS total_ebitda, ABS(SUM(costs)) AS total_costs FROM {self._tbl('v_pl_monthly')} GROUP BY year"
        ):
            ebitda_by_year[int(row["year"])] = round(_to_float(row["total_ebitda"]), 2)
            costs_by_year[int(row["year"])] = round(_to_float(row["total_costs"]), 2)

        gym_by_year: dict[int, int] = {}
        for row in self._query(
            f"""
            SELECT EXTRACT(YEAR FROM workout_date) AS yr, COUNT(*) AS sessions
            FROM {self._tbl('fact_workouts')}
            WHERE counts_as_gym = TRUE
            GROUP BY yr
            """
        ):
            gym_by_year[int(row["yr"])] = int(row["sessions"])

        for g in goals:
            if g.get("metric_type") != "automatic_bq":
                continue
            key = g.get("metric_key")
            goal_year = int(str(g.get("start_date", datetime.now().year))[:4])
            if key == "net_worth_brl" and latest_nw is not None:
                g["current_value"] = latest_nw
            elif key == "ebitda_ytd" and goal_year in ebitda_by_year:
                g["current_value"] = ebitda_by_year[goal_year]
            elif key == "costs_ytd" and goal_year in costs_by_year:
                g["current_value"] = costs_by_year[goal_year]
            elif key == "gym_sessions":
                baseline = int(g.get("baseline_value") or 0)
                g["current_value"] = baseline + gym_by_year.get(goal_year, 0)
        return goals

    def list_goals(self, category: Optional[str] = None, period_type: Optional[str] = None) -> list[dict[str, Any]]:
        from .repository import compute_goal_progress

        docs = [d.to_dict() | {"goal_id": d.id} for d in self.fs.collection("goals").stream()]
        if category:
            docs = [d for d in docs if d.get("category") == category]
        if period_type:
            docs = [d for d in docs if d.get("period_type") == period_type]

        docs.sort(key=lambda d: (d.get("category", ""), d.get("created_at", "")))
        docs = self._sync_automatic_metrics(docs)

        result = []
        for d in docs:
            enriched = compute_goal_progress(d)
            enriched["recent_checkins"] = d.get("recent_checkins", [])[:5]
            result.append(enriched)
        return result

    def create_goal(self, payload: GoalCreate) -> dict[str, Any]:
        from .repository import compute_goal_progress, slugify

        now_iso = datetime.now(timezone.utc).isoformat()
        goal_id = f"{payload.category.lower()}_{slugify(payload.title)[:24]}_{uuid.uuid4().hex[:4]}"
        doc_data = {
            "goal_id": goal_id,
            "title": payload.title.strip(),
            "category": payload.category,
            "period_type": payload.period_type,
            "start_date": payload.start_date,
            "end_date": payload.end_date,
            "metric_type": payload.metric_type,
            "metric_key": payload.metric_key,
            "target_value": payload.target_value,
            "current_value": payload.current_value,
            "unit": payload.unit,
            "direction": payload.direction,
            "notes": payload.notes,
            "recent_checkins": [],
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        self.fs.collection("goals").document(goal_id).set(doc_data)
        return compute_goal_progress(doc_data)

    def update_goal(self, goal_id: str, payload: GoalUpdate) -> dict[str, Any]:
        from .repository import compute_goal_progress

        updates = payload.model_dump(exclude_none=True)
        if not updates:
            raise ValueError("Nenhum campo fornecido para atualização.")
        ref = self.fs.collection("goals").document(goal_id)
        snap = ref.get()
        if not snap.exists:
            raise KeyError(f"Meta '{goal_id}' não encontrada.")

        updates["updated_at"] = datetime.now(timezone.utc).isoformat()
        ref.update(updates)
        updated = ref.get().to_dict() | {"goal_id": goal_id}
        return compute_goal_progress(updated)

    def delete_goal(self, goal_id: str) -> None:
        ref = self.fs.collection("goals").document(goal_id)
        if not ref.get().exists:
            raise KeyError(f"Meta '{goal_id}' não encontrada.")
        ref.delete()

    def add_goal_checkin(self, goal_id: str, payload: GoalCheckinCreate) -> dict[str, Any]:
        from .repository import compute_goal_progress

        ref = self.fs.collection("goals").document(goal_id)
        snap = ref.get()
        if not snap.exists:
            raise KeyError(f"Meta '{goal_id}' não encontrada.")

        goal = snap.to_dict() | {"goal_id": goal_id}
        now_iso = datetime.now(timezone.utc).isoformat()
        checkin_id = f"chk_{uuid.uuid4().hex[:10]}"

        new_val = float(goal["current_value"])
        if payload.value_absolute is not None:
            new_val = float(payload.value_absolute)
        elif payload.value_delta is not None:
            new_val = round(new_val + float(payload.value_delta), 2)

        checkin_doc = {
            "checkin_id": checkin_id,
            "goal_id": goal_id,
            "category": goal["category"],
            "checkin_date": payload.checkin_date,
            "value_delta": payload.value_delta,
            "value_absolute": payload.value_absolute,
            "title": payload.title,
            "notes": payload.notes,
            "created_at": now_iso,
        }
        ref.collection("checkins").document(checkin_id).set(checkin_doc)

        recent = [checkin_doc] + list(goal.get("recent_checkins", []))[:9]
        ref.update({"current_value": new_val, "recent_checkins": recent, "updated_at": now_iso})

        # Registra também no BigQuery para histórico analítico
        bq_sql = f"""
        INSERT INTO {self._tbl('fact_goal_checkins')}
        (checkin_id, goal_id, category, checkin_date, value_delta, value_absolute, title, notes, created_at)
        VALUES (@checkin_id, @goal_id, @category, DATE(@checkin_date), CAST(@value_delta AS NUMERIC), CAST(@value_absolute AS NUMERIC), @title, @notes, CURRENT_TIMESTAMP())
        """
        self._query(
            bq_sql,
            [
                bigquery.ScalarQueryParameter("checkin_id", "STRING", checkin_id),
                bigquery.ScalarQueryParameter("goal_id", "STRING", goal_id),
                bigquery.ScalarQueryParameter("category", "STRING", goal["category"]),
                bigquery.ScalarQueryParameter("checkin_date", "STRING", payload.checkin_date),
                bigquery.ScalarQueryParameter("value_delta", "FLOAT64", payload.value_delta),
                bigquery.ScalarQueryParameter("value_absolute", "FLOAT64", payload.value_absolute),
                bigquery.ScalarQueryParameter("title", "STRING", payload.title),
                bigquery.ScalarQueryParameter("notes", "STRING", payload.notes),
            ],
        )

        updated = {**goal, "current_value": new_val, "recent_checkins": recent, "updated_at": now_iso}
        return {"checkin_id": checkin_id, "goal": compute_goal_progress(updated)}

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
            "backend_mode": "gcp",
            "gcp_project_id": self.project_id,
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
