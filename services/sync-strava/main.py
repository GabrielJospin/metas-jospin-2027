#!/usr/bin/env python3
"""
Conector sync-strava — Sincroniza treinos da pulseira Amazfit (Zepp -> Strava)
para o BigQuery (`metas_jospin.fact_workouts`), alimentando automaticamente a meta
de idas à academia (`gym_sessions`).

Credenciais (via env ou Secret Manager em `metas-jospin`):
  - STRAVA_CLIENT_ID      (secret: strava-client-id)
  - STRAVA_CLIENT_SECRET  (secret: strava-client-secret)
  - STRAVA_REFRESH_TOKEN  (secret: strava-refresh-token)

Uso:
  python main.py --days 30 --dry-run
  python main.py --days 30
"""

from __future__ import annotations

import argparse
import os
import time
from typing import Any

import requests
from dotenv import load_dotenv
from google.cloud import bigquery

load_dotenv()
STRAVA_TOKEN_URL = "https://www.strava.com/oauth/token"
STRAVA_ACTIVITIES_URL = "https://www.strava.com/api/v3/athlete/activities"

DEFAULT_GYM_SPORTS = {
    "WeightTraining",
    "Workout",
    "Crossfit",
    "HighIntensityIntervalTraining",
    "Elliptical",
    "StairStepper",
}


def get_secret(project_id: str, secret_id: str, env_var: str) -> str:
    val = os.getenv(env_var)
    if val:
        return val.strip()
    from google.cloud import secretmanager

    client = secretmanager.SecretManagerServiceClient()
    name = f"projects/{project_id}/secrets/{secret_id}/versions/latest"
    response = client.access_secret_version(request={"name": name})
    return response.payload.data.decode("utf-8").strip()


