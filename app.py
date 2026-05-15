# =====================================================
# app.py - Sistema de Orçamento Premium
# =====================================================

import re
from datetime import datetime
from io import BytesIO
from urllib.parse import quote as url_quote
from xml.sax.saxutils import escape

import pandas as pd
import streamlit as st
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from billing import ativar_plano, expirar_plano, verificar_acesso
from db import create_user, get_quotes, get_user, init_db, login_user, save_quote
from pagamento_mp import mostrar_botao_pagamento  # novo módulo com Mercado Pago

# =====================================================
# CONFIGURAÇÃO STREAMLIT
# =====================================================

st.set_page_config(
    page_title="Sistema de Orçamento Premium",
    page_icon="💼",
    layout="wide",
)

init_db()


# =====================================================
# ESTADO
# =====================================================

def init_state() -> None:
    defaults = {
        "logged": False,
        "user": "",
        "payment_url": "",
        "services": [],
        "last_quote": None,
        "auth_mode": "Entrar",
        "business_name": "",
        "client_name": "",
        "whatsapp": "",
        "service_desc": "",
        "service_qty": 1,
        "service_price": 0.0,
        "discount": 0.0,
        "extra_fee": 0.0,
        "clear_service_form": False,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value

init_state()

if "user" in st.query_params and st.query_params["user"]:
    st.session_state.logged = True
    st.session_state.user = st.query_params["user"]

# =====================================================
# FUNÇÕES AUXILIARES
# =====================================================

def format_brl(value: float) -> str:
    try:
        return f"R$ {float(value):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    except Exception:
        return "R$ 0,00"

def sanitize_whatsapp(value: str) -> str:
    return re.sub(r"\D", "", value or "")

def sanitize_filename(value: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9_-]+", "_", (value or "").strip())
    return value.strip("_") or "orcamento"

def calcular_total(services: list[dict], desconto: float, taxa_extra: float) -> tuple[float, float]:
    subtotal = sum(float(item["quantidade"]) * float(item["preco_unitario"]) for item in services)
    total = max(subtotal - float(desconto) + float(taxa_extra), 0.0)
    return subtotal, total


# =====================================================
# LOGIN / AUTENTICAÇÃO
# =====================================================

def render_login() -> None:
    st.markdown(
        """
        <div style="padding:2rem;background:#111827;border-radius:12px;color:white;">
            <h1>Sistema de Orçamento <span style='color:#f6d365;'>Premium</span></h1>
            <p>Entre para criar orçamentos, gerar PDF e enviar via WhatsApp.</p>
        </div>
        """, unsafe_allow_html=True
    )

    st.session_state.auth_mode = st.radio("Acesso", ["Entrar", "Cadastrar"], horizontal=True)

    username = st.text_input("Usuário", placeholder="Digite seu usuário")
    password = st.text_input("Senha", type="password", placeholder="Digite sua senha")

    col1, col2 = st.columns(2)

    with col1:
        if st.session_state.auth_mode == "Cadastrar":
            if st.button("Criar conta"):
                if not username.strip() or not password.strip():
                    st.error("Preencha usuário e senha.")
                else:
                    ok = create_user(username.strip(), password.strip())
                    if ok:
                        st.success("Conta criada com sucesso.")
                    else:
                        st.error("Usuário já existe ou houve erro.")
        else:
            if st.button("Entrar"):
                user = login_user(username.strip(), password.strip())
                if user:
                    st.session_state.logged = True
                    st.session_state.user = username.strip()
                    st.success("Login efetuado com sucesso!")
                    st.experimental_rerun()
                else:
                    st.error("Usuário ou senha incorretos.")

    with col2:
        st.info("Dica: crie uma conta de teste para validar o fluxo e depois use o usuário premium.")


# =====================================================
# PAYWALL
# =====================================================

def render_paywall() -> None:
    user = st.session_state.user
    access_ok = verificar_acesso(user)

    st.markdown(
        f"""
        <div style="padding:2rem;background:#111827;border-radius:12px;color:white;">
            <h2>🔒 Acesso Premium</h2>
            <p>Seu acesso está bloqueado.</p>
            <b>Usuário:</b> {user}<br/>
            <b>Status:</b> {"Plano ativo" if access_ok else "Plano expirado ou não ativado"}
        </div>
        """, unsafe_allow_html=True
    )

    codigo = st.text_input("Código de ativação", placeholder="Ex: VIP123")

    col1, col2 = st.columns([1, 1])

    with col1:
        if st.button("🚀 Ativar plano"):
            if codigo.strip().upper() == "VIP123":
                if ativar_plano(user, dias=30):
                    st.success("Plano ativado com sucesso.")
                    st.experimental_rerun()
                else:
                    st.error("Não foi possível ativar o plano para este usuário.")
            else:
                st.error("Código inválido.")

    with col2:
        mostrar_botao_pagamento(user)  # integra pagamento_mp.py


# =====================================================
# FUNÇÕES PREMIUM APP
# =====================================================

def limpar_formulario_servico() -> None:
    st.session_state.service_desc = ""
    st.session_state.service_qty = 1
    st.session_state.service_price = 0.0

def adicionar_servico() -> None:
    if not st.session_state.service_desc.strip():
        st.error("Informe a descrição do serviço.")
        return
    st.session_state.services.append({
        "servico": st.session_state.service_desc.strip(),
        "quantidade": int(st.session_state.service_qty),
        "preco_unitario": float(st.session_state.service_price),
    })
    limpar_formulario_servico()
    st.experimental_rerun()


# =====================================================
# RENDER PREMIUM APP
# =====================================================

def render_premium_app() -> None:
    user = st.session_state.user
    user_row = get_user(user)

    st.markdown(f"<h1>Sistema de Orçamento Premium</h1>", unsafe_allow_html=True)

    if st.button("Sair"):
       st.session_state.logged = False
       st.session_state.user = ""
       st.query_params.clear()

    left, right = st.columns([1.35, 1], gap="large")

    with left:
        st.subheader("Dados principais")
        business_name = st.text_input("Nome do negócio", key="business_name")
        client_name = st.text_input("Cliente", key="client_name")
        whatsapp = st.text_input("WhatsApp", key="whatsapp")

        st.subheader("Adicionar serviço")
        st.text_input("Descrição do serviço", key="service_desc")
        st.number_input("Quantidade", min_value=1, step=1, key="service_qty")
        st.number_input("Preço unitário", min_value=0.0, step=10.0, key="service_price")
        st.button("➕ Adicionar serviço", on_click=adicionar_servico)

        st.subheader("Serviços adicionados")
        for idx, item in enumerate(st.session_state.services):
            c1, c2, c3, c4, c5 = st.columns([4, 1, 1, 1, 0.7])
            c1.markdown(f"**{item['servico']}**")
            c2.write(f"Qtd: {item['quantidade']}")
            c3.write(format_brl(item["preco_unitario"]))
            c4.write(format_brl(float(item["quantidade"]) * float(item["preco_unitario"])))
            if c5.button("🗑️", key=f"remove_service_{idx}"):
                st.session_state.services.pop(idx)
                st.experimental_rerun()

    with right:
        st.subheader("Cálculo")
        desconto = st.number_input("Desconto", min_value=0.0, key="discount")
        taxa_extra = st.number_input("Taxa extra", min_value=0.0, key="extra_fee")
        subtotal, total = calcular_total(st.session_state.services, desconto, taxa_extra)
        st.markdown(f"<h3>TOTAL FINAL: {format_brl(total)}</h3>", unsafe_allow_html=True)

# =====================================================
# MAIN
# =====================================================

# Mantém login persistente
user = st.session_state.get("user")
if user and verificar_acesso(user):
    st.session_state.logged = True

if not st.session_state.logged:
    render_login()
elif not verificar_acesso(st.session_state.user):
    render_paywall()
else:
    render_premium_app()