import os
import streamlit as st
import mercadopago

def criar_pagamento(usuario, valor=1.00):
    access_token = os.getenv("MP_ACCESS_TOKEN", "").strip()
    webhook_url = os.getenv("WEBHOOK_URL", "").strip()
    base_url = os.getenv("RENDER_EXTERNAL_URL", "").strip()

    if not access_token:
        st.error("MP_ACCESS_TOKEN não encontrado.")
        return None

    if not webhook_url:
        st.error("WEBHOOK_URL não encontrado.")
        return None

    if not base_url:
        st.error("RENDER_EXTERNAL_URL não encontrado.")
        return None

    sdk = mercadopago.SDK(access_token)

    preference_data = {
        "items": [
            {
                "title": f"Acesso Premium - {usuario}",
                "quantity": 1,
                "currency_id": "BRL",
                "unit_price": float(valor),
            }
        ],
        "external_reference": usuario,
        "notification_url": webhook_url,
        "back_urls": {
            "success": base_url,
            "failure": base_url,
            "pending": base_url,
        },
        "auto_return": "approved",
        "payment_methods": {
            "excluded_payment_types": [],
            "installments": 12,
            "default_installments": 1,
        },
    }

    try:
        response = sdk.preference().create(preference_data)

        print("MP RESPONSE:", response)

        preference = response.get("response", {})
        init_point = preference.get("init_point")
        sandbox_init_point = preference.get("sandbox_init_point")

        if init_point:
            return init_point

        if sandbox_init_point:
            return sandbox_init_point

        st.error(f"Mercado Pago não retornou init_point. Resposta: {preference}")
        return None

    except Exception as e:
        st.error(f"Erro Mercado Pago: {e}")
        return None