import os
import mercadopago

# ==========================================================
# TOKEN PRODUÇÃO
# ==========================================================

MP_ACCESS_TOKEN = os.getenv("MP_ACCESS_TOKEN")

sdk = mercadopago.SDK(MP_ACCESS_TOKEN)

# ==========================================================
# CRIAR LINK PAGAMENTO
# ==========================================================

def criar_pagamento(usuario):

    preference_data = {

        "items": [
            {
                "id": "premium001",
                "title": f"Acesso Premium - {usuario}",
                "description": "Plano Premium Sistema de Orçamento",
                "quantity": 1,
                "currency_id": "BRL",
                "unit_price": 1.00
            }
        ],

        "payer": {
            "name": usuario,
            "surname": "Premium",
            "email": "comprador@email.com.br"
        },

        "payment_methods": {
            "excluded_payment_methods": [],
            "excluded_payment_types": [],
            "installments": 12,
            "default_installments": 1
        },

        "binary_mode": True,

        "back_urls": {
            "success": "https://orcamento-premium.onrender.com",
            "failure": "https://orcamento-premium.onrender.com",
            "pending": "https://orcamento-premium.onrender.com"
        },

        "auto_return": "approved",

        "notification_url": "https://orcamento-premium.onrender.com/webhook",

        "external_reference": usuario,

        "statement_descriptor": "KARINELASHES"
    }

    try:

        preference_response = sdk.preference().create(preference_data)

        preference = preference_response["response"]

        return preference["init_point"]

    except Exception as erro:

        print("ERRO MERCADO PAGO:")
        print(erro)

        return None