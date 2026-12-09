#!/usr/bin/env bash
set -euo pipefail

# =============================================================================
# Deploy da Aplicação Web + API no Cloud Run — Metas Jospin
# Projeto: metas-jospin | Região: southamerica-east1 | Scale-to-zero (custo ~R$ 0)
#
# Para ativar Firebase Auth em produção, exporte antes de rodar:
#   export AUTH_ENABLED=true
#   export FIREBASE_API_KEY="AIza..."
#   export FIREBASE_AUTH_DOMAIN="metas-jospin.firebaseapp.com"
#   export FIREBASE_APP_ID="1:000000000000:web:..."
# =============================================================================

PROJECT_ID="${GCP_PROJECT_ID:-metas-jospin}"
REGION="${GCP_REGION:-southamerica-east1}"
REPO_NAME="metas-jospin-jobs"
SA_EMAIL="metas-jospin-jobs@${PROJECT_ID}.iam.gserviceaccount.com"
ALLOWED_EMAIL="${ALLOWED_EMAIL:-}"
AUTH_ENABLED="${AUTH_ENABLED:-false}"
FIREBASE_PROJECT_ID="${FIREBASE_PROJECT_ID:-${PROJECT_ID}}"
FIREBASE_API_KEY="${FIREBASE_API_KEY:-}"
FIREBASE_AUTH_DOMAIN="${FIREBASE_AUTH_DOMAIN:-${FIREBASE_PROJECT_ID}.firebaseapp.com}"
FIREBASE_APP_ID="${FIREBASE_APP_ID:-}"

API_IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO_NAME}/metas-jospin-api:latest"
WEB_IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO_NAME}/metas-jospin-web:latest"

echo "==> 1. Build & Deploy Backend API (Cloud Run: metas-jospin-api | AUTH_ENABLED=${AUTH_ENABLED})..."
gcloud builds submit services/api --tag "${API_IMAGE}" --project="${PROJECT_ID}" --quiet
gcloud run deploy metas-jospin-api \
  --image "${API_IMAGE}" \
  --region "${REGION}" \
  --service-account "${SA_EMAIL}" \
  --min-instances 0 \
  --max-instances 2 \
  --memory 512Mi \
  --allow-unauthenticated \
  --set-env-vars "DATA_BACKEND=gcp,GCP_PROJECT_ID=${PROJECT_ID},BQ_DATASET=metas_jospin,AUTH_ENABLED=${AUTH_ENABLED},ALLOWED_EMAIL=${ALLOWED_EMAIL},FIREBASE_PROJECT_ID=${FIREBASE_PROJECT_ID}" \
  --project "${PROJECT_ID}"

API_URL=$(gcloud run services describe metas-jospin-api --region "${REGION}" --project "${PROJECT_ID}" --format="value(status.url)")
echo "    API URL: ${API_URL}"

echo "==> 2. Build & Deploy Dashboard Web (Cloud Run: metas-jospin-web)..."
cat > /tmp/cloudbuild-web.yaml <<EOF
steps:
  - name: 'gcr.io/cloud-builders/docker'
    args:
      - 'build'
      - '--build-arg'
      - 'NEXT_PUBLIC_API_URL=${API_URL}'
      - '--build-arg'
      - 'NEXT_PUBLIC_AUTH_ENABLED=${AUTH_ENABLED}'
      - '--build-arg'
      - 'NEXT_PUBLIC_FIREBASE_API_KEY=${FIREBASE_API_KEY}'
      - '--build-arg'
      - 'NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN=${FIREBASE_AUTH_DOMAIN}'
      - '--build-arg'
      - 'NEXT_PUBLIC_FIREBASE_PROJECT_ID=${FIREBASE_PROJECT_ID}'
      - '--build-arg'
      - 'NEXT_PUBLIC_FIREBASE_APP_ID=${FIREBASE_APP_ID}'
      - '-t'
      - '${WEB_IMAGE}'
      - '.'
images:
  - '${WEB_IMAGE}'
EOF

gcloud builds submit apps/web --config=/tmp/cloudbuild-web.yaml --project="${PROJECT_ID}" --quiet
rm -f /tmp/cloudbuild-web.yaml

gcloud run deploy metas-jospin-web \
  --image "${WEB_IMAGE}" \
  --region "${REGION}" \
  --min-instances 0 \
  --max-instances 2 \
  --memory 512Mi \
  --allow-unauthenticated \
  --project "${PROJECT_ID}"

WEB_URL=$(gcloud run services describe metas-jospin-web --region "${REGION}" --project "${PROJECT_ID}" --format="value(status.url)")
echo ""
echo "======================================================================"
echo " Deploy concluído com sucesso! (AUTH_ENABLED=${AUTH_ENABLED})"
echo " Dashboard Web : ${WEB_URL}"
echo " Backend API   : ${API_URL}"
echo "======================================================================"
