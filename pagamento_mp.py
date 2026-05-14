import os
import mercadopago
import streamlit as st


BASE_URL = "https://orcamento-premium.onrender.com"


def criar_pagamento(usuario: str) -> str:
    """
    Cria preferência de pagamento Mercado Pago PRODUÇÃO
    """

    token = (
        os.getenv("MP_ACCESS_TOKEN", "").strip()
        or st.secrets.get("MP_ACCESS_TOKEN", "").strip()
    )

    if not token:
        raise RuntimeError(
            "MP_ACCESS_TOKEN não encontrado nas variáveis de ambiente."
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
            "success": f"{BASE_URL}",
            "failure": f"{BASE_URL}",
            "pending": f"{BASE_URL}",
        },

        "auto_return": "approved",

        "notification_url": f"{BASE_URL}/webhook/mercadopago",

        "expires": False,
    }

    try:
        response = sdk.preference().create(preference_data)

        status_code = response.get("status")
        body = response.get("response", {})

        print("\n========================")
        print("STATUS:", status_code)
        print("MERCADO PAGO RESPONSE:")
        print(body)
        print("========================\n")

        if status_code not in (200, 201):
            raise RuntimeError(
                f"Erro Mercado Pago ({status_code}): {body}"
            )

        # PRODUÇÃO REAL
        checkout_url = body.get("init_point")

        if not checkout_url:
            raise RuntimeError(
                "Mercado Pago não retornou init_point."
            )

        return checkout_url

    except Exception as e:
        raise RuntimeError(f"Erro ao criar pagamento: {e}")