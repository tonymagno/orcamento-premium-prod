import os
import mercadopago
import streamlit as st

# ==========================================================
# CONFIG MERCADO PAGO
# ==========================================================

MP_ACCESS_TOKEN = os.getenv("MP_ACCESS_TOKEN")

sdk = mercadopago.SDK(MP_ACCESS_TOKEN)

# ==========================================================
# CRIAR PAGAMENTO
# ==========================================================

def criar_pagamento(usuario, valor=1.00):

    preference_data = {
        "items": [
            {
                "title": f"Acesso Premium - {usuario}",
                "quantity": 1,
                "currency_id": "BRL",
                "unit_price": float(valor)
            }
        ],

        "payer": {
            "name": usuario,
            "email": "comprador@email.com"
        },

        # ==================================================
        # MÉTODOS DE PAGAMENTO
        # ==================================================

        "payment_methods": {
            "excluded_payment_types": [],
            "excluded_payment_methods": [],
            "installments": 12,
            "default_installments": 1
        },

        # ==================================================
        # RETORNO
        # ==================================================

        "back_urls": {
            "success": "https://orcamento-premium.onrender.com",
            "failure": "https://orcamento-premium.onrender.com",
            "pending": "https://orcamento-premium.onrender.com"
        },

        "auto_return": "approved",

        # ==================================================
        # WEBHOOK
        # ==================================================

        "notification_url": "https://orcamento-premium.onrender.com/webhook",

        # ==================================================
        # CONFIG EXTRA
        # ==================================================

        "binary_mode": True,

        "statement_descriptor": "KARINE LASHES",

        "external_reference": usuario
    }

    try:

        preference_response = sdk.preference().create(preference_data)

        preference = preference_response["response"]

        return preference["init_point"]

    except Exception as erro:

        st.error(f"Erro Mercado Pago: {erro}")

        return None