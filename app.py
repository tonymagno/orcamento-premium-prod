# app.py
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
from pagamento_mp import criar_pagamento, mostrar_botao_pagamento

# =====================================================
# CONFIG
# =====================================================
st.set_page_config(
    page_title="Sistema de Orçamento Premium",
    page_icon="💼",
    layout="wide",
)

init_db()

# =====================================================
# STATE
# =====================================================
def init_state():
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

# =====================================================
# HELPERS
# =====================================================
def format_brl(value: float) -> str:
    try:
        return f"R$ {float(value):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    except:
        return "R$ 0,00"

def sanitize_whatsapp(value: str) -> str:
    return re.sub(r"\D", "", value or "")

def sanitize_filename(value: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9_-]+", "_", (value or "").strip())
    return value.strip("_") or "orcamento"

def calcular_total(services: list, desconto: float, taxa_extra: float):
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
                            rightMargin=18*mm, leftMargin=18*mm,
                            topMargin=18*mm, bottomMargin=18*mm)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("TitlePremium", parent=styles["Title"],
                                 fontName="Helvetica-Bold", fontSize=20,
                                 leading=24, textColor=colors.HexColor("#111827"),
                                 spaceAfter=8)
    subtitle_style = ParagraphStyle("SubtitlePremium", parent=styles["BodyText"],
                                    fontName="Helvetica", fontSize=10,
                                    leading=14, textColor=colors.HexColor("#374151"),
                                    spaceAfter=6)
    normal_style = ParagraphStyle("NormalPremium", parent=styles["BodyText"],
                                  fontName="Helvetica", fontSize=9,
                                  leading=12, textColor=colors.HexColor("#111827"))

    story = []
    story.append(Paragraph("ORÇAMENTO PREMIUM", title_style))
    story.append(Paragraph("Documento gerado automaticamente pelo sistema.", subtitle_style))
    story.append(Spacer(1, 6))
    story.append(Paragraph(f"<b>Negócio:</b> {escape(quote['business_name'])}", normal_style))
    story.append(Paragraph(f"<b>Cliente:</b> {escape(quote['client_name'])}", normal_style))
    story.append(Paragraph(f"<b>WhatsApp:</b> {escape(quote['whatsapp'])}", normal_style))
    story.append(Paragraph(f"<b>Data:</b> {escape(quote['created_at'])}", normal_style))
    story.append(Spacer(1, 10))

    table_data = [[Paragraph("<b>Serviço</b>", normal_style),
                   Paragraph("<b>Qtd</b>", normal_style),
                   Paragraph("<b>Preço unit.</b>", normal_style),
                   Paragraph("<b>Total</b>", normal_style)]]
    for item in quote["services"]:
        total_item = float(item["quantidade"]) * float(item["preco_unitario"])
        table_data.append([Paragraph(escape(str(item["servico"])), normal_style),
                           Paragraph(str(item["quantidade"]), normal_style),
                           Paragraph(format_brl(item["preco_unitario"]), normal_style),
                           Paragraph(format_brl(total_item), normal_style)])
    table = Table(table_data, colWidths=[82*mm, 18*mm, 36*mm, 34*mm], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#111827")),
        ("TEXTCOLOR", (0,0), (-1,0), colors.white),
        ("GRID", (0,0), (-1,-1), 0.5, colors.HexColor("#D1D5DB")),
        ("BACKGROUND", (0,1), (-1,-1), colors.white),
        ("VALIGN", (0,0), (-1,-1), "TOP"),
        ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
        ("FONTNAME", (0,1), (-1,-1), "Helvetica"),
        ("FONTSIZE", (0,0), (-1,-1), 9),
        ("LEADING", (0,0), (-1,-1), 11),
        ("BOTTOMPADDING", (0,0), (-1,0), 8),
        ("TOPPADDING", (0,0), (-1,0), 8),
    ]))
    story.append(table)
    story.append(Spacer(1, 12))
    resumo = [["Subtotal", format_brl(quote["subtotal"])],
              ["Desconto", format_brl(quote["discount"])],
              ["Taxa extra", format_brl(quote["extra_fee"])],
              ["TOTAL FINAL", format_brl(quote["total"])]]
    resumo_table = Table(resumo, colWidths=[45*mm, 40*mm])
    resumo_table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-2), colors.HexColor("#F9FAFB")),
        ("BACKGROUND", (0,-1), (-1,-1), colors.HexColor("#111827")),
        ("TEXTCOLOR", (0,-1), (-1,-1), colors.white),
        ("GRID", (0,0), (-1,-1), 0.5, colors.HexColor("#D1D5DB")),
        ("FONTNAME", (0,-1), (-1,-1), "Helvetica-Bold"),
        ("FONTNAME", (0,0), (-1,-1), "Helvetica"),
        ("ALIGN", (1,0), (1,-1), "RIGHT"),
        ("TOPPADDING", (0,0), (-1,-1), 8),
        ("BOTTOMPADDING", (0,0), (-1,-1), 8),
    ]))
    story.append(resumo_table)
    story.append(Spacer(1,12))
    story.append(Paragraph("Obrigado pela preferência. Este orçamento foi gerado no Sistema de Orçamento Premium.", subtitle_style))
    doc.build(story)
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes

# =====================================================
# LOGIN E PAYWALL
# =====================================================
def render_login():
    st.title("Sistema de Orçamento Premium")
    st.subheader("Área de acesso")
    st.session_state.auth_mode = st.radio("Acesso", ["Entrar", "Cadastrar"], horizontal=True)

    username = st.text_input("Usuário", key="login_username")
    password = st.text_input("Senha", type="password", key="login_password")

    if st.session_state.auth_mode == "Cadastrar":
        if st.button("Criar conta"):
            if username.strip() and password.strip():
                if create_user(username.strip(), password.strip()):
                    st.success("Conta criada com sucesso.")
                else:
                    st.error("Usuário já existe ou houve erro.")
            else:
                st.error("Preencha usuário e senha.")
    else:
        if st.button("Entrar"):
            user = login_user(username.strip(), password.strip())
            if user:
                st.session_state.logged = True
                st.session_state.user = username.strip()
                st.success("Login efetuado com sucesso!")
            else:
                st.error("Usuário ou senha incorretos.")
    st.stop()

# =====================================================
# PAYWALL
# =====================================================
def render_paywall():
    user = st.session_state.user
    access_ok = verificar_acesso(user)

    st.subheader("🔒 Acesso Premium")
    st.write("Seu acesso está bloqueado." if not access_ok else "Plano ativo!")

    st.text_input("Código de ativação", placeholder="Ex: VIP123", key="activation_code")
    col1, col2 = st.columns(2)
    with col1:
        if st.button("🚀 Ativar plano"):
            codigo = st.session_state.activation_code.strip().upper()
            if codigo == "VIP123":
                ativar_plano(user, dias=30)
                st.success("Plano ativado!")
            else:
                st.error("Código inválido.")
    with col2:
        mostrar_botao_pagamento(user)

    st.stop()

# =====================================================
# FLUXO PREMIUM
# =====================================================
def render_premium_app():
    user = st.session_state.user
    st.header(f"Bem-vindo {user}!")
    st.subheader("Gerencie seus orçamentos aqui.")

    # Adicionar serviços, gerar PDF e WhatsApp
    # (mesmo código de antes para formulário, cálculo e download)