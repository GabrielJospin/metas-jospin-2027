#!/usr/bin/env bash
set -euo pipefail

# =============================================================================
# Setup GCP — Metas Jospin 2027
# Projeto: metas-jospin | Dataset BigQuery: metas_jospin | Região: southamerica-east1
# =============================================================================

PROJECT_ID="${GCP_PROJECT_ID:-metas-jospin}"
REGION="${GCP_REGION:-southamerica-east1}"
DATASET_ID="${BQ_DATASET:-metas_jospin}"

echo "==> 1. Configurando projeto GCP ativo: ${PROJECT_ID}"
gcloud config set project "${PROJECT_ID}"

echo "==> 2. Habilitando APIs essenciais (BigQuery, Firestore, Cloud Run, Scheduler, Secret Manager)..."
gcloud services enable \
  bigquery.googleapis.com \
  firestore.googleapis.com \
  run.googleapis.com \
  cloudscheduler.googleapis.com \
  secretmanager.googleapis.com

echo "==> 3. Criando dataset BigQuery '${DATASET_ID}' em ${REGION} (idempotente)..."
bq --project_id="${PROJECT_ID}" --location="${REGION}" mk --dataset --exists_ok "${PROJECT_ID}:${DATASET_ID}" 2>/dev/null \
  || bq --project_id="${PROJECT_ID}" --location="${REGION}" mk --dataset "${PROJECT_ID}:${DATASET_ID}" 2>/dev/null \
  || echo "    Dataset ${DATASET_ID} já existe."

echo "==> 4. Aplicando DDL de tabelas (data/bigquery/01_tables.sql)..."
bq --project_id="${PROJECT_ID}" --location="${REGION}" query --use_legacy_sql=false < data/bigquery/01_tables.sql

echo "==> 5. Aplicando Views analíticas (data/bigquery/02_views.sql)..."
bq --project_id="${PROJECT_ID}" --location="${REGION}" query --use_legacy_sql=false < data/bigquery/02_views.sql

echo "==> 6. Verificando banco Firestore (Native mode)..."
gcloud firestore databases describe --project="${PROJECT_ID}" >/dev/null 2>&1 \
  || gcloud firestore databases create --project="${PROJECT_ID}" --location="${REGION}" --type=firestore-native

echo "==> 7. Pronto! Para migrar o histórico 2026 para o BigQuery, execute:"
echo "    python3 data/migration/migrate_2026.py --target bigquery --project ${PROJECT_ID}"
