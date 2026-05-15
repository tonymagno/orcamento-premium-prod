import os
import sqlite3
from datetime import datetime, timedelta

import mercadopago
from flask import Flask, jsonify, request

try:
    from db import init_db
except Exception:
    init_db = None


APP_NAME = "webhook_server"
DB_PATH = os.getenv("DB_PATH", "database.db")
MP_ACCESS_TOKEN = os.getenv("MP_ACCESS_TOKEN", "").strip()

app = Flask(__name__)

sdk = mercadopago.SDK(MP_ACCESS_TOKEN) if MP_ACCESS_TOKEN else None


# =========================================================
# INIT DB
# =========================================================

def ensure_database():
    if init_db:
        try:
            init_db()
        except Exception as exc:
            print(f"[{APP_NAME}] init_db falhou: {exc}")

    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.cursor()

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS processed_payments (
                payment_id TEXT PRIMARY KEY,
                external_reference TEXT,
                status TEXT,
                processed_at TEXT
            )
            """
        )

        conn.commit()


ensure_database()


# =========================================================
# HELPERS
# =========================================================

def log(message: str):
    print(f"[{APP_NAME}] {message}")


def payment_already_processed(payment_id: str) -> bool:
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT 1 FROM processed_payments WHERE payment_id = ? LIMIT 1",
            (str(payment_id),),
        )
        return cur.fetchone() is not None


def mark_payment_processed(payment_id: str, external_reference: str, status: str):
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT OR REPLACE INTO processed_payments
            (payment_id, external_reference, status, processed_at)
            VALUES (?, ?, ?, ?)
            """,
            (
                str(payment_id),
                str(external_reference or ""),
                str(status or ""),
                datetime.now().isoformat(timespec="seconds"),
            ),
        )
        conn.commit()


def fetch_payment(payment_id: str) -> dict:
    if not sdk:
        raise RuntimeError("MP_ACCESS_TOKEN não configurado no webhook.")

    payment_id_int = int(str(payment_id).strip())
    response = sdk.payment().get(payment_id_int)
    return response.get("response", {}) or {}


def activate_user_plan(username: str, days: int = 30) -> bool:
    expiry = (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")

    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.cursor()

        cur.execute(
            """
            UPDATE users
            SET plan_expires = ?
            WHERE username = ?
            """,
            (expiry, username),
        )

        conn.commit()

        if cur.rowcount == 0:
            raise RuntimeError(f"Usuário '{username}' não encontrado no banco.")

    return True


def extract_payment_id(payload: dict) -> str | None:
    if not isinstance(payload, dict):
        return None

    data = payload.get("data")

    if isinstance(data, dict):
        payment_id = data.get("id")
        if payment_id:
            return str(payment_id)

    payment_id = payload.get("id")
    if payment_id:
        return str(payment_id)

    return None


# =========================================================
# ROUTES
# =========================================================

@app.route("/")
def home():
    return jsonify({"status": "Webhook online"}), 200


@app.route("/health")
def health():
    return "OK", 200


@app.route("/webhook", methods=["POST"])
def webhook():
    try:
        payload = request.get_json(silent=True) or {}
        args = request.args or {}

        log(f"WEBHOOK RECEBIDO payload={payload} args={dict(args)}")

        payment_id = (
            extract_payment_id(payload)
            or args.get("id")
            or args.get("data.id")
        )

        event_type = (
            payload.get("type")
            or args.get("type")
            or args.get("topic")
            or ""
        ).lower()

        if not payment_id:
            log("payment_id não encontrado. Ignorando webhook.")
            return jsonify({"status": "ignored", "reason": "missing_payment_id"}), 200

        if payment_already_processed(payment_id):
            log(f"payment_id {payment_id} já processado.")
            return jsonify({"status": "already_processed"}), 200

        payment = fetch_payment(payment_id)
        status = str(payment.get("status", "")).lower()
        external_reference = str(payment.get("external_reference", "")).strip()

        log(
            f"payment_id={payment_id} status={status} "
            f"external_reference={external_reference} event_type={event_type}"
        )

        if status != "approved":
            log(f"Pagamento {payment_id} ainda não aprovado.")
            return jsonify(
                {
                    "status": "pending",
                    "payment_id": payment_id,
                    "mp_status": status,
                }
            ), 200

        if not external_reference:
            log(f"Pagamento {payment_id} aprovado, mas external_reference ausente.")
            return jsonify(
                {
                    "status": "approved_but_missing_user",
                    "payment_id": payment_id,
                }
            ), 200

        activate_user_plan(external_reference, days=30)
        mark_payment_processed(payment_id, external_reference, status)

        log(f"Plano ativado para {external_reference}")
        return jsonify(
            {
                "status": "ok",
                "payment_id": payment_id,
                "user": external_reference,
                "activated_days": 30,
            }
        ), 200

    except Exception as exc:
        log(f"ERRO WEBHOOK: {exc}")
        return jsonify({"status": "error", "error": str(exc)}), 500


# =========================================================
# START
# =========================================================

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)