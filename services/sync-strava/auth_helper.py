#!/usr/bin/env python3
"""
Helper de 1 passo para obter o STRAVA_REFRESH_TOKEN inicial (escopo activity:read_all).

Passo a passo:
  1. Crie um app gratuito em https://www.strava.com/settings/api (Authorization Callback Domain: localhost).
  2. Rode: python auth_helper.py --client-id SEU_ID --client-secret SEU_SECRET
  3. Abra a URL impressa, autorize, e cole o parâmetro `code` da URL de retorno.
"""

from __future__ import annotations

import argparse
import requests


def main() -> None:
    parser = argparse.ArgumentParser(description="Gera o STRAVA_REFRESH_TOKEN via OAuth2.")
    parser.add_argument("--client-id", required=True)
    parser.add_argument("--client-secret", required=True)
    args = parser.parse_args()

    auth_url = (
        "https://www.strava.com/oauth/authorize"
        f"?client_id={args.client_id}"
        "&response_type=code"
        "&redirect_uri=http://localhost/exchange_token"
        "&approval_prompt=force"
        "&scope=activity:read_all"
    )
    print("\n1) Abra esta URL no navegador e clique em Autorizar:\n")
    print("  ", auth_url)
    print("\n2) Você será redirecionado para http://localhost/exchange_token?code=XXXX...")
    code = input("\nCole aqui apenas o valor de `code`: ").strip()

    resp = requests.post(
        "https://www.strava.com/oauth/token",
        data={
            "client_id": args.client_id,
            "client_secret": args.client_secret,
            "code": code,
            "grant_type": "authorization_code",
        },
        timeout=20,
    )
    resp.raise_for_status()
    data = resp.json()
    print("\n[OK] Sucesso! Salve o refresh_token abaixo no Secret Manager (`strava-refresh-token`):\n")
    print("  STRAVA_REFRESH_TOKEN =", data["refresh_token"])


if __name__ == "__main__":
    main()
