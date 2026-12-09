FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

ENV PORT=8080
ENV DATA_BACKEND=gcp
ENV GCP_PROJECT_ID=metas-jospin
ENV BQ_DATASET=metas_jospin

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
