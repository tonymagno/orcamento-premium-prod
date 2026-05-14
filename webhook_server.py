from flask import Flask, request, jsonify
import mercadopago
import sqlite3
import os

# ==========================================
# FLASK
# ==========================================

app = Flask(__name__)

# ==========================================
# MERCADO PAGO
# ==========================================

ACCESS_TOKEN = os.getenv("MP_ACCESS_TOKEN")

sdk = mercadopago.SDK(ACCESS_TOKEN)

# ==========================================
# WEBHOOK TESTE
# ==========================================

@app.route("/", methods=["GET"])
def home():
    return jsonify({"status": "Webhook online"})


# ==========================================
# WEBHOOK MERCADO PAGO
# ==========================================

@app.route("/webhook", methods=["POST"])
def webhook():

    try:

        data = request.json

        print("WEBHOOK RECEBIDO:")
        print(data)

        # ==========================================
        # PEGA O ID DO PAGAMENTO
        # ==========================================

        payment_id = data.get("data", {}).get("id")

        if not payment_id:
            return jsonify({"erro": "Pagamento sem ID"}), 400

        # ==========================================
        # CONSULTA PAGAMENTO
        # ==========================================

        payment_info = sdk.payment().get(payment_id)

        payment = payment_info["response"]

        print("PAGAMENTO:")
        print(payment)

        status = payment.get("status")

        # ==========================================
        # PAGAMENTO APROVADO
        # ==========================================

        if status == "approved":

            usuario = payment.get("external_reference")

            print(f"USUARIO: {usuario}")

            if usuario:

                conn = sqlite3.connect("usuarios.db")

                cursor = conn.cursor()

                cursor.execute("""
                    UPDATE usuarios
                    SET premium = 1
                    WHERE usuario = ?
                """, (usuario,))

                conn.commit()

                conn.close()

                print(f"USUARIO PREMIUM ATIVADO: {usuario}")

        return jsonify({"status": "ok"}), 200

    except Exception as erro:

        print(f"ERRO WEBHOOK: {erro}")

        return jsonify({"erro": str(erro)}), 500


# ==========================================
# START
# ==========================================

if __name__ == "__main__":

    port = int(os.environ.get("PORT", 10000))

    app.run(host="0.0.0.0", port=port)