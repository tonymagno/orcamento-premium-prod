from fastapi import FastAPI, Request
import mercadopago
import os

from billing import ativar_plano

app = FastAPI()

sdk = mercadopago.SDK(os.getenv("MP_ACCESS_TOKEN"))


@app.post("/webhook")
async def mercado_pago_webhook(request: Request):

    try:
        data = await request.json()

        print("WEBHOOK RECEBIDO:")
        print(data)

        if data.get("type") == "payment":

            payment_id = data["data"]["id"]

            payment_info = sdk.payment().get(payment_id)

            payment = payment_info["response"]

            status = payment.get("status")

            external_reference = payment.get("external_reference")

            print("STATUS:", status)
            print("USUARIO:", external_reference)

            if status == "approved":

                ativar_plano(external_reference, dias=30)

                print(f"Plano ativado para {external_reference}")

        return {"status": "ok"}

    except Exception as e:
        print("ERRO WEBHOOK:", e)
        return {"erro": str(e)}