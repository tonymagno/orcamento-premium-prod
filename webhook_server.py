from flask import Flask, request, jsonify
import sqlite3
import os
from datetime import datetime, timedelta

app = Flask(__name__)

DB_NAME = "database.db"


# =====================================================
# HEALTH CHECK
# =====================================================

@app.route("/health")
def health():
    return "OK", 200


# =====================================================
# WEBHOOK
# =====================================================

@app.route("/webhook", methods=["POST"])
def webhook():

    try:

        data = request.json

        print("WEBHOOK RECEBIDO:")
        print(data)

        if not data:
            return jsonify({"erro": "sem dados"}), 400

        # ==========================================
        # IDENTIFICAÇÃO DO PAGAMENTO
        # ==========================================

        payment_id = None

        if "data" in data:
            payment_id = data["data"].get("id")

        if not payment_id:
            return jsonify({"erro": "payment_id ausente"}), 400

        # ==========================================
        # ATIVAÇÃO MANUAL DE TESTE
        # ==========================================

        username = "teste01"

        conn = sqlite3.connect(DB_NAME)

        cursor = conn.cursor()

        nova_data = (
            datetime.now() + timedelta(days=30)
        ).strftime("%Y-%m-%d %H:%M:%S")

        cursor.execute(
            """
            UPDATE users
            SET plan_expires = ?
            WHERE username = ?
            """,
            (nova_data, username)
        )

        conn.commit()

        conn.close()

        print(f"Plano ativado para {username}")

        return jsonify({
            "status": "ok",
            "usuario": username
        }), 200

    except Exception as e:

        print("ERRO WEBHOOK:")
        print(str(e))

        return jsonify({
            "erro": str(e)
        }), 500


# =====================================================
# ROOT
# =====================================================

@app.route("/")
def home():
    return jsonify({
        "status": "Webhook online"
    })


# =====================================================
# START
# =====================================================

if __name__ == "__main__":

    port = int(os.environ.get("PORT", 10000))

    app.run(
        host="0.0.0.0",
        port=port
    )