from __future__ import annotations

import os
from pathlib import Path

_PARENTS = Path(__file__).resolve().parents
ROOT_DIR = _PARENTS[3] if len(_PARENTS) > 3 else _PARENTS[-1]

GCP_PROJECT_ID = os.getenv("GCP_PROJECT_ID", "metas-jospin")
BQ_DATASET = os.getenv("BQ_DATASET", "metas_jospin")
DATA_BACKEND = os.getenv("DATA_BACKEND", "local").lower()  # 'local' | 'gcp'
LOCAL_DB_PATH = Path(os.getenv("LOCAL_DB_PATH", str(ROOT_DIR / "data" / "local_dev.db")))
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")
    if origin.strip()
]
