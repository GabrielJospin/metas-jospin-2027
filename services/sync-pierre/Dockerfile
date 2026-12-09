FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY mapper.py main.py ./

ENV GCP_PROJECT_ID=metas-jospin
ENV BQ_DATASET=metas_jospin

CMD ["python", "main.py"]
