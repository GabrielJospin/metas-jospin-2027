# Metas Jospin

Sistema pessoal modular e multi-ano para acompanhamento de metas (Financeiro, Saúde, Estudos e Outros), P&L mensal, Balanço Patrimonial com **grupos dinâmicos de ativos/passivos**, conectores automáticos e insights com Gemini — rodando no Google Cloud Platform (GCP) com custo próximo a **R\$ 0/mês**.

## Arquitetura

- **`apps/web`**: Dashboard Web em Next.js (TypeScript + Tailwind CSS + Recharts + Firebase Auth).
- **`services/api`**: Backend REST em Python (FastAPI) com suporte dual (`DATA_BACKEND=local` via SQLite ou `DATA_BACKEND=gcp` via BigQuery + Firestore).
- **`services/sync-ptax`**: Conector diário da cotação oficial PTAX (Banco Central → BigQuery).
- **`services/sync-pierre`**: Conector diário Open Finance (Pierre Finance → BigQuery, janela deslizante de 30 dias via `MERGE`).
- **`services/sync-strava`**: Conector diário de treinos (Amazfit → Zepp → Strava → BigQuery).
- **`data/bigquery/`**: DDL das tabelas e views analíticas (`v_pl_by_category`, `v_pl_monthly`, `v_balance_sheet_by_group`, `v_balance_sheet_monthly`, `v_financial_indicators`).
- **`infra/`**: Scripts de provisionamento (`setup_gcp.sh`), deploy dos jobs (`deploy_jobs.sh`) e deploy da aplicação (`deploy_app.sh`).

---

## Rodando Localmente (com dados fictícios de exemplo)

1. Copie `.env.example` para `.env` e ajuste se necessário.
2. Popule o SQLite local com o exemplo fictício:
   ```bash
   python3 -c "
   import json
   from pathlib import Path
   import sys
   sys.path.insert(0, 'data/migration')
   import migrate_2026
   seed = json.loads(Path('data/migration/seed_example.json').read_text())
   migrate_2026.migrate_to_sqlite(Path('data/local_dev.db'), migrate_2026.build_rows(seed))
   "
   ```
3. Suba a API FastAPI (porta 8000):
   ```bash
   cd services/api
   python3 -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   uvicorn app.main:app --reload --port 8000
   ```
4. Suba o Frontend Next.js (porta 3000):
   ```bash
   cd apps/web
   npm ci && npm run dev
   ```

---

## GitHub Actions CI/CD

O workflow [`.github/workflows/ci-cd.yml`](.github/workflows/ci-cd.yml) executa automaticamente:
- **CI (em todo PR e push):** testes Python (API, GCPRepository, conectores) + `tsc --noEmit` + `npm run build`.
- **CD (em push na `main`):** deploy automático da API, Dashboard Web e Cloud Run Jobs no GCP.

Para ativar o deploy automático em **Settings → Secrets and variables → Actions → Repository secrets**, configure:

| Secret | Descrição |
| :--- | :--- |
| `GCP_SA_KEY` | JSON da Service Account de deploy no GCP |
| `GCP_PROJECT_ID` | ID do projeto GCP |
| `ALLOWED_EMAIL` | E-mail Google autorizado a acessar o Dashboard |
| `FIREBASE_PROJECT_ID` | ID do projeto Firebase Auth |
| `FIREBASE_AUTH_DOMAIN` | `<firebase-project>.firebaseapp.com` |
| `FIREBASE_API_KEY` | Web API Key do Firebase App |
| `FIREBASE_APP_ID` | Web App ID do Firebase App |

> **Segurança:** nunca commite arquivos `.env`, `*.db`, chaves JSON ou `data/migration/seed_2026.json` — todos estão bloqueados no `.gitignore`.
