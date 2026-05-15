from flask import Flask, request, jsonify
import mercadopago
import os
import psycopg2

# =====================================================
# CONFIG
# =====================================================

app = Flask(__name__)

@app.route("/health")
def health():
    return "OK", 200

MP_ACCESS_TOKEN = os.getenv("MP_ACCESS_TOKEN")
DATABASE_URL = os.getenv("DATABASE_URL")

sdk = mercadopago.SDK(MP_ACCESS_TOKEN)

# =====================================================
# CONEXÃO BANCO
# =====================================================

def get_conn():
    return psycopg2.connect(DATABASE_URL)

# =====================================================
# CRIAR TABELA
# =====================================================

def criar_tabela():
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS usuarios (
            id SERIAL PRIMARY KEY,
            usuario TEXT UNIQUE,
            premium BOOLEAN DEFAULT FALSE
        )
    """)

    conn.commit()
    cur.close()
    conn.close()

# criar_tabela()

# =====================================================
# WEBHOOK
# =====================================================

@app.route("/webhook", methods=["POST"])
def webhook():

    try:

        data_id = request.args.get("data.id")

        if not data_id:
            return jsonify({"erro": "payment id ausente"}), 400

        pagamento = sdk.payment().get(data_id)
        response = pagamento["response"]

        status = response.get("status")

        external_reference = response.get("external_reference")

        print("STATUS:", status)
        print("USUARIO:", external_reference)

        # =================================================
        # PAGAMENTO APROVADO
        # =================================================

        if status == "approved" and external_reference:

            conn = get_conn()
            cur = conn.cursor()

            cur.execute("""
                INSERT INTO usuarios (usuario, premium)
                VALUES (%s, TRUE)
                ON CONFLICT (usuario)
                DO UPDATE SET premium = TRUE
            """, (external_reference,))

            conn.commit()

            cur.close()
            conn.close()

            print("USUÁRIO LIBERADO")

        return jsonify({"status": "ok"}), 200

    except Exception as e:

        print("ERRO WEBHOOK:", str(e))

        return jsonify({
            "erro": str(e)
        }), 500

# =====================================================
# START
# =====================================================

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)