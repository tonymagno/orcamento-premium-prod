<<<<<<< HEAD
from __future__ import annotations

import logging
import os
from typing import Any, Dict, Optional

from flask import Flask, jsonify, request
import mercadopago

from db import activate_plan, init_db, log_admin_activity, record_payment

# =====================================================
# APP
# =====================================================

app = Flask(__name__)
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("webhook_server")

MP_ACCESS_TOKEN = (os.getenv("MP_ACCESS_TOKEN") or "").strip()
if not MP_ACCESS_TOKEN:
    raise RuntimeError("MP_ACCESS_TOKEN não encontrado nas variáveis de ambiente.")

DEFAULT_PLAN_NAME = (os.getenv("MP_PLAN_NAME", "mensal") or "mensal").strip().lower()
DEFAULT_PLAN_DAYS = int(os.getenv("MP_PLAN_DAYS", "30"))
DEFAULT_MONTHLY_LIMIT = int(os.getenv("MP_MONTHLY_LIMIT", "60"))
DEFAULT_AMOUNT = float(os.getenv("MP_PLAN_PRICE", "29.90"))

sdk = mercadopago.SDK(MP_ACCESS_TOKEN)

init_db()


# =====================================================
# HELPERS
# =====================================================

def _safe_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except Exception:
        return default


def _safe_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except Exception:
        return default


def _extract_payload() -> Dict[str, Any]:
    payload = request.get_json(silent=True)
    if isinstance(payload, dict):
        return payload
    return {}


def _extract_payment_id(payload: Dict[str, Any]) -> Optional[str]:
    candidates = [
        request.args.get("data.id"),
        request.args.get("id"),
        request.args.get("payment_id"),
        payload.get("data", {}).get("id") if isinstance(payload.get("data"), dict) else None,
        payload.get("id"),
        payload.get("payment_id"),
        request.form.get("data.id"),
        request.form.get("id"),
        request.form.get("payment_id"),
    ]

    for item in candidates:
        if item is not None and str(item).strip():
            return str(item).strip()

    return None


def _extract_metadata(response: Dict[str, Any]) -> Dict[str, Any]:
    metadata = response.get("metadata")
    if isinstance(metadata, dict):
        return metadata
    return {}


def _process_payment(payment_id: str) -> Dict[str, Any]:
    mp_payment = sdk.payment().get(payment_id)
    response = mp_payment.get("response", {}) if isinstance(mp_payment, dict) else {}

    if not response:
        raise RuntimeError(f"Mercado Pago não retornou dados para o pagamento {payment_id}.")

    status = str(response.get("status") or "").lower()
    external_reference = str(response.get("external_reference") or "").strip()
    metadata = _extract_metadata(response)

    plan_name = str(metadata.get("plan_name") or DEFAULT_PLAN_NAME).strip().lower() or DEFAULT_PLAN_NAME
    plan_days = _safe_int(metadata.get("plan_days"), DEFAULT_PLAN_DAYS)
    monthly_limit = _safe_int(metadata.get("monthly_limit"), DEFAULT_MONTHLY_LIMIT)

    amount = _safe_float(
        response.get("transaction_amount")
        or response.get("transaction_details", {}).get("total_paid_amount")
        or metadata.get("amount"),
        DEFAULT_AMOUNT,
    )

    recorded = False
    activated = False

    if external_reference:
        recorded = record_payment(
            username=external_reference,
            plan_name=plan_name,
            payment_id=str(payment_id),
            status=status,
            amount=amount,
        )

        if status == "approved":
            activated = activate_plan(
                username=external_reference,
                plan_name=plan_name,
                days=plan_days,
                monthly_limit=monthly_limit,
                payment_id=str(payment_id),
            )

            log_admin_activity(
                actor_username="webhook",
                action="payment_approved",
                target_username=external_reference,
                details=f"payment_id={payment_id}; plan={plan_name}; amount={amount}; recorded={recorded}; activated={activated}",
            )

    return {
        "payment_id": payment_id,
        "status": status,
        "username": external_reference,
        "plan_name": plan_name,
        "amount": amount,
        "recorded": recorded,
        "activated": activated,
    }


# =====================================================
# ROUTES
# =====================================================

@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"}), 200


@app.route("/webhook", methods=["GET", "POST"])
@app.route("/webhook/mercadopago", methods=["GET", "POST"])
def webhook():
    if request.method == "GET":
        return jsonify({"status": "ok", "message": "Webhook ativo. Envie notificações por POST."}), 200

    try:
        payload = _extract_payload()
        payment_id = _extract_payment_id(payload)

        if not payment_id:
            return jsonify({"error": "payment id ausente"}), 400

        result = _process_payment(payment_id)
        logger.info("Webhook processado: %s", result)
        return jsonify({"status": "ok", **result}), 200

    except Exception as e:
        logger.exception("ERRO WEBHOOK")
        return jsonify({"erro": str(e)}), 500


# =====================================================
# START
# =====================================================

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
=======
from __future__ import annotations

import logging
import os
from typing import Any, Dict, Optional

from flask import Flask, jsonify, request
import mercadopago

from db import activate_plan, init_db, log_admin_activity, record_payment

# =====================================================
# APP
# =====================================================

app = Flask(__name__)
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("webhook_server")

MP_ACCESS_TOKEN = (os.getenv("MP_ACCESS_TOKEN") or "").strip()
if not MP_ACCESS_TOKEN:
    raise RuntimeError("MP_ACCESS_TOKEN não encontrado nas variáveis de ambiente.")

DEFAULT_PLAN_NAME = (os.getenv("MP_PLAN_NAME", "mensal") or "mensal").strip().lower()
DEFAULT_PLAN_DAYS = int(os.getenv("MP_PLAN_DAYS", "30"))
DEFAULT_MONTHLY_LIMIT = int(os.getenv("MP_MONTHLY_LIMIT", "60"))
DEFAULT_AMOUNT = float(os.getenv("MP_PLAN_PRICE", "29.90"))

sdk = mercadopago.SDK(MP_ACCESS_TOKEN)

init_db()


# =====================================================
# HELPERS
# =====================================================

def _safe_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except Exception:
        return default


def _safe_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except Exception:
        return default


def _extract_payload() -> Dict[str, Any]:
    payload = request.get_json(silent=True)
    if isinstance(payload, dict):
        return payload
    return {}


def _extract_payment_id(payload: Dict[str, Any]) -> Optional[str]:
    candidates = [
        request.args.get("data.id"),
        request.args.get("id"),
        request.args.get("payment_id"),
        payload.get("data", {}).get("id") if isinstance(payload.get("data"), dict) else None,
        payload.get("id"),
        payload.get("payment_id"),
        request.form.get("data.id"),
        request.form.get("id"),
        request.form.get("payment_id"),
    ]

    for item in candidates:
        if item is not None and str(item).strip():
            return str(item).strip()

    return None


def _extract_metadata(response: Dict[str, Any]) -> Dict[str, Any]:
    metadata = response.get("metadata")
    if isinstance(metadata, dict):
        return metadata
    return {}


def _process_payment(payment_id: str) -> Dict[str, Any]:
    mp_payment = sdk.payment().get(payment_id)
    response = mp_payment.get("response", {}) if isinstance(mp_payment, dict) else {}

    if not response:
        raise RuntimeError(f"Mercado Pago não retornou dados para o pagamento {payment_id}.")

    status = str(response.get("status") or "").lower()
    external_reference = str(response.get("external_reference") or "").strip()
    metadata = _extract_metadata(response)

    plan_name = str(metadata.get("plan_name") or DEFAULT_PLAN_NAME).strip().lower() or DEFAULT_PLAN_NAME
    plan_days = _safe_int(metadata.get("plan_days"), DEFAULT_PLAN_DAYS)
    monthly_limit = _safe_int(metadata.get("monthly_limit"), DEFAULT_MONTHLY_LIMIT)

    amount = _safe_float(
        response.get("transaction_amount")
        or response.get("transaction_details", {}).get("total_paid_amount")
        or metadata.get("amount"),
        DEFAULT_AMOUNT,
    )

    recorded = False
    activated = False

    if external_reference:
        recorded = record_payment(
            username=external_reference,
            plan_name=plan_name,
            payment_id=str(payment_id),
            status=status,
            amount=amount,
        )

        if status == "approved":
            activated = activate_plan(
                username=external_reference,
                plan_name=plan_name,
                days=plan_days,
                monthly_limit=monthly_limit,
                payment_id=str(payment_id),
            )

            log_admin_activity(
                actor_username="webhook",
                action="payment_approved",
                target_username=external_reference,
                details=f"payment_id={payment_id}; plan={plan_name}; amount={amount}; recorded={recorded}; activated={activated}",
            )

    return {
        "payment_id": payment_id,
        "status": status,
        "username": external_reference,
        "plan_name": plan_name,
        "amount": amount,
        "recorded": recorded,
        "activated": activated,
    }


# =====================================================
# ROUTES
# =====================================================

@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"}), 200


@app.route("/webhook", methods=["GET", "POST"])
@app.route("/webhook/mercadopago", methods=["GET", "POST"])
def webhook():
    if request.method == "GET":
        return jsonify({"status": "ok", "message": "Webhook ativo. Envie notificações por POST."}), 200

    try:
        payload = _extract_payload()
        payment_id = _extract_payment_id(payload)

        if not payment_id:
            return jsonify({"error": "payment id ausente"}), 400

        result = _process_payment(payment_id)
        logger.info("Webhook processado: %s", result)
        return jsonify({"status": "ok", **result}), 200

    except Exception as e:
        logger.exception("ERRO WEBHOOK")
        return jsonify({"erro": str(e)}), 500


# =====================================================
# START
# =====================================================

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
>>>>>>> 5fe7d92c583b7d119e422e0dbdddb65a990edbe4
    app.run(host="0.0.0.0", port=port)