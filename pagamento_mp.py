from __future__ import annotations

import os
from typing import Optional

import mercadopago
import streamlit as st

# =========================================================
# HELPERS
# =========================================================

def _read_secret(key: str) -> str:
    try:
        return str(st.secrets.get(key, "")).strip()
    except Exception:
        return ""


def _read_env_or_secret(key: str) -> str:
    return (os.getenv(key, "").strip() or _read_secret(key)).strip()


def _app_url() -> str:
    return os.getenv("APP_URL", "https://orcamento-premium-prod.onrender.com").strip().rstrip("/")


def _webhook_url() -> str:
    return (
        os.getenv("WEBHOOK_URL", "").strip()
        or f"{_app_url()}/webhook"
    ).strip()


def _token() -> str:
    return _read_env_or_secret("MP_ACCESS_TOKEN")


def _amount_for_plan(plan_name: str, amount: Optional[float]) -> float:
    if amount is not None:
        return float(amount)

    plan_name = (plan_name or "mensal").strip().lower()

    if plan_name == "premium":
        return float(os.getenv("MP_PREMIUM_PRICE", "99.90"))
    if plan_name == "teste":
        return float(os.getenv("MP_TEST_PRICE", "1.00"))

    return float(os.getenv("MP_PLAN_PRICE", "29.90"))


def _plan_days(plan_name: str) -> int:
    plan_name = (plan_name or "mensal").strip().lower()

    if plan_name == "premium":
        return int(os.getenv("MP_PREMIUM_DAYS", "3650"))
    if plan_name == "teste":
        return int(os.getenv("MP_TEST_DAYS", "7"))

    return int(os.getenv("MP_PLAN_DAYS", "30"))


def _monthly_limit(plan_name: str) -> int:
    plan_name = (plan_name or "mensal").strip().lower()

    if plan_name == "premium":
        return int(os.getenv("MP_PREMIUM_MONTHLY_LIMIT", "999999"))
    if plan_name == "teste":
        return int(os.getenv("MP_TEST_MONTHLY_LIMIT", "3"))

    return int(os.getenv("MP_MONTHLY_LIMIT", "30"))


# =========================================================
# PAGAMENTO
# =========================================================

def criar_pagamento(
    usuario: str,
    plan_name: str = "mensal",
    amount: Optional[float] = None,
) -> Optional[str]:
    """
    Cria uma preferência de pagamento no Mercado Pago e retorna a URL do checkout.
    """
    usuario = (usuario or "").strip()
    if not usuario:
        st.error("Usuário inválido para criar pagamento.")
        return None

    token = _token()
    if not token:
        st.error("MP_ACCESS_TOKEN não encontrado.")
        return None

    sdk = mercadopago.SDK(token)

    plan_name = (plan_name or "mensal").strip().lower()
    final_amount = _amount_for_plan(plan_name, amount)
    plan_days = _plan_days(plan_name)
    monthly_limit = _monthly_limit(plan_name)
    webhook_url = _webhook_url()
    app_url = _app_url()

    preference_data = {
        "items": [
            {
                "title": f"Acesso {plan_name.title()} - {usuario}",
                "quantity": 1,
                "currency_id": "BRL",
                "unit_price": final_amount,
            }
        ],
        "external_reference": usuario,
        "metadata": {
            "username": usuario,
            "plan_name": plan_name,
            "plan_days": plan_days,
            "monthly_limit": monthly_limit,
            "amount": final_amount,
        },
        "binary_mode": True,
        "notification_url": webhook_url,
        "back_urls": {
            "success": app_url,
            "failure": app_url,
            "pending": app_url,
        },
        "auto_return": "approved",
        "expires": False,
    }

    try:
        response = sdk.preference().create(preference_data)

        status_code = response.get("status")
        body = response.get("response", {}) or {}

        if status_code not in (200, 201):
            raise RuntimeError(f"Mercado Pago retornou status {status_code}: {body}")

        checkout_url = body.get("sandbox_init_point") or body.get("init_point")
        if not checkout_url:
            raise RuntimeError("Mercado Pago não retornou init_point nem sandbox_init_point.")

        return checkout_url

    except Exception as e:
        st.error(f"Erro Mercado Pago: {e}")
        return None


# =========================================================
# BOTÃO
# =========================================================

def mostrar_botao_pagamento(usuario: str) -> None:
    """
    Mostra o botão para gerar checkout do Mercado Pago.
    """
    if st.button("💳 Comprar acesso premium", use_container_width=True):
        link_pagamento = criar_pagamento(usuario, plan_name="mensal")
        if link_pagamento:
            st.success("Checkout gerado com sucesso.")
            st.markdown(
                f"""
                <a href="{link_pagamento}" target="_blank" style="text-decoration:none;">
                    <button
                        style="
                            width:100%;
                            padding:14px;
                            border:none;
                            border-radius:10px;
                            background:#009ee3;
                            color:white;
                            font-size:18px;
                            font-weight:bold;
                            cursor:pointer;
                            margin-top:10px;
                        "
                    >
                        🔓 Abrir pagamento Mercado Pago
                    </button>
                </a>
                """,
                unsafe_allow_html=True,
            )