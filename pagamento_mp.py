<<<<<<< HEAD
from __future__ import annotations

import os
from typing import Optional

import mercadopago
import streamlit as st


MONTHLY_PLAN_DAYS = int(os.getenv("MONTHLY_PLAN_DAYS", "30"))
MONTHLY_PLAN_LIMIT = int(os.getenv("MONTHLY_PLAN_LIMIT", "60"))

PLAN_PRESETS = {
    "teste": {
        "label": "Teste",
        "amount": 1.00,
        "days": 7,
        "monthly_limit": 3,
    },
    "mensal": {
        "label": "Mensal",
        "amount": 29.90,
        "days": MONTHLY_PLAN_DAYS,
        "monthly_limit": MONTHLY_PLAN_LIMIT,
    },
    "premium": {
        "label": "Premium",
        "amount": 99.90,
        "days": 3650,
        "monthly_limit": 999999,
    },
}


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
    return (os.getenv("WEBHOOK_URL", "").strip() or f"{_app_url()}/webhook").strip()


def _token() -> str:
    return _read_env_or_secret("MP_ACCESS_TOKEN")


def _plan_settings(plan_name: str, amount: Optional[float] = None) -> dict:
    plan_name = (plan_name or "mensal").strip().lower()
    cfg = PLAN_PRESETS.get(plan_name, PLAN_PRESETS["mensal"]).copy()
    if amount is not None:
        cfg["amount"] = float(amount)
    return cfg


def criar_pagamento(
    usuario: str,
    plan_name: str = "mensal",
    amount: Optional[float] = None,
) -> Optional[str]:
    usuario = (usuario or "").strip()
    if not usuario:
        st.error("Usuário inválido para criar pagamento.")
        return None

    token = _token()
    if not token:
        st.error("MP_ACCESS_TOKEN não encontrado.")
        return None

    sdk = mercadopago.SDK(token)
    cfg = _plan_settings(plan_name, amount)

    preference_data = {
        "items": [
            {
                "title": f"Acesso {cfg['label']} - {usuario}",
                "quantity": 1,
                "currency_id": "BRL",
                "unit_price": float(cfg["amount"]),
            }
        ],
        "external_reference": usuario,
        "metadata": {
            "username": usuario,
            "plan_name": plan_name,
            "plan_days": int(cfg["days"]),
            "monthly_limit": int(cfg["monthly_limit"]),
            "amount": float(cfg["amount"]),
        },
        "binary_mode": True,
        "notification_url": _webhook_url(),
        "back_urls": {
            "success": _app_url(),
            "failure": _app_url(),
            "pending": _app_url(),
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

        checkout_url = body.get("init_point") or body.get("sandbox_init_point")
        if not checkout_url:
            raise RuntimeError("Mercado Pago não retornou init_point.")

        return checkout_url

    except Exception as e:
        st.error(f"Erro ao criar pagamento: {e}")
        return None


def mostrar_botao_pagamento(
    usuario: str,
    plan_name: str = "mensal",
    amount: Optional[float] = None,
) -> None:
    cfg = _plan_settings(plan_name, amount)

    if st.button(f"💳 Comprar acesso {cfg['label'].lower()}", use_container_width=True):
        link_pagamento = criar_pagamento(usuario, plan_name=plan_name, amount=cfg["amount"])
        if link_pagamento:
            st.session_state.payment_url = link_pagamento
            st.success("Checkout gerado com sucesso.")
            st.link_button(
                "Abrir pagamento Mercado Pago",
                link_pagamento,
                use_container_width=True,
            )
=======
from __future__ import annotations

import os
from typing import Optional

import mercadopago
import streamlit as st


MONTHLY_PLAN_DAYS = int(os.getenv("MONTHLY_PLAN_DAYS", "30"))
MONTHLY_PLAN_LIMIT = int(os.getenv("MONTHLY_PLAN_LIMIT", "60"))

PLAN_PRESETS = {
    "teste": {
        "label": "Teste",
        "amount": 1.00,
        "days": 7,
        "monthly_limit": 3,
    },
    "mensal": {
        "label": "Mensal",
        "amount": 29.90,
        "days": MONTHLY_PLAN_DAYS,
        "monthly_limit": MONTHLY_PLAN_LIMIT,
    },
    "premium": {
        "label": "Premium",
        "amount": 99.90,
        "days": 3650,
        "monthly_limit": 999999,
    },
}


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
    return (os.getenv("WEBHOOK_URL", "").strip() or f"{_app_url()}/webhook").strip()


def _token() -> str:
    return _read_env_or_secret("MP_ACCESS_TOKEN")


def _plan_settings(plan_name: str, amount: Optional[float] = None) -> dict:
    plan_name = (plan_name or "mensal").strip().lower()
    cfg = PLAN_PRESETS.get(plan_name, PLAN_PRESETS["mensal"]).copy()
    if amount is not None:
        cfg["amount"] = float(amount)
    return cfg


def criar_pagamento(
    usuario: str,
    plan_name: str = "mensal",
    amount: Optional[float] = None,
) -> Optional[str]:
    usuario = (usuario or "").strip()
    if not usuario:
        st.error("Usuário inválido para criar pagamento.")
        return None

    token = _token()
    if not token:
        st.error("MP_ACCESS_TOKEN não encontrado.")
        return None

    sdk = mercadopago.SDK(token)
    cfg = _plan_settings(plan_name, amount)

    preference_data = {
        "items": [
            {
                "title": f"Acesso {cfg['label']} - {usuario}",
                "quantity": 1,
                "currency_id": "BRL",
                "unit_price": float(cfg["amount"]),
            }
        ],
        "external_reference": usuario,
        "metadata": {
            "username": usuario,
            "plan_name": plan_name,
            "plan_days": int(cfg["days"]),
            "monthly_limit": int(cfg["monthly_limit"]),
            "amount": float(cfg["amount"]),
        },
        "binary_mode": True,
        "notification_url": _webhook_url(),
        "back_urls": {
            "success": _app_url(),
            "failure": _app_url(),
            "pending": _app_url(),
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

        checkout_url = body.get("init_point") or body.get("sandbox_init_point")
        if not checkout_url:
            raise RuntimeError("Mercado Pago não retornou init_point.")

        return checkout_url

    except Exception as e:
        st.error(f"Erro ao criar pagamento: {e}")
        return None


def mostrar_botao_pagamento(
    usuario: str,
    plan_name: str = "mensal",
    amount: Optional[float] = None,
) -> None:
    cfg = _plan_settings(plan_name, amount)

    if st.button(f"💳 Comprar acesso {cfg['label'].lower()}", use_container_width=True):
        link_pagamento = criar_pagamento(usuario, plan_name=plan_name, amount=cfg["amount"])
        if link_pagamento:
            st.session_state.payment_url = link_pagamento
            st.success("Checkout gerado com sucesso.")
            st.link_button(
                "Abrir pagamento Mercado Pago",
                link_pagamento,
                use_container_width=True,
            )
>>>>>>> 5fe7d92c583b7d119e422e0dbdddb65a990edbe4
