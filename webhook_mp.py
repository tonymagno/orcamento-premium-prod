<<<<<<< HEAD
from flask import Flask, request, jsonify
from pathlib import Path
import os
import tomllib
import requests
from datetime import datetime

from billing import ativar_plano
from db import init_db

app = Flask(__name__)

BASE_DIR = Path(__file__).resolve().parent
SECRETS_PATH = BASE_DIR / ".streamlit" / "secrets.toml"


def carregar_access_token() -> str:
    """
    Lê o MP_ACCESS_TOKEN do .streamlit/secrets.toml.
    Também aceita variável de ambiente MP_ACCESS_TOKEN.
    """
    token_env = os.getenv("MP_ACCESS_TOKEN", "").strip()
    if token_env:
        return token_env

    if not SECRETS_PATH.exists():
        raise FileNotFoundError(
            f"Arquivo de secrets não encontrado em: {SECRETS_PATH}"
        )

    with SECRETS_PATH.open("rb") as f:
        secrets = tomllib.load(f)

    token = secrets.get("MP_ACCESS_TOKEN", "").strip()
    if not token:
        raise KeyError("MP_ACCESS_TOKEN não encontrado em .streamlit/secrets.toml")

    return token


def buscar_pagamento(payment_id: str) -> dict:
    """
    Consulta o pagamento direto na API do Mercado Pago.
    """
    token = carregar_access_token()

    url = f"https://api.mercadopago.com/v1/payments/{payment_id}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }

    response = requests.get(url, headers=headers, timeout=30)
    response.raise_for_status()
    return response.json()


def extrair_payment_id(payload: dict) -> str | None:
    """
    Aceita diferentes formatos de webhook do Mercado Pago.
    Pode vir como:
    - data.id
    - resource
    - querystring data.id
    """
    if not isinstance(payload, dict):
        return None

    data = payload.get("data")
    if isinstance(data, dict):
        payment_id = data.get("id")
        if payment_id:
            return str(payment_id)

    resource = payload.get("resource")
    if resource:
        return str(resource)

    request_id = request.args.get("data.id")
    if request_id:
        return str(request_id)

    return None


@app.get("/health")
def health():
    return jsonify(
        {
            "ok": True,
            "time": datetime.now().isoformat(timespec="seconds"),
        }
    ), 200


@app.post("/webhook/mercadopago")
def webhook_mercadopago():
    init_db()

    try:
        payload = request.get_json(silent=True) or {}

        print("\n==============================")
        print("WEBHOOK RECEBIDO")
        print(payload)
        print("==============================\n")

        payment_id = extrair_payment_id(payload)

        if not payment_id:
            print("Nenhum payment_id encontrado no webhook.")
            return jsonify({"ok": True, "message": "sem payment_id"}), 200

        pagamento = buscar_pagamento(payment_id)

        status = pagamento.get("status")
        usuario = pagamento.get("external_reference")

        print(f"payment_id: {payment_id}")
        print(f"status: {status}")
        print(f"usuario: {usuario}")

        if status == "approved" and usuario:
            ativar_plano(usuario, dias=30)
            print(f"PLANO ATIVADO PARA: {usuario}")
        else:
            print("Pagamento ainda não aprovado ou sem external_reference.")

        return jsonify(
            {
                "ok": True,
                "payment_id": payment_id,
                "status": status,
                "usuario": usuario,
            }
        ), 200

    except requests.exceptions.RequestException as e:
        print("ERRO AO CONSULTAR MERCADO PAGO:", e)
        return jsonify({"ok": False, "error": f"erro_api_mp: {str(e)}"}), 200

    except Exception as e:
        print("ERRO NO WEBHOOK:", e)
        return jsonify({"ok": False, "error": str(e)}), 200


if __name__ == "__main__":
=======
from flask import Flask, request, jsonify
from pathlib import Path
import os
import tomllib
import requests
from datetime import datetime

from billing import ativar_plano
from db import init_db

app = Flask(__name__)

BASE_DIR = Path(__file__).resolve().parent
SECRETS_PATH = BASE_DIR / ".streamlit" / "secrets.toml"


def carregar_access_token() -> str:
    """
    Lê o MP_ACCESS_TOKEN do .streamlit/secrets.toml.
    Também aceita variável de ambiente MP_ACCESS_TOKEN.
    """
    token_env = os.getenv("MP_ACCESS_TOKEN", "").strip()
    if token_env:
        return token_env

    if not SECRETS_PATH.exists():
        raise FileNotFoundError(
            f"Arquivo de secrets não encontrado em: {SECRETS_PATH}"
        )

    with SECRETS_PATH.open("rb") as f:
        secrets = tomllib.load(f)

    token = secrets.get("MP_ACCESS_TOKEN", "").strip()
    if not token:
        raise KeyError("MP_ACCESS_TOKEN não encontrado em .streamlit/secrets.toml")

    return token


def buscar_pagamento(payment_id: str) -> dict:
    """
    Consulta o pagamento direto na API do Mercado Pago.
    """
    token = carregar_access_token()

    url = f"https://api.mercadopago.com/v1/payments/{payment_id}"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }

    response = requests.get(url, headers=headers, timeout=30)
    response.raise_for_status()
    return response.json()


def extrair_payment_id(payload: dict) -> str | None:
    """
    Aceita diferentes formatos de webhook do Mercado Pago.
    Pode vir como:
    - data.id
    - resource
    - querystring data.id
    """
    if not isinstance(payload, dict):
        return None

    data = payload.get("data")
    if isinstance(data, dict):
        payment_id = data.get("id")
        if payment_id:
            return str(payment_id)

    resource = payload.get("resource")
    if resource:
        return str(resource)

    request_id = request.args.get("data.id")
    if request_id:
        return str(request_id)

    return None


@app.get("/health")
def health():
    return jsonify(
        {
            "ok": True,
            "time": datetime.now().isoformat(timespec="seconds"),
        }
    ), 200


@app.post("/webhook/mercadopago")
def webhook_mercadopago():
    init_db()

    try:
        payload = request.get_json(silent=True) or {}

        print("\n==============================")
        print("WEBHOOK RECEBIDO")
        print(payload)
        print("==============================\n")

        payment_id = extrair_payment_id(payload)

        if not payment_id:
            print("Nenhum payment_id encontrado no webhook.")
            return jsonify({"ok": True, "message": "sem payment_id"}), 200

        pagamento = buscar_pagamento(payment_id)

        status = pagamento.get("status")
        usuario = pagamento.get("external_reference")

        print(f"payment_id: {payment_id}")
        print(f"status: {status}")
        print(f"usuario: {usuario}")

        if status == "approved" and usuario:
            ativar_plano(usuario, dias=30)
            print(f"PLANO ATIVADO PARA: {usuario}")
        else:
            print("Pagamento ainda não aprovado ou sem external_reference.")

        return jsonify(
            {
                "ok": True,
                "payment_id": payment_id,
                "status": status,
                "usuario": usuario,
            }
        ), 200

    except requests.exceptions.RequestException as e:
        print("ERRO AO CONSULTAR MERCADO PAGO:", e)
        return jsonify({"ok": False, "error": f"erro_api_mp: {str(e)}"}), 200

    except Exception as e:
        print("ERRO NO WEBHOOK:", e)
        return jsonify({"ok": False, "error": str(e)}), 200


if __name__ == "__main__":
>>>>>>> 5fe7d92c583b7d119e422e0dbdddb65a990edbe4
    app.run(host="0.0.0.0", port=8000, debug=False)