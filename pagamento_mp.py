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

def gerar_link_pagamento(usuario):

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

            # IMPORTANTE PARA IDENTIFICAR O USUÁRIO
            "external_reference": usuario,

            # WEBHOOK
            "notification_url": WEBHOOK_URL,

            # URLS DE RETORNO
            "back_urls": {
                "success": "https://orcamento-premium-prod.onrender.com",
                "failure": "https://orcamento-premium-prod.onrender.com",
                "pending": "https://orcamento-premium-prod.onrender.com"
            },

            "auto_return": "approved"

        }

        # CRIAR PREFERÊNCIA
        preference_response = sdk.preference().create(preference_data)

        # RESPONSE
        preference = preference_response.get("response", {})

        # LINK PAGAMENTO
        init_point = preference.get("init_point")

        if not init_point:
            st.error("Erro Mercado Pago: init_point não encontrado.")
            return None

        return init_point

    except Exception as e:
        st.error(f"Erro Mercado Pago: {e}")
        return None


# =========================================================
# MOSTRAR BOTÃO PAGAMENTO
# =========================================================

def mostrar_botao_pagamento(usuario):

    if st.button(
        "💳 Comprar acesso premium",
        use_container_width=True
    ):

        link_pagamento = gerar_link_pagamento(usuario)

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