-- =============================================================================
-- Metas Jospin 2027 — BigQuery Analytical Views
-- Projeto GCP: `metas-jospin` | Dataset: `metas_jospin`
-- =============================================================================

-- 1. P&L Mensal por Categoria (une transações do Pierre + ajustes/migração 2026)
CREATE OR REPLACE VIEW `metas_jospin.v_pl_by_category` AS
WITH combined AS (
  SELECT
    competence_month,
    pl_group,
    pl_category,
    amount_brl
  FROM `metas_jospin.raw_pierre_transactions`
  WHERE pl_group IN ('RECEITA', 'CUSTO')

  UNION ALL

  SELECT
    competence_month,
    pl_group,
    pl_category,
    amount_brl
  FROM `metas_jospin.fact_pl_manual_entries`
  WHERE pl_group IN ('RECEITA', 'CUSTO')
)
SELECT
  competence_month,
  EXTRACT(YEAR FROM competence_month) AS year,
  EXTRACT(MONTH FROM competence_month) AS month,
  pl_group,
  pl_category,
  SUM(amount_brl) AS total_brl
FROM combined
GROUP BY 1, 2, 3, 4, 5;

-- 2. P&L Mensal Consolidado (Net-Revenue, Costs, EBITDA, Margem EBITDA)
CREATE OR REPLACE VIEW `metas_jospin.v_pl_monthly` AS
SELECT
  competence_month,
  year,
  month,
  SUM(IF(pl_group = 'RECEITA', total_brl, 0)) AS net_revenue,
  SUM(IF(pl_group = 'CUSTO', total_brl, 0)) AS costs,
  SUM(total_brl) AS ebitda,
  SAFE_DIVIDE(
    SUM(total_brl),
    SUM(IF(pl_group = 'RECEITA', total_brl, 0))
  ) AS ebitda_margin
FROM `metas_jospin.v_pl_by_category`
GROUP BY 1, 2, 3;

-- 3A. Balanço Patrimonial Dinâmico por Grupo de Ativos/Passivos
CREATE OR REPLACE VIEW `metas_jospin.v_balance_sheet_by_group` AS
SELECT
  f.competence_month,
  f.group_id,
  COALESCE(g.group_name, f.group_id) AS group_name,
  COALESCE(g.nature, f.nature) AS nature,
  COALESCE(g.default_currency, f.currency) AS default_currency,
  COALESCE(g.color_hex, '#10b981') AS color_hex,
  COALESCE(g.display_order, 999) AS display_order,
  SUM(f.amount_original) AS total_original,
  SUM(f.amount_brl) AS total_brl
FROM `metas_jospin.fact_balance_sheet_monthly` f
LEFT JOIN `metas_jospin.dim_asset_groups` g
  USING (group_id)
GROUP BY 1, 2, 3, 4, 5, 6, 7;

-- 3B. Balanço Patrimonial Consolidado (dinâmico para qualquer grupo + conversão USD -> BRL corrigida!)
CREATE OR REPLACE VIEW `metas_jospin.v_balance_sheet_monthly` AS
WITH monthly AS (
  SELECT
    competence_month,
    SUM(IF(nature = 'ATIVO', total_brl, 0)) AS total_assets_brl,
    SUM(IF(nature = 'PASSIVO', total_brl, 0)) AS total_liabilities_brl,
    SUM(IF(group_id = 'ativos_nacionais', total_brl, 0)) AS assets_national_brl,
    SUM(IF(group_id = 'ativos_internacionais', total_original, 0)) AS assets_international_usd,
    SUM(IF(group_id = 'ativos_internacionais', total_brl, 0)) AS assets_international_brl,
    SUM(IF(group_id = 'ativos_imobilizados', total_brl, 0)) AS assets_fixed_brl
  FROM `metas_jospin.v_balance_sheet_by_group`
  GROUP BY 1
),
with_net_worth AS (
  SELECT
    *,
    total_assets_brl - total_liabilities_brl AS net_worth_brl
  FROM monthly
)
SELECT
  *,
  net_worth_brl - LAG(net_worth_brl) OVER (ORDER BY competence_month) AS monthly_delta_brl,
  SAFE_DIVIDE(
    net_worth_brl - LAG(net_worth_brl) OVER (ORDER BY competence_month),
    LAG(net_worth_brl) OVER (ORDER BY competence_month)
  ) AS monthly_delta_pct
FROM with_net_worth;

-- 4. Indicadores Financeiros & Patrimoniais (Mensais e Janela Móvel 12m)
CREATE OR REPLACE VIEW `metas_jospin.v_financial_indicators` AS
WITH joined AS (
  SELECT
    b.competence_month,
    b.total_assets_brl,
    b.total_liabilities_brl,
    b.net_worth_brl,
    b.monthly_delta_brl,
    b.monthly_delta_pct,
    p.net_revenue,
    p.costs,
    p.ebitda,
    p.ebitda_margin
  FROM `metas_jospin.v_balance_sheet_monthly` b
  LEFT JOIN `metas_jospin.v_pl_monthly` p
    USING (competence_month)
)
SELECT
  competence_month,
  net_revenue,
  costs,
  ebitda,
  ebitda_margin,
  total_assets_brl,
  total_liabilities_brl,
  net_worth_brl,
  monthly_delta_brl,
  monthly_delta_pct,
  -- Indicadores mensais (espelhando a planilha 2026)
  SAFE_DIVIDE(total_assets_brl, total_liabilities_brl) AS solvency_ratio,
  SAFE_DIVIDE(ebitda, monthly_delta_brl) AS ebitda_to_net_pat,
  SAFE_DIVIDE(costs, net_worth_brl) AS costs_to_pat,
  SAFE_DIVIDE(monthly_delta_brl, net_worth_brl) AS roe_monthly,
  -- Indicadores acumulados 12 meses (janela móvel)
  SAFE_DIVIDE(
    SUM(ebitda) OVER (ORDER BY competence_month ROWS BETWEEN 11 PRECEDING AND CURRENT ROW),
    SUM(monthly_delta_brl) OVER (ORDER BY competence_month ROWS BETWEEN 11 PRECEDING AND CURRENT ROW)
  ) AS ebitda_to_net_pat_12m,
  SAFE_DIVIDE(
    SUM(costs) OVER (ORDER BY competence_month ROWS BETWEEN 11 PRECEDING AND CURRENT ROW),
    SUM(net_worth_brl) OVER (ORDER BY competence_month ROWS BETWEEN 11 PRECEDING AND CURRENT ROW)
  ) AS costs_to_pat_12m,
  SAFE_DIVIDE(
    SUM(monthly_delta_brl) OVER (ORDER BY competence_month ROWS BETWEEN 11 PRECEDING AND CURRENT ROW),
    SUM(net_worth_brl) OVER (ORDER BY competence_month ROWS BETWEEN 11 PRECEDING AND CURRENT ROW)
  ) AS roe_12m
FROM joined;
