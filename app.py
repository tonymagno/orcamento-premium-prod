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
from pagamento_mp import mostrar_botao_pagamento  # Deve retornar URL do checkout

# =====================================================
# CONFIG
# =====================================================
st.set_page_config(page_title="Sistema de Orçamento Premium",
                   page_icon="💼", layout="wide")

init_db()


# =====================================================
# ESTADO
# =====================================================
def init_state():
    defaults = {
        "logged": False,
        "user": "",
        "payment_url": "",
        "services": [],
        "last_quote": None,
        "business_name": "",
        "client_name": "",
        "whatsapp": "",
        "service_desc": "",
        "service_qty": 1,
        "service_price": 0.0,
        "discount": 0.0,
        "extra_fee": 0.0,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


init_state()


# =====================================================
# HELPERS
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


def calcular_total(services: list[dict], desconto: float, taxa_extra: float):
    subtotal = sum(float(item["quantidade"]) * float(item["preco_unitario"]) for item in services)
    total = max(subtotal - float(desconto) + float(taxa_extra), 0.0)
    return subtotal, total


def gerar_mensagem_whatsapp(quote: dict) -> str:
    linhas = [
        "*ORÇAMENTO PREMIUM*",
        "",
        f"Negócio: {quote['business_name']}",
        f"Cliente: {quote['client_name']}",
        "",
        "Serviços:",
    ]
    for item in quote["services"]:
        total_item = float(item["quantidade"]) * float(item["preco_unitario"])
        linhas.append(
            f"- {item['servico']} | Qtd: {item['quantidade']} | "
            f"{format_brl(item['preco_unitario'])} | {format_brl(total_item)}"
        )
    linhas.extend(
        [
            "",
            f"Subtotal: {format_brl(quote['subtotal'])}",
            f"Desconto: {format_brl(quote['discount'])}",
            f"Taxa extra: {format_brl(quote['extra_fee'])}",
            f"TOTAL: {format_brl(quote['total'])}",
        ]
    )
    return "\n".join(linhas)


def gerar_link_whatsapp(quote: dict) -> str:
    numero = sanitize_whatsapp(quote.get("whatsapp", ""))
    if not numero:
        return ""
    mensagem = gerar_mensagem_whatsapp(quote)
    return f"https://wa.me/{numero}?text={url_quote(mensagem)}"


def gerar_pdf_bytes(quote: dict) -> bytes:
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4,
                            rightMargin=18 * mm,
                            leftMargin=18 * mm,
                            topMargin=18 * mm,
                            bottomMargin=18 * mm)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "TitlePremium",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=20,
        textColor=colors.HexColor("#111827"),
    )
    normal_style = ParagraphStyle(
        "NormalPremium",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=9,
        textColor=colors.HexColor("#111827"),
    )

    story = [Paragraph("ORÇAMENTO PREMIUM", title_style), Spacer(1, 6)]
    story.append(Paragraph(f"<b>Negócio:</b> {escape(quote['business_name'])}", normal_style))
    story.append(Paragraph(f"<b>Cliente:</b> {escape(quote['client_name'])}", normal_style))
    story.append(Paragraph(f"<b>WhatsApp:</b> {escape(quote['whatsapp'])}", normal_style))
    story.append(Paragraph(f"<b>Data:</b> {escape(quote['created_at'])}", normal_style))

    doc.build(story)
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes


# =====================================================
# CSS
# =====================================================
def aplicar_css():
    st.markdown("""
    <style>
    html, body, [class*="css"] {background: radial-gradient(circle at top, #111827 0%, #050816 55%, #02030a 100%); color:white;}
    .block-container {max-width:1400px;padding-top:1.25rem;}
    .hero {background:linear-gradient(135deg, rgba(17,24,39,0.95), rgba(2,6,23,0.95)); border-radius:28px; padding:2rem; margin-bottom:1.5rem;}
    .gold {color:#f6d365;}
    .total-box {background:linear-gradient(90deg, rgba(251,191,36,0.16), rgba(17,24,39,0.95)); border-radius:20px; padding:1.25rem; font-weight:800;}
    .card-soft {background:rgba(15,23,42,0.75); border-radius:20px; padding:1rem; margin-bottom:1rem;}
    .stButton button {border-radius:14px;font-weight:700;}
    </style>
    """, unsafe_allow_html=True)


