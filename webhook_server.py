from fastapi import FastAPI, Request
import sqlite3
import json
import mercadopago
import os

app = FastAPI()

# TOKEN DO MERCADO PAGO
ACCESS_TOKEN = os.getenv("MP_ACCESS_TOKEN")

sdk = mercadopago.SDK(ACCESS_TOKEN)


# =========================
# FUNÇÃO ATIVAR USUÁRIO
# =========================
def ativar_usuario(username):

    conn = sqlite3.connect("usuarios.db")
    cursor = conn.cursor()

    try:
        cursor.execute("""
            UPDATE usuarios
            SET premium = 1
            WHERE username = ?
        """, (username,))

        conn.commit()

        print(f"✅ Usuário ativado: {username}")

    except Exception as erro:
        print(f"❌ Erro ao ativar usuário: {erro}")

    finally:
        conn.close()


# =========================
# WEBHOOK MERCADO PAGO
# =========================
@app.post("/webhook")
async def webhook(request: Request):

    try:

        body = await request.json()

        print("📩 WEBHOOK RECEBIDO:")
        print(json.dumps(body, indent=4))

        # TIPO DO EVENTO
        tipo = body.get("type")

        if tipo == "payment":

            payment_id = body["data"]["id"]

            print(f"💰 Payment ID: {payment_id}")

            pagamento = sdk.payment().get(payment_id)

            dados = pagamento["response"]

            status = dados.get("status")

            print(f"📌 Status pagamento: {status}")

            # PAGAMENTO APROVADO
            if status == "approved":

                external_reference = dados.get("external_reference")

                print(f"👤 Usuário pagamento: {external_reference}")

                if external_reference:
                    ativar_usuario(external_reference)

        return {"status": "ok"}

    except Exception as erro:

        print(f"❌ ERRO WEBHOOK: {erro}")

        return {
            "erro": str(erro)
        }


# =========================
# ROTA TESTE
# =========================
@app.get("/")
async def home():
    return {
        "status": "Webhook online"
    }