from __future__ import annotations

import os
from typing import Optional

from fastapi import HTTPException, Request

from .config import GCP_PROJECT_ID

AUTH_ENABLED = os.getenv("AUTH_ENABLED", "false").lower() == "true"
ALLOWED_EMAIL = os.getenv("ALLOWED_EMAIL", "").lower().strip()
FIREBASE_PROJECT_ID = os.getenv("FIREBASE_PROJECT_ID", GCP_PROJECT_ID).strip()


def verify_request_auth(request: Request) -> Optional[str]:
    """
    Protege todas as rotas da API validando Firebase ID Token (Google Sign-In)
    e restringindo o acesso exclusivamente ao e-mail configurado em ALLOWED_EMAIL.
    """
    if not AUTH_ENABLED:
        return ALLOWED_EMAIL

    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Autenticação obrigatória.")

    token = auth_header.removeprefix("Bearer ").strip()
    try:
        from google.auth.transport import requests as google_requests
        from google.oauth2 import id_token

        claims = id_token.verify_firebase_token(
            token,
            google_requests.Request(),
            audience=FIREBASE_PROJECT_ID,
        )
        if not claims:
            raise HTTPException(status_code=401, detail="Token Firebase inválido.")

        email = str(claims.get("email", "")).lower().strip()
        email_verified = bool(claims.get("email_verified", False))
        if not email or not email_verified:
            raise HTTPException(status_code=403, detail="E-mail não verificado.")
        if ALLOWED_EMAIL and email != ALLOWED_EMAIL:
            raise HTTPException(status_code=403, detail="Acesso restrito ao proprietário.")
        return email
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=401, detail=f"Token inválido ou expirado: {exc}") from exc
