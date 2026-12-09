-- =============================================================================
-- Metas Jospin 2027 — BigQuery Tables (DDL)
-- Projeto GCP: `metas-jospin`
-- Dataset: `metas_jospin` (região: southamerica-east1)
-- =============================================================================

-- 1. Transações brutas vindas da API do Pierre Finance
CREATE TABLE IF NOT EXISTS `metas_jospin.raw_pierre_transactions` (
  transaction_id STRING NOT NULL,
  account_id STRING,
  account_name STRING,
  transaction_date DATE NOT NULL,
  competence_month DATE NOT NULL, -- sempre primeiro dia do mês (ex: 2027-01-01)
  description STRING,
  amount_brl NUMERIC NOT NULL,    -- positivo = receita, negativo = custo
  pierre_category STRING,
  pl_group STRING,                -- 'RECEITA' | 'CUSTO' | 'IGNORAR' (ex: transferências internas)
  pl_category STRING,             -- mapeado para as 15 categorias do P&L
  is_manual_override BOOL DEFAULT FALSE,
  ingested_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
PARTITION BY competence_month
CLUSTER BY pl_group, pl_category;

-- 2. Lançamentos manuais / histórico consolidado de P&L (inclui migração 2026)
CREATE TABLE IF NOT EXISTS `metas_jospin.fact_pl_manual_entries` (
  entry_id STRING NOT NULL,
  competence_month DATE NOT NULL, -- primeiro dia do mês
  pl_group STRING NOT NULL,       -- 'RECEITA' | 'CUSTO'
  pl_category STRING NOT NULL,    -- Salário, Outros, Educação, Transporte, etc.
  amount_brl NUMERIC NOT NULL,    -- positivo para receita, negativo para custo
  source STRING NOT NULL,         -- 'migracao_2026' | 'ajuste_manual'
  notes STRING,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
PARTITION BY competence_month;

-- 3A. Dimensão Dinâmica de Grupos de Ativos e Passivos (Balanço Patrimonial)
-- Permite criar novos grupos (ex: Criptoativos, FIIs, Reserva de Emergência) sem alterar SQL
CREATE TABLE IF NOT EXISTS `metas_jospin.dim_asset_groups` (
  group_id STRING NOT NULL,       -- slug único: 'ativos_nacionais', 'ativos_internacionais', 'cripto', etc.
  group_name STRING NOT NULL,     -- nome exibido no dashboard
  nature STRING NOT NULL,         -- 'ATIVO' | 'PASSIVO'
  default_currency STRING DEFAULT 'BRL' NOT NULL, -- 'BRL' | 'USD' | 'EUR'
  color_hex STRING DEFAULT '#10b981',
  display_order INT64 DEFAULT 100 NOT NULL,
  is_active BOOL DEFAULT TRUE NOT NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP(),
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
);

-- 3B. Dimensão de Contas / Linhas dentro de cada Grupo de Ativos/Passivos
CREATE TABLE IF NOT EXISTS `metas_jospin.dim_balance_accounts` (
  account_id STRING NOT NULL,     -- slug único: 'tesouro_direto', 'renda_variavel', etc.
  group_id STRING NOT NULL,       -- referência a dim_asset_groups.group_id
  account_name STRING NOT NULL,
  institution STRING,             -- corretora/banco opcional (ex: 'XP Investimentos')
  currency STRING DEFAULT 'BRL' NOT NULL, -- 'BRL' | 'USD' | 'EUR'
  display_order INT64 DEFAULT 100 NOT NULL,
  is_active BOOL DEFAULT TRUE NOT NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP(),
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
);

-- 3C. Fechamento Mensal do Balanço Patrimonial (input manual mensal)
CREATE TABLE IF NOT EXISTS `metas_jospin.fact_balance_sheet_monthly` (
  snapshot_id STRING NOT NULL,
  competence_month DATE NOT NULL, -- primeiro dia do mês
  group_id STRING NOT NULL,       -- referência a dim_asset_groups.group_id
  account_id STRING NOT NULL,     -- referência a dim_balance_accounts.account_id
  account_name STRING NOT NULL,   -- nome da conta no momento do fechamento
  nature STRING NOT NULL,         -- 'ATIVO' | 'PASSIVO'
  currency STRING NOT NULL,       -- 'BRL' | 'USD' | 'EUR'
  amount_original NUMERIC NOT NULL,
  fx_rate_brl NUMERIC NOT NULL,   -- 1.0 para BRL; PTAX ou manual para moedas estrangeiras
  amount_brl NUMERIC NOT NULL,    -- amount_original * fx_rate_brl
  notes STRING,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
PARTITION BY competence_month
CLUSTER BY nature, group_id, account_id;

-- 4. Cotação mensal de moedas (PTAX / fechamento)
CREATE TABLE IF NOT EXISTS `metas_jospin.dim_fx_rates` (
  competence_month DATE NOT NULL,
  currency STRING NOT NULL,       -- 'USD' | 'EUR'
  rate_brl NUMERIC NOT NULL,
  source STRING,                  -- 'bcb_ptax' | 'migracao_2026' | 'manual'
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
);

-- 5. Saúde — Treinos sincronizados via Zepp -> Strava
CREATE TABLE IF NOT EXISTS `metas_jospin.fact_workouts` (
  workout_id STRING NOT NULL,     -- ID da atividade no Strava
  workout_date DATE NOT NULL,
  started_at TIMESTAMP NOT NULL,
  sport_type STRING NOT NULL,     -- 'WeightTraining', 'Workout', 'Run', etc.
  title STRING,
  duration_minutes NUMERIC,
  calories INT64,
  avg_heart_rate NUMERIC,
  counts_as_gym BOOL NOT NULL,    -- flag para contar na meta de idas à academia
  source STRING DEFAULT 'strava',
  ingested_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
PARTITION BY workout_date;

-- 6. Saúde — Evolução de Peso (input manual)
CREATE TABLE IF NOT EXISTS `metas_jospin.fact_weight_logs` (
  log_id STRING NOT NULL,
  measured_at DATE NOT NULL,
  weight_kg NUMERIC NOT NULL,
  body_fat_pct NUMERIC,
  notes STRING,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
PARTITION BY measured_at;

-- 7. Estudos e Outros — Registros de progresso (input manual)
CREATE TABLE IF NOT EXISTS `metas_jospin.fact_goal_checkins` (
  checkin_id STRING NOT NULL,
  goal_id STRING NOT NULL,        -- referência ao documento da meta no Firestore
  category STRING NOT NULL,       -- 'FINANCEIRO' | 'SAUDE' | 'ESTUDO' | 'OUTROS'
  checkin_date DATE NOT NULL,
  value_delta NUMERIC,            -- incremento (ex: +1 livro, +1 certificado, +10 horas)
  value_absolute NUMERIC,         -- valor acumulado/absoluto (opcional)
  title STRING,                   -- ex: nome do livro ou curso concluído
  notes STRING,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
PARTITION BY checkin_date
CLUSTER BY category, goal_id;