# =====================================================
# LOGIN
# =====================================================
def render_login():
    st.markdown(
        """<div class="hero">
            <h1>Sistema de Orçamento <span class="gold">Premium</span></h1>
            <div style="color:#cbd5e1;font-size:18px;margin-top:10px;">
                Plataforma profissional para orçamentos, PDF e WhatsApp.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    modo = st.radio("Acesso", ["Entrar", "Cadastrar"], horizontal=True)
    username = st.text_input("Usuário")
    password = st.text_input("Senha", type="password")

    if modo == "Cadastrar":
        if st.button("Criar conta", use_container_width=True):
            if not username.strip() or not password.strip():
                st.error("Preencha usuário e senha.")
            else:
                ok = create_user(username.strip(), password.strip())
                if ok:
                    st.success("Conta criada com sucesso.")
                else:
                    st.error("Usuário já existe.")
    else:
        if st.button("Entrar", use_container_width=True):
            user = login_user(username.strip(), password.strip())
            if user:
                st.session_state.logged = True
                st.session_state.user = username.strip()
                st.session_state.payment_url = ""
                st.session_state.services = []
                st.session_state.last_quote = None

                st.success("Login efetuado com sucesso!")

                # Força tela a atualizar sem experimental_rerun
                st.session_state["refresh"] = not st.session_state.get("refresh", False)

            else:
                st.error("Usuário ou senha incorretos.")


# =====================================================
# PAYWALL / PAGAMENTO
# =====================================================
def render_paywall():
    user = st.session_state.user

    st.markdown(
        f"<div class='hero'><h1>🔒 Acesso Premium</h1><p>Seu acesso está bloqueado.</p></div>",
        unsafe_allow_html=True,
    )

    col1, col2 = st.columns(2)

    with col1:
        codigo = st.text_input("Código de ativação", placeholder="VIP123")
        if st.button("🚀 Ativar plano"):
            if codigo.strip().upper() == "VIP123":
                if ativar_plano(user, dias=30):
                    st.success("Plano ativado!")
                    st.rerun()
            else:
                st.error("Código inválido.")

    with col2:
        if st.button("💳 Comprar acesso premium"):
            try:
                st.session_state.payment_url = criar_pagamento(user)
                st.success("Checkout gerado!")
            except Exception as e:
                st.error(f"Erro ao gerar checkout: {e}")

        if st.session_state.payment_url:
            st.markdown(f"[Abrir checkout]({st.session_state.payment_url})")

    st.stop()


# =====================================================
# APP PREMIUM
# =====================================================
def adicionar_servico():
    if not st.session_state.service_desc.strip():
        st.error("Informe descrição.")
        return
    st.session_state.services.append(
        {"servico": st.session_state.service_desc,
         "quantidade": st.session_state.service_qty,
         "preco_unitario": st.session_state.service_price}
    )
    st.session_state.service_desc = ""
    st.session_state.service_qty = 1
    st.session_state.service_price = 0.0
    st.rerun()


def render_premium_app():
    user = st.session_state.user

    st.markdown(
        f"<div class='hero'><h1>Sistema de Orçamento <span class='gold'>Premium</span></h1></div>",
        unsafe_allow_html=True,
    )

    col_top_1, col_top_2 = st.columns([4, 1])

    with col_top_2:
        st.write(f"Usuário: {user}")
        if st.button("Sair"):
            st.session_state.logged = False
            st.session_state.user = ""
            st.session_state.payment_url = ""
            st.session_state.services = []
            st.session_state.last_quote = None
            st.rerun()

    left, right = st.columns([1.35, 1])

    with left:
        st.text_input("Nome do negócio", key="business_name")
        st.text_input("Cliente", key="client_name")
        st.text_input("WhatsApp", key="whatsapp")
        st.text_input("Descrição do serviço", key="service_desc")
        st.number_input("Quantidade", key="service_qty")
        st.number_input("Preço unitário", key="service_price")
        st.button("➕ Adicionar serviço", on_click=adicionar_servico)

    with right:
        subtotal, total = calcular_total(st.session_state.services,
                                         st.session_state.discount,
                                         st.session_state.extra_fee)

        st.markdown(f"<div class='total-box'>TOTAL FINAL: {format_brl(total)}</div>",
                    unsafe_allow_html=True)

        if st.button("📄 Gerar orçamento"):
            if not st.session_state.business_name.strip():
                st.error("Informe o negócio.")
            elif not st.session_state.client_name.strip():
                st.error("Informe o cliente.")
            elif not st.session_state.whatsapp.strip():
                st.error("Informe o WhatsApp.")
            elif not st.session_state.services:
                st.error("Adicione serviços.")
            else:
                quote_id = save_quote(username=user,
                                       client_name=st.session_state.client_name,
                                       total=total)
                quote = {
                    "quote_id": quote_id,
                    "business_name": st.session_state.business_name,
                    "client_name": st.session_state.client_name,
                    "whatsapp": st.session_state.whatsapp,
                    "services": st.session_state.services,
                    "discount": st.session_state.discount,
                    "extra_fee": st.session_state.extra_fee,
                    "subtotal": subtotal,
                    "total": total,
                    "created_at": datetime.now().isoformat(timespec="seconds"),
                }
                st.session_state.last_quote = quote
                st.success("Orçamento criado.")

        if st.session_state.last_quote:
            pdf_bytes = gerar_pdf_bytes(st.session_state.last_quote)
            pdf_name = f"orcamento_{sanitize_filename(st.session_state.last_quote['client_name'])}.pdf"
            st.download_button("📥 Baixar PDF", data=pdf_bytes,
                               file_name=pdf_name, mime="application/pdf")
            wa_link = gerar_link_whatsapp(st.session_state.last_quote)
            if wa_link:
                st.link_button("📲 Enviar WhatsApp", wa_link)

    st.divider()

    historico = get_quotes(user, limit=10)
    if historico:
        df = pd.DataFrame(historico)
        st.dataframe(df, hide_index=True)
    else:
        st.info("Sem histórico.")


# =====================================================
# MAIN
# =====================================================
aplicar_css()

if not st.session_state.logged:
    render_login()
elif not verificar_acesso(st.session_state.user):
    render_paywall()
else:
    render_premium_app()