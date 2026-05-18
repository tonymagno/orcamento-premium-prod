import os
from datetime import datetime, timedelta

import mercadopago
from flask import Flask, jsonify, request

from db import get_connection, init_db, get_user

app = Flask(__name__)

MP_ACCESS_TOKEN = os.getenv("MP_ACCESS_TOKEN", "").strip()
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()

init_db()

if not MP_ACCESS_TOKEN:
    print("AVISO: MP_ACCESS_TOKEN não definido no webhook.")
    sdk = None
else:
    sdk = mercadopago.SDK(MP_ACCESS_TOKEN)


@app.route("/health", methods=["GET"])
def health():
    return "OK", 200


def liberar_usuario(usuario: str, dias: int = 30) -> bool:
    usuario = (usuario or "").strip()
    if not usuario:
        return False

    conn = get_connection()
    cur = conn.cursor()

    expires_at = (datetime.now() + timedelta(days=dias)).isoformat(timespec="seconds")

    cur.execute(
        """
        UPDATE users
        SET premium = 1,
            plan_expires = %s
        WHERE username = %s
        """,
        (expires_at, usuario),
    )

    conn.commit()
    affected = cur.rowcount
    cur.close()
    conn.close()
    return affected > 0


@app.route("/webhook", methods=["POST"])
def webhook():
    try:
        if sdk is None:
            return jsonify({"erro": "MP_ACCESS_TOKEN ausente"}), 500

        payment_id = request.args.get("data.id") or request.args.get("id")
        if not payment_id:
            payload = request.get_json(silent=True) or {}
            payment_id = (
                payload.get("data", {}).get("id")
                or payload.get("id")
                or payload.get("data.id")
            )

        if not payment_id:
            return jsonify({"erro": "payment id ausente"}), 400

        pagamento = sdk.payment().get(payment_id)
        response = pagamento.get("response", {})

        status = response.get("status")
        external_reference = response.get("external_reference")

        print("PAYMENT ID:", payment_id)
        print("STATUS:", status)
        print("USUARIO:", external_reference)

        if status == "approved" and external_reference:
            user = get_user(external_reference)
            if user:
                liberado = liberar_usuario(external_reference, dias=30)
                if liberado:
                    print("USUÁRIO LIBERADO:", external_reference)
                else:
                    print("NENHUMA LINHA ATUALIZADA PARA:", external_reference)
            else:
                print("USUÁRIO NÃO ENCONTRADO NO BANCO:", external_reference)

        return jsonify({"status": "ok"}), 200

    except Exception as e:
        print("ERRO WEBHOOK:", str(e))
        return jsonify({"erro": str(e)}), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)