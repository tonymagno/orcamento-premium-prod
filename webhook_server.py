from flask import Flask, request, jsonify
import os
import mercadopago

from billing import ativar_plano

app = Flask(__name__)

ACCESS_TOKEN = os.getenv("MP_ACCESS_TOKEN", "").strip()
sdk = mercadopago.SDK(ACCESS_TOKEN)


@app.route("/", methods=["GET"])
def home():
    return jsonify({"status": "Webhook online"}), 200


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"}), 200


def extrair_payment_id():
    payload = request.get_json(silent=True) or {}

    payment_id = request.args.get("data.id") or request.args.get("id")

    if not payment_id and isinstance(payload, dict):
        payment_id = payload.get("data", {}).get("id") or payload.get("id")

    return payment_id, payload


@app.route("/webhook", methods=["POST"])
def webhook():
    try:
        payment_id, payload = extrair_payment_id()

        print("\n==============================")
        print("WEBHOOK RECEBIDO")
        print("ARGS:", dict(request.args))
        print("PAYLOAD:", payload)
        print("PAYMENT_ID:", payment_id)
        print("==============================\n")

        # Se não vier payment_id, apenas responde 200 para evitar retries.
        if not payment_id:
            return jsonify({"ok": True, "msg": "sem payment_id"}), 200

        # Mercado Pago pode mandar payment_id como string
        payment_info = sdk.payment().get(payment_id)
        payment = payment_info.get("response", {})

        status = payment.get("status")
        external_reference = payment.get("external_reference")

        print("STATUS:", status)
        print("EXTERNAL_REFERENCE:", external_reference)

        if status == "approved" and external_reference:
            ativar_plano(external_reference, dias=30)
            print(f"USUÁRIO ATIVADO: {external_reference}")

        return jsonify({"ok": True}), 200

    except Exception as e:
        print("ERRO WEBHOOK:", e)
        return jsonify({"ok": False, "erro": str(e)}), 200


if __name__ == "__main__":
    port = int(os.getenv("PORT", 10000))
    app.run(host="0.0.0.0", port=port)