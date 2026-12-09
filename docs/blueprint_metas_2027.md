# Blueprint Técnico — Metas Jospin 2027

## 1. Visão Geral e Arquitetura GCP

Sistema pessoal modular para acompanhamento de metas 2027 (Financeiro, Saúde, Estudos e Outros), P&L mensal, Balanço Patrimonial e insights inteligentes, otimizado para **custo ~R\$ 0/mês** no *free tier* permanente do Google Cloud.

```mermaid
flowchart LR
    subgraph Fontes["Fontes de Dados"]
        Pierre["API Pierre Finance (Open Finance)"]
        Strava["Amazfit -> Zepp -> Strava API/Webhook"]
        PTAX["Banco Central (PTAX Dólar)"]
        Manual["Inputs Manuais (Patrimônio, Peso, Estudos, Outros)"]
    end

    subgraph GCP_Jobs["Ingestão (Python / Cloud Run Jobs)"]
        Scheduler["Cloud Scheduler"]
        SyncPierre["sync-pierre"]
        SyncStrava["sync-strava"]
        SyncPTAX["sync-ptax"]
        Secrets["Secret Manager"]
    end

    subgraph Dados["Camada Híbrida de Dados"]
        FS["Firestore (Metas, Regras, Inputs Rápidos)"]
        BQ["BigQuery (Histórico, P&L, Balanço, Views SQL)"]
    end

    subgraph App["Aplicação (Cloud Run)"]
        API["Backend API (Python / FastAPI)"]
        Web["Dashboard Web (Next.js / TypeScript)"]
        Auth["Firebase Auth (Google Sign-In)"]
        Gemini["Gemini API (Insights & Projeções)"]
    end

    Pierre --> SyncPierre
    Strava --> SyncStrava
    PTAX --> SyncPTAX
    Scheduler --> SyncPierre
    Scheduler --> SyncPTAX
    Secrets -.-> SyncPierre
    Secrets -.-> SyncStrava

    SyncPierre --> BQ
    SyncStrava --> BQ
    SyncPTAX --> BQ

    Manual --> Web
    Web <--> Auth
    Web <--> API
    API <--> FS
    API <--> BQ
    API <--> Gemini
```

---

## 2. Decisões Técnicas Fechadas

| Componente | Tecnologia | Justificativa |
| :--- | :--- | :--- |
| **Frontend** | Next.js (App Router + TypeScript + Tailwind + Recharts) | Interface moderna de dashboard executivo, fácil de hospedar no Cloud Run |
| **Backend & Jobs** | **Python 3.12** (FastAPI + Google Cloud SDK) | Preferência do autor por Python e ecossistema nativo para BigQuery/IA |
| **Banco Operacional** | **Firestore** | Baixa latência para CRUD de metas (anuais, trimestrais, períodos livres), regras e formulários |
| **Data Warehouse** | **BigQuery** | Familiaridade + SQL nativo para P&L, Balanço, Indicadores 12m e histórico 2026 |
| **Saúde (Academia)** | **Amazfit → Zepp → Strava → GCP** | Contorna descontinuação da API REST do Google Fit com webhooks estáveis |
| **Financeiro (Gastos/Receitas)** | **API do Pierre Finance** (`Bearer sk-...`) | Transações já categorizadas via Open Finance, sincronizadas 1x/dia |
| **Segurança** | **Firebase Auth (Google)** + **Secret Manager** | Acesso restrito apenas à conta Google do autor; chaves fora do código |

---

## 3. Modelo de Dados

### BigQuery (`metas_jospin`)
- `data/bigquery/01_tables.sql`:
  - `raw_pierre_transactions`: transações do Pierre mapeadas para as 15 linhas do P&L.
  - `fact_pl_manual_entries`: migração do histórico 2026 + ajustes manuais de P&L.
  - `fact_balance_sheet_monthly`: fechamento mensal (Ativos Nacional, Internacional em US\$, Imobilizados, Passivos).
  - `dim_fx_rates`: histórico mensal de câmbio (PTAX / manual).
  - `fact_workouts`: treinos vindos do Strava (`counts_as_gym`).
  - `fact_weight_logs`: histórico manual de peso.
  - `fact_goal_checkins`: check-ins manuais de Estudos e Outros.
- `data/bigquery/02_views.sql`:
  - `v_pl_by_category` e `v_pl_monthly`: Net-Revenue, Costs, EBITDA e Margem EBITDA.
  - `v_balance_sheet_monthly`: Patrimônio Líquido (com conversão USD → BRL corrigida) e Evolução Mensal.
  - `v_financial_indicators`: Solvência, EBITDA/Net-Pat., COSTS/PAT e ROE (mensal e janela móvel 12m).

### Firestore (Operacional)
- `goals/{goalId}`: título, categoria (`FINANCEIRO`, `SAUDE`, `ESTUDO`, `OUTROS`), período (`ANUAL`, `TRIMESTRAL`, `CUSTOM`), `start_date`, `end_date`, `metric_type` (`automatic_bq` ou `manual_checkin`), `target_value`, `unit`, `direction` (`higher_is_better` ou `lower_is_better`).
- `category_mappings/{pierreCategory}`: mapa de categorias do Pierre → linhas exatas do P&L.
- `balance_accounts/{accountId}`: catálogo de contas do Balanço Patrimonial.

---

## 4. Plano de Execução em 3 Fases

### Fase 1 — Fundação + Migração 2026 + Dashboard Core
1. **Setup GCP**: configurar projeto GCP, criar dataset `metas_jospin` no BigQuery, rodar `01_tables.sql` e `02_views.sql`, ativar Firestore.
2. **Migração 2026**: script Python para importar os dados de Jan–Dez/2026 da planilha do Google Sheets para o BigQuery.
3. **API FastAPI (`services/api`)**: endpoints para Dashboard Consolidado, P&L Mensal, Balanço Patrimonial (leitura + input mensal), CRUD de Metas 2027 e Check-ins manuais.
4. **Dashboard Web (`apps/web`)**:
   - Visão Geral de **Metas 2027** (cards com progresso, ritmo e filtro por período).
   - Tela **P&L Mensal** (DRE completa + gráficos + comparativo 2026 vs 2027).
   - Tela **Balanço Patrimonial** (fechamento mensal + evolução + indicadores mensais e 12m).
   - Tela **Saúde / Estudos / Outros**.

### Fase 2 — Conectores Automáticos
1. **`services/sync-pierre`**: Cloud Run Job diário puxando transações do Pierre para o BigQuery.
2. **`services/sync-strava`**: OAuth Strava + webhook/job registrando treinos da pulseira Amazfit no BigQuery.
3. **`services/sync-ptax`**: busca mensal da taxa PTAX do Banco Central.

### Fase 3 — Insights com Gemini & Deploy Final
1. **`services/insights-engine`**: geração automática de resumos executivos e alertas de ritmo com **Gemini API**.
2. **Autenticação & Deploy**: Firebase Auth + deploy no Cloud Run.
