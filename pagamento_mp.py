# pagamento_mp.py
import os
import mercadopago
import streamlit as st

# =========================================================
# CONFIGURAÇÕES MERCADO PAGO
# =========================================================

MP_ACCESS_TOKEN = os.getenv("MP_ACCESS_TOKEN", "").strip()
WEBHOOK_URL = os.getenv("WEBHOOK_URL", "").strip()

# =========================================================
# VALIDAR TOKEN
# =========================================================

if not MP_ACCESS_TOKEN:
    st.error("MP_ACCESS_TOKEN não encontrado.")
    st.stop()

# =========================================================
# SDK MERCADO PAGO
# =========================================================

sdk = mercadopago.SDK(MP_ACCESS_TOKEN)

# =========================================================
# GERAR LINK DE PAGAMENTO
# =========================================================

def criar_pagamento(usuario: str) -> str | None:
    """
    Cria uma preferência de pagamento no Mercado Pago para o usuário informado
    e retorna o link do checkout (init_point).
    """
    try:
        preference_data = {
            "items": [
                {
                    "title": f"Acesso Premium - {usuario}",
                    "quantity": 1,
                    "currency_id": "BRL",
                    "unit_price": 1.00
                }
            ],
            "external_reference": usuario,
            "notification_url": WEBHOOK_URL,
            "back_urls": {
                "success": "https://orcamento-premium-prod.onrender.com",
                "failure": "https://orcamento-premium-prod.onrender.com",
                "pending": "https://orcamento-premium-prod.onrender.com"
            },
            "auto_return": "approved"
        }

        # Cria a preferência de pagamento
        preference_response = sdk.preference().create(preference_data)
        preference = preference_response.get("response", {})

        # Retorna o link do checkout
        init_point = preference.get("init_point")
        if not init_point:
            st.error("Erro Mercado Pago: init_point não encontrado.")
            return None

        return init_point

    except Exception as e:
        st.error(f"Erro ao criar pagamento: {e}")
        return None


# =========================================================
# BOTÃO DE PAGAMENTO
# =========================================================

def mostrar_botao_pagamento(usuario: str) -> None:
    """
    Mostra um botão no Streamlit que gera o link do Mercado Pago para o usuário.
    """
    if st.button("💳 Comprar acesso premium", use_container_width=True):
        link_pagamento = criar_pagamento(usuario)
        if link_pagamento:
            st.success("Checkout gerado com sucesso.")
            st.markdown(
                f"""
                <a href="{link_pagamento}" target="_blank">
                    <button
                        style="
                            width:100%;
                            padding:14px;
                            border:none;
                            border-radius:10px;
                            background:#009ee3;
                            color:white;
                            font-size:18px;
                            font-weight:bold;
                            cursor:pointer;
                            margin-top:10px;
                        "
                    >
                        🔓 Abrir pagamento Mercado Pago
                    </button>
                </a>
                """,
                unsafe_allow_html=True
            )