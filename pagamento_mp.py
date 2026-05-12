import os
import mercadopago
import streamlit as st


def criar_pagamento(usuario: str) -> str:
    """
    Cria uma preferência de pagamento no Mercado Pago e retorna a URL
    de checkout (sandbox_init_point ou init_point).
    """

    token = os.getenv("MP_ACCESS_TOKEN", "").strip() or st.secrets.get("MP_ACCESS_TOKEN", "").strip()

    if not token:
        raise RuntimeError(
            "MP_ACCESS_TOKEN não encontrado. Coloque em .streamlit/secrets.toml "
            "ou na variável de ambiente MP_ACCESS_TOKEN."
        )

    sdk = mercadopago.SDK(token)

    preference_data = {
        "items": [
            {
                "title": f"Acesso Premium - {usuario}",
                "quantity": 1,
                "currency_id": "BRL",
                "unit_price": 29.90,
            }
        ],
        "external_reference": usuario,
        "binary_mode": True,
        "back_urls": {
            "success": "https://viscosity-onset-grandkid.ngrok-free.dev",
            "failure": "https://viscosity-onset-grandkid.ngrok-free.dev",
            "pending": "https://viscosity-onset-grandkid.ngrok-free.dev",
        },
        "auto_return": "approved",
        "notification_url": "https://viscosity-onset-grandkid.ngrok-free.dev/webhook/mercadopago",
        "expires": False,
    }

    try:
        response = sdk.preference().create(preference_data)

        status_code = response.get("status")
        body = response.get("response", {})

        print("\n====================")
        print("STATUS CODE:", status_code)
        print("MP RESPONSE:")
        print(body)
        print("====================\n")

        if status_code not in (200, 201):
            raise RuntimeError(f"Mercado Pago retornou status {status_code}: {body}")

        checkout_url = body.get("sandbox_init_point") or body.get("init_point")

        if not checkout_url:
            raise RuntimeError(
                f"Mercado Pago não retornou sandbox_init_point nem init_point: {body}"
            )

        return checkout_url

    except Exception as e:
        raise Exception(f"Erro Mercado Pago: {e}")