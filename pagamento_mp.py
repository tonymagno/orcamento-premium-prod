import mercadopago
import os
import streamlit as st

# ==========================================
# TOKEN MERCADO PAGO
# ==========================================

ACCESS_TOKEN = os.getenv("MP_ACCESS_TOKEN")

sdk = mercadopago.SDK(ACCESS_TOKEN)


# ==========================================
# CRIAR PAGAMENTO
# ==========================================

def criar_pagamento(usuario):

    try:

        preference_data = {
            "items": [
                {
                    "title": f"Acesso Premium - {usuario}",
                    "quantity": 1,
                    "currency_id": "BRL",
                    "unit_price": 1.00
                }
            ],

            # USUÁRIO QUE SERÁ ATIVADO
            "external_reference": usuario,

            # WEBHOOK
            "notification_url": "https://orcamento-premium.onrender.com/webhook",

            # REDIRECIONAMENTO
            "back_urls": {
                "success": "https://orcamento-premium.onrender.com",
                "failure": "https://orcamento-premium.onrender.com",
                "pending": "https://orcamento-premium.onrender.com"
            },

            "auto_return": "approved",

            # PIX
            "payment_methods": {
                "excluded_payment_types": [],
                "installments": 1
            }
        }

        preference_response = sdk.preference().create(preference_data)

        preference = preference_response["response"]

        return preference["init_point"]

    except Exception as erro:

        st.error(f"Erro Mercado Pago: {erro}")

        return None