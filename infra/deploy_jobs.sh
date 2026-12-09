#!/usr/bin/env bash
set -euo pipefail

# =============================================================================
# Deploy dos Conectores (Cloud Run Jobs + Cloud Scheduler) — Metas Jospin
# Projeto: metas-jospin | Região: southamerica-east1
# =============================================================================

PROJECT_ID="${GCP_PROJECT_ID:-metas-jospin}"
REGION="${GCP_REGION:-southamerica-east1}"
REPO_NAME="metas-jospin-jobs"
SA_EMAIL="metas-jospin-jobs@${PROJECT_ID}.iam.gserviceaccount.com"
SKIP_BOOTSTRAP="${SKIP_BOOTSTRAP:-false}"

if [ "${SKIP_BOOTSTRAP}" != "true" ]; then
  echo "==> 1. Habilitando Artifact Registry e Cloud Build..."
  gcloud services enable artifactregistry.googleapis.com cloudbuild.googleapis.com --project="${PROJECT_ID}"

  echo "==> 2. Criando Service Account dedicada para os Jobs (idempotente)..."
  gcloud iam service-accounts describe "${SA_EMAIL}" --project="${PROJECT_ID}" >/dev/null 2>&1 \
    || gcloud iam service-accounts create metas-jospin-jobs \
         --display-name="Metas Jospin Sync Jobs" \
         --project="${PROJECT_ID}"

  for role in roles/bigquery.dataEditor roles/bigquery.jobUser roles/datastore.user roles/secretmanager.secretAccessor roles/run.invoker; do
    gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
      --member="serviceAccount:${SA_EMAIL}" \
      --role="${role}" --quiet >/dev/null
  done

  echo "==> 3. Criando repositório Artifact Registry (idempotente)..."
  gcloud artifacts repositories describe "${REPO_NAME}" --location="${REGION}" --project="${PROJECT_ID}" >/dev/null 2>&1 \
    || gcloud artifacts repositories create "${REPO_NAME}" \
         --repository-format=docker \
         --location="${REGION}" \
         --project="${PROJECT_ID}"
else
  echo "==> Pulando bootstrap de IAM/APIs (SKIP_BOOTSTRAP=true)."
fi

deploy_job() {
  local name="$1"
  local dir="$2"
  local schedule="$3"
  local image="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO_NAME}/${name}:latest"

  echo "==> Build & Deploy Cloud Run Job: ${name}"
  gcloud builds submit "${dir}" --tag "${image}" --project="${PROJECT_ID}" --quiet
  gcloud run jobs deploy "${name}" \
    --image "${image}" \
    --region "${REGION}" \
    --service-account "${SA_EMAIL}" \
    --set-env-vars "GCP_PROJECT_ID=${PROJECT_ID},BQ_DATASET=metas_jospin" \
    --project "${PROJECT_ID}"

  echo "==> Agendando Cloud Scheduler (${schedule} BRT) para ${name}..."
  local uri="https://${REGION}-run.googleapis.com/apis/run.googleapis.com/v1/namespaces/${PROJECT_ID}/jobs/${name}:run"
  gcloud scheduler jobs create http "sched-${name}" \
    --location="${REGION}" \
    --schedule="${schedule}" \
    --time-zone="America/Sao_Paulo" \
    --uri="${uri}" \
    --http-method=POST \
    --oauth-service-account-email="${SA_EMAIL}" \
    --project="${PROJECT_ID}" 2>/dev/null \
  || gcloud scheduler jobs update http "sched-${name}" \
    --location="${REGION}" \
    --schedule="${schedule}" \
    --time-zone="America/Sao_Paulo" \
    --uri="${uri}" \
    --http-method=POST \
    --oauth-service-account-email="${SA_EMAIL}" \
    --project="${PROJECT_ID}"
}

deploy_job "sync-ptax"   "services/sync-ptax"   "0 19 * * 1-5"
deploy_job "sync-pierre" "services/sync-pierre" "0 7 * * *"
deploy_job "sync-strava" "services/sync-strava" "0 23 * * *"

echo "==> Pronto! Jobs implantados e agendados no projeto ${PROJECT_ID}."
echo "    Lembre-se de criar os secrets no Secret Manager antes de rodar Pierre/Strava:"
echo "      echo -n 'sk-...' | gcloud secrets create pierre-api-key --data-file=- --project=${PROJECT_ID}"
echo "      echo -n '...'    | gcloud secrets create strava-client-id --data-file=- --project=${PROJECT_ID}"
echo "      echo -n '...'    | gcloud secrets create strava-client-secret --data-file=- --project=${PROJECT_ID}"
echo "      echo -n '...'    | gcloud secrets create strava-refresh-token --data-file=- --project=${PROJECT_ID}"