def refresh_access_token(client_id: str, client_secret: str, refresh_token: str) -> str:
    resp = requests.post(
        STRAVA_TOKEN_URL,
        data={
            "client_id": client_id,
            "client_secret": client_secret,
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        },
        timeout=20,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


def fetch_activities(access_token: str, days: int = 30) -> list[dict[str, Any]]:
    after_epoch = int(time.time()) - days * 86400
    headers = {"Authorization": f"Bearer {access_token}"}
    activities: list[dict[str, Any]] = []
    page = 1
    while True:
        resp = requests.get(
            STRAVA_ACTIVITIES_URL,
            headers=headers,
            params={"after": after_epoch, "per_page": 100, "page": page},
            timeout=20,
        )
        resp.raise_for_status()
        batch = resp.json()
        if not batch:
            break
        activities.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    return activities


def normalize_activity(act: dict[str, Any], gym_sports: set[str]) -> dict[str, Any]:
    sport_type = str(act.get("sport_type") or act.get("type") or "Workout")
    started_at = str(act.get("start_date_local") or act.get("start_date") or "")
    workout_date = started_at[:10]
    elapsed_sec = float(act.get("moving_time") or act.get("elapsed_time") or 0)
    duration_minutes = round(elapsed_sec / 60.0, 1)
    title = str(act.get("name") or sport_type)
    counts_as_gym = sport_type in gym_sports or "academia" in title.lower() or "gym" in title.lower()

    return {
        "workout_id": str(act["id"]),
        "workout_date": workout_date,
        "started_at": started_at,
        "sport_type": sport_type,
        "title": title[:200],
        "duration_minutes": duration_minutes,
        "calories": int(act["calories"]) if act.get("calories") is not None else None,
        "avg_heart_rate": round(float(act["average_heartrate"]), 1)
        if act.get("average_heartrate") is not None
        else None,
        "counts_as_gym": counts_as_gym,
        "source": "strava",
    }


def merge_workouts_bq(project_id: str, dataset_id: str, rows: list[dict[str, Any]]) -> int:
    if not rows:
        return 0
    client = bigquery.Client(project=project_id)
    table = f"`{project_id}.{dataset_id}.fact_workouts`"
    sql = f"""
    MERGE {table} T
    USING (
      SELECT
        @workout_id AS workout_id,
        DATE(@workout_date) AS workout_date,
        TIMESTAMP(@started_at) AS started_at,
        @sport_type AS sport_type,
        @title AS title,
        CAST(@duration_minutes AS NUMERIC) AS duration_minutes,
        @calories AS calories,
        CAST(@avg_heart_rate AS NUMERIC) AS avg_heart_rate,
        @counts_as_gym AS counts_as_gym,
        @source AS source
    ) S
    ON T.workout_id = S.workout_id
    WHEN MATCHED THEN
      UPDATE SET
        sport_type = S.sport_type,
        title = S.title,
        duration_minutes = S.duration_minutes,
        calories = S.calories,
        avg_heart_rate = S.avg_heart_rate,
        counts_as_gym = S.counts_as_gym,
        ingested_at = CURRENT_TIMESTAMP()
    WHEN NOT MATCHED THEN
      INSERT (workout_id, workout_date, started_at, sport_type, title, duration_minutes, calories, avg_heart_rate, counts_as_gym, source, ingested_at)
      VALUES (S.workout_id, S.workout_date, S.started_at, S.sport_type, S.title, S.duration_minutes, S.calories, S.avg_heart_rate, S.counts_as_gym, S.source, CURRENT_TIMESTAMP())
    """
    for row in rows:
        job_config = bigquery.QueryJobConfig(
            query_parameters=[
                bigquery.ScalarQueryParameter("workout_id", "STRING", row["workout_id"]),
                bigquery.ScalarQueryParameter("workout_date", "STRING", row["workout_date"]),
                bigquery.ScalarQueryParameter("started_at", "STRING", row["started_at"]),
                bigquery.ScalarQueryParameter("sport_type", "STRING", row["sport_type"]),
                bigquery.ScalarQueryParameter("title", "STRING", row["title"]),
                bigquery.ScalarQueryParameter("duration_minutes", "FLOAT64", row["duration_minutes"]),
                bigquery.ScalarQueryParameter("calories", "INT64", row["calories"]),
                bigquery.ScalarQueryParameter("avg_heart_rate", "FLOAT64", row["avg_heart_rate"]),
                bigquery.ScalarQueryParameter("counts_as_gym", "BOOL", row["counts_as_gym"]),
                bigquery.ScalarQueryParameter("source", "STRING", row["source"]),
            ]
        )
        client.query(sql, job_config=job_config).result()
    return len(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Sincroniza treinos do Strava (Zepp/Amazfit) para o BigQuery.")
    parser.add_argument("--days", type=int, default=30, help="Janela de dias (padrão: 30)")
    parser.add_argument("--project", default=os.getenv("GCP_PROJECT_ID", "metas-jospin"))
    parser.add_argument("--dataset", default=os.getenv("BQ_DATASET", "metas_jospin"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    gym_env = os.getenv("GYM_SPORT_TYPES")
    gym_sports = {s.strip() for s in gym_env.split(",") if s.strip()} if gym_env else DEFAULT_GYM_SPORTS

    client_id = get_secret(args.project, "strava-client-id", "STRAVA_CLIENT_ID")
    client_secret = get_secret(args.project, "strava-client-secret", "STRAVA_CLIENT_SECRET")
    refresh_token = get_secret(args.project, "strava-refresh-token", "STRAVA_REFRESH_TOKEN")

    access_token = refresh_access_token(client_id, client_secret, refresh_token)
    raw = fetch_activities(access_token, days=args.days)
    normalized = [normalize_activity(a, gym_sports) for a in raw]
    gym_count = sum(1 for n in normalized if n["counts_as_gym"])
    print(f"[STRAVA] {len(normalized)} treinos encontrados nos últimos {args.days} dias ({gym_count} contam como academia).")

    if args.dry_run:
        for sample in normalized[:10]:
            print("  ", sample)
        return

    saved = merge_workouts_bq(args.project, args.dataset, normalized)
    print(f"[OK] {saved} treinos sincronizados em {args.project}.{args.dataset}.fact_workouts")


if __name__ == "__main__":
    main()
