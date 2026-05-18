import os

import mercadopago
import streamlit as st

APP_URL = os.getenv("APP_URL", "https://orcamento-premium-prod.onrender.com").strip()
WEBHOOK_URL = os.getenv("WEBHOOK_URL", "").strip()


def _get_token() -> str:
    token = os.getenv("MP_ACCESS_TOKEN", "").strip()
    if not token:
        raise RuntimeError("MP_ACCESS_TOKEN não encontrado.")
    return token


def criar_pagamento(usuario: str) -> str:
    usuario = (usuario or "").strip()
    if not usuario:
        raise RuntimeError("Usuário inválido para criar pagamento.")

    token = _get_token()
    if not WEBHOOK_URL:
        raise RuntimeError("WEBHOOK_URL não encontrada.")

    sdk = mercadopago.SDK(token)

    preference_data = {
        "items": [
            {
                "title": f"Acesso Premium - {usuario}",
                "quantity": 1,
                "currency_id": "BRL",
                "unit_price": 1.00,
            }
        ],
        "external_reference": usuario,
        "binary_mode": True,
        "back_urls": {
            "success": APP_URL,
            "failure": APP_URL,
            "pending": APP_URL,
        },
        "auto_return": "approved",
        "notification_url": WEBHOOK_URL,
        "expires": False,
    }

    response = sdk.preference().create(preference_data)

    status_code = response.get("status")
    body = response.get("response", {})

    if status_code not in (200, 201):
        raise RuntimeError(f"Mercado Pago retornou status {status_code}: {body}")

    checkout_url = body.get("init_point") or body.get("sandbox_init_point")
    if not checkout_url:
        raise RuntimeError(f"Mercado Pago não retornou init_point: {body}")

    return checkout_url


def mostrar_botao_pagamento(usuario: str) -> None:
    if st.button("💳 Comprar acesso premium", use_container_width=True):
        try:
            link_pagamento = criar_pagamento(usuario)
            st.session_state.payment_url = link_pagamento
            st.success("Checkout gerado com sucesso.")
            st.link_button("🔓 Abrir pagamento Mercado Pago", link_pagamento, use_container_width=True)
        except Exception as e:
            st.error(f"Erro ao criar pagamento: {e}")
