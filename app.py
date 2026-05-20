import os
import re
from datetime import datetime, timedelta
from io import BytesIO
from urllib.parse import quote as url_quote
from xml.sax.saxutils import escape

import pandas as pd
import streamlit as st
from reportlab.graphics import renderPDF
from reportlab.graphics.barcode import qr
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader

from billing import (
    ativar_plano,
    expirar_plano,
    verificar_acesso,
    usuario_eh_admin,
    pode_criar_orcamento,
)
from db import (
    create_user,
    get_admin_summary,
    get_quotes,
    get_user,
    init_db,
    list_admin_activities,
    list_payments,
    list_users,
    login_user,
    log_admin_activity,
    save_quote,
)
from pagamento_mp import mostrar_botao_pagamento

# =====================================================
# CONFIG
# =====================================================

st.set_page_config(
    page_title="Sistema de Orçamento Premium",
    page_icon="💼",
    layout="wide",
)

APP_URL = os.getenv("APP_URL", "https://orcamento-premium-prod.onrender.com").strip()
LOGO_PATH = os.getenv("LOGO_PATH", "").strip()
QUOTE_VALIDITY_DAYS = int(os.getenv("QUOTE_VALIDITY_DAYS", "7"))

init_db()

# =====================================================
# STATE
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
        "quote_notes": "",
        "clear_service_form": False,
    }

    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _read_query_user() -> str:
    try:
        value = st.query_params.get("user")
        if isinstance(value, (list, tuple)):
            return str(value[0]).strip() if value else ""
        return str(value).strip() if value else ""
    except Exception:
        return ""


def _set_query_user(username: str) -> None:
    try:
        st.query_params["user"] = username
    except Exception:
        pass


def _clear_query_user() -> None:
    try:
        if "user" in st.query_params:
            del st.query_params["user"]
    except Exception:
        pass


init_state()

query_user = _read_query_user()
if query_user and not st.session_state.logged:
    user_row = get_user(query_user)
    if user_row:
        st.session_state.logged = True
        st.session_state.user = query_user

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
    value = value.strip("_")
    return value or "orcamento"


def calcular_total(services: list[dict], desconto: float, taxa_extra: float) -> tuple[float, float]:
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


def generate_pdf(quote_data):
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4

    def brl(value):
        try:
            return f"R$ {float(value):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        except Exception:
            return "R$ 0,00"

    def safe_str(value):
        return "" if value is None else str(value)

    def wrap_text(text, font_name, font_size, max_width):
        words = safe_str(text).split()
        if not words:
            return [""]
        lines = []
        current = words[0]
        for word in words[1:]:
            test = f"{current} {word}"
            if stringWidth(test, font_name, font_size) <= max_width:
                current = test
            else:
                lines.append(current)
                current = word
        lines.append(current)
        return lines

    def draw_wrapped_text(text, x, y, max_width, font_name="Helvetica", font_size=10, leading=13, color=colors.white):
        c.setFont(font_name, font_size)
        c.setFillColor(color)
        lines = wrap_text(text, font_name, font_size, max_width)
        for line in lines:
            c.drawString(x, y, line)
            y -= leading
        return y

    def draw_page_bg():
        c.setFillColor(colors.HexColor("#070B16"))
        c.rect(0, 0, width, height, fill=1, stroke=0)

    def add_page_footer():
        c.setStrokeColor(colors.HexColor("#263247"))
        c.setLineWidth(0.6)
        c.line(18 * mm, 16 * mm, width - 18 * mm, 16 * mm)

        c.setFont("Helvetica", 8)
        c.setFillColor(colors.HexColor("#94A3B8"))
        c.drawString(18 * mm, 11 * mm, "Gerado automaticamente pelo Sistema de Orçamento Premium.")

        now_text = datetime.now().strftime("%d/%m/%Y %H:%M")
        c.drawRightString(width - 18 * mm, 11 * mm, f"Emitido em {now_text}")

    def draw_logo():
        logo_path = safe_str(quote_data.get("logo_path", "")).strip()
        x = 18 * mm
        y = height - 76

        if logo_path and os.path.exists(logo_path):
            try:
                img = ImageReader(logo_path)
                c.drawImage(
                    img,
                    x,
                    y,
                    width=34 * mm,
                    height=18 * mm,
                    mask="auto",
                    preserveAspectRatio=True,
                    anchor="sw",
                )
                return
            except Exception:
                pass

        c.setFillColor(colors.HexColor("#F5D06D"))
        c.circle(x + 10, y + 9, 9, fill=1, stroke=0)
        c.setFillColor(colors.HexColor("#0B1020"))
        c.setFont("Helvetica-Bold", 10)
        c.drawCentredString(x + 10, y + 6, "SP")

    def draw_header():
        draw_page_bg()

        c.setFillColor(colors.HexColor("#0E1528"))
        c.roundRect(14 * mm, height - 104, width - 28 * mm, 96, 18, fill=1, stroke=0)

        c.setStrokeColor(colors.HexColor("#F5D06D"))
        c.setLineWidth(1.2)
        c.line(18 * mm, height - 107, width - 18 * mm, height - 107)

        draw_logo()

        c.setFillColor(colors.HexColor("#F5D06D"))
        c.setFont("Helvetica-Bold", 22)
        c.drawString(18 * mm, height - 62, "ORÇAMENTO PREMIUM")

        c.setFont("Helvetica", 10)
        c.setFillColor(colors.HexColor("#D1D5DB"))
        c.drawString(18 * mm, height - 78, "Proposta profissional gerada automaticamente pelo SaaS")

        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.white)
        c.drawRightString(width - 18 * mm, height - 56, safe_str(quote_data.get("business_name", "Seu Negócio")))

        c.setFont("Helvetica", 9)
        c.setFillColor(colors.HexColor("#CBD5E1"))
        c.drawRightString(width - 18 * mm, height - 70, f"Cliente: {safe_str(quote_data.get('client_name', ''))}")
        c.drawRightString(width - 18 * mm, height - 84, f"WhatsApp: {safe_str(quote_data.get('whatsapp', ''))}")

    def draw_meta_cards(y):
        card_w = (width - (18 * mm * 2) - 10) / 2
        card_h = 62

        x1 = 18 * mm
        c.setFillColor(colors.HexColor("#10192C"))
        c.setStrokeColor(colors.HexColor("#2D3A52"))
        c.roundRect(x1, y - card_h, card_w, card_h, 12, fill=1, stroke=1)

        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawString(x1 + 12, y - 18, "Dados do cliente")

        c.setFont("Helvetica", 9)
        c.setFillColor(colors.white)
        c.drawString(x1 + 12, y - 34, f"Nome: {safe_str(quote_data.get('client_name', ''))}")
        c.drawString(x1 + 12, y - 48, f"Contato: {safe_str(quote_data.get('whatsapp', ''))}")

        x2 = x1 + card_w + 10
        c.setFillColor(colors.HexColor("#10192C"))
        c.setStrokeColor(colors.HexColor("#2D3A52"))
        c.roundRect(x2, y - card_h, card_w, card_h, 12, fill=1, stroke=1)

        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawString(x2 + 12, y - 18, "Dados do orçamento")

        c.setFont("Helvetica", 9)
        c.setFillColor(colors.white)
        c.drawString(x2 + 12, y - 34, f"Data: {datetime.now().strftime('%d/%m/%Y')}")
        c.drawString(x2 + 12, y - 48, "Status: Aguardando aprovação")

        return y - card_h - 16

    def draw_validity_box(y):
        valid_until = safe_str(quote_data.get("valid_until", "")).strip()
        if not valid_until:
            valid_until = (datetime.now() + timedelta(days=QUOTE_VALIDITY_DAYS)).strftime("%d/%m/%Y")

        box_h = 42
        c.setFillColor(colors.HexColor("#0F172A"))
        c.setStrokeColor(colors.HexColor("#F5D06D"))
        c.roundRect(18 * mm, y - box_h, width - 36 * mm, box_h, 10, fill=1, stroke=1)

        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawString(30, y - 16, "Validade do orçamento")

        c.setFont("Helvetica", 9)
        c.setFillColor(colors.white)
        c.drawString(30, y - 30, f"Válido até: {valid_until}")

        return y - box_h - 14

    def draw_table_header(y):
        c.setFillColor(colors.HexColor("#10192C"))
        c.setStrokeColor(colors.HexColor("#2D3A52"))
        c.roundRect(18 * mm, y - 24, width - 36 * mm, 24, 8, fill=1, stroke=1)

        c.setFont("Helvetica-Bold", 9)
        c.setFillColor(colors.white)
        c.drawString(24, y - 15, "SERVIÇO")
        c.drawString(width - 230, y - 15, "QTD")
        c.drawString(width - 185, y - 15, "UNITÁRIO")
        c.drawString(width - 110, y - 15, "TOTAL")

        return y - 30

    def draw_service_row(y, item, row_h=22, alt=False):
        servico = safe_str(item.get("servico", ""))
        quantidade = int(item.get("quantidade", 1) or 1)
        preco_unitario = float(item.get("preco_unitario", 0.0) or 0.0)
        total_item = float(item.get("total_item", quantidade * preco_unitario) or (quantidade * preco_unitario))

        bg = colors.HexColor("#0B1324") if not alt else colors.HexColor("#10192C")
        c.setFillColor(bg)
        c.setStrokeColor(colors.HexColor("#24344A"))
        c.roundRect(18 * mm, y - row_h, width - 36 * mm, row_h, 6, fill=1, stroke=1)

        c.setFont("Helvetica", 9)
        c.setFillColor(colors.white)

        max_servico_w = width - 36 * mm - 180
        lines = wrap_text(servico, "Helvetica", 9, max_servico_w)
        text_y = y - 13

        for line in lines[:2]:
            c.drawString(24, text_y, line)
            text_y -= 10

        c.setFillColor(colors.HexColor("#E5E7EB"))
        c.drawString(width - 230, y - 13, str(quantidade))
        c.drawRightString(width - 120, y - 13, brl(preco_unitario))
        c.drawRightString(width - 32, y - 13, brl(total_item))

        return y - row_h - 6

    def draw_summary_box(y):
        subtotal = float(quote_data.get("subtotal", 0.0) or 0.0)
        discount = float(quote_data.get("discount", 0.0) or 0.0)
        extra_fee = float(quote_data.get("extra_fee", 0.0) or 0.0)
        total = float(quote_data.get("total", subtotal - discount + extra_fee) or (subtotal - discount + extra_fee))

        box_h = 92
        c.setFillColor(colors.HexColor("#10192C"))
        c.setStrokeColor(colors.HexColor("#F5D06D"))
        c.roundRect(18 * mm, y - box_h, width - 36 * mm, box_h, 12, fill=1, stroke=1)

        left_x = 18 * mm + 12
        right_x = width - 18 * mm - 12

        c.setFont("Helvetica", 10)
        c.setFillColor(colors.HexColor("#CBD5E1"))
        c.drawString(left_x, y - 18, "Subtotal")
        c.drawRightString(right_x, y - 18, brl(subtotal))

        c.drawString(left_x, y - 34, "Desconto")
        c.drawRightString(right_x, y - 34, brl(discount))

        c.drawString(left_x, y - 50, "Taxa extra")
        c.drawRightString(right_x, y - 50, brl(extra_fee))

        c.setStrokeColor(colors.HexColor("#24344A"))
        c.line(18 * mm + 10, y - 60, width - 18 * mm - 10, y - 60)

        c.setFont("Helvetica-Bold", 13)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawString(left_x, y - 78, "TOTAL FINAL")
        c.drawRightString(right_x, y - 78, brl(total))

        return y - box_h - 16

    def draw_qr_and_approval(y):
        approve_url = safe_str(quote_data.get("approve_url", "")).strip()
        if not approve_url:
            approve_url = safe_str(quote_data.get("share_url", "")).strip()
        if not approve_url:
            approve_url = APP_URL

        box_h = 110
        c.setFillColor(colors.HexColor("#0F172A"))
        c.setStrokeColor(colors.HexColor("#2D3A52"))
        c.roundRect(18 * mm, y - box_h, width - 36 * mm, box_h, 12, fill=1, stroke=1)

        qr_widget = qr.QrCodeWidget(approve_url)
        bounds = qr_widget.getBounds()
        qrw = bounds[2] - bounds[0]
        qrh = bounds[3] - bounds[1]
        d = Drawing(42, 42, transform=[42.0 / qrw, 0, 0, 42.0 / qrh, 0, 0])
        d.add(qr_widget)
        renderPDF.draw(d, c, 28, y - 88)

        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawString(78, y - 24, "Aprovar orçamento")

        c.setFont("Helvetica", 9)
        c.setFillColor(colors.white)
        msg = "Leia o QR Code ou use o link abaixo para aprovar rapidamente este orçamento."
        draw_wrapped_text(msg, 78, y - 40, width - 120, font_size=9, leading=11, color=colors.white)

        c.setFont("Helvetica", 8)
        c.setFillColor(colors.HexColor("#93C5FD"))
        c.drawString(78, y - 64, approve_url[:92])

        btn_x = width - 18 * mm - 118
        btn_y = y - 86
        btn_w = 110
        btn_h = 26

        c.setFillColor(colors.HexColor("#F5D06D"))
        c.roundRect(btn_x, btn_y, btn_w, btn_h, 8, fill=1, stroke=0)

        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.HexColor("#0B1020"))
        c.drawCentredString(btn_x + btn_w / 2, btn_y + 8, "APROVAR ORÇAMENTO")

        c.linkURL(approve_url, (btn_x, btn_y, btn_x + btn_w, btn_y + btn_h), relative=0)

        return y - box_h - 16

    def draw_notes(y):
        note_h = 56
        c.setFillColor(colors.HexColor("#0B1220"))
        c.setStrokeColor(colors.HexColor("#2D3A52"))
        c.roundRect(18 * mm, y - note_h, width - 36 * mm, note_h, 10, fill=1, stroke=1)

        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawString(30, y - 16, "Observações")

        c.setFont("Helvetica", 9)
        c.setFillColor(colors.white)
        obs = safe_str(quote_data.get("notes", ""))
        if not obs.strip():
            obs = "Este orçamento foi gerado automaticamente e pode ser revisado antes da aprovação final."
        draw_wrapped_text(obs, 30, y - 30, width - 60, font_size=9, leading=11, color=colors.white)

        return y - note_h - 10

    draw_header()
    y = height - 122

    y = draw_meta_cards(y)
    y = draw_validity_box(y)
    y = draw_table_header(y)

    services = quote_data.get("services", []) or []
    if not services:
        services = [{"servico": "Nenhum serviço informado", "quantidade": 0, "preco_unitario": 0.0, "total_item": 0.0}]

    alt = False
    for item in services:
        quantidade = int(item.get("quantidade", 1) or 1)
        preco_unitario = float(item.get("preco_unitario", 0.0) or 0.0)
        total_item = float(item.get("total_item", quantidade * preco_unitario) or (quantidade * preco_unitario))

        row_item = {
            "servico": item.get("servico", ""),
            "quantidade": quantidade,
            "preco_unitario": preco_unitario,
            "total_item": total_item,
        }

        if y < 200:
            add_page_footer()
            c.showPage()
            draw_header()
            y = height - 122
            y = draw_table_header(y)

        y = draw_service_row(y, row_item, alt=alt)
        alt = not alt

    if y < 210:
        add_page_footer()
        c.showPage()
        draw_header()
        y = height - 122

    y = draw_summary_box(y)

    if y < 150:
        add_page_footer()
        c.showPage()
        draw_header()
        y = height - 122

    y = draw_qr_and_approval(y)

    if y < 120:
        add_page_footer()
        c.showPage()
        draw_header()
        y = height - 122

    y = draw_notes(y)

    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(18 * mm, 58, "Assinatura do responsável:")
    c.setStrokeColor(colors.HexColor("#F5D06D"))
    c.line(18 * mm, 52, 85 * mm, 52)

    c.setFont("Helvetica", 9)
    c.setFillColor(colors.HexColor("#D1D5DB"))
    c.drawString(18 * mm, 40, "Nome: _______________________________")
    c.drawString(18 * mm, 28, "Data: ____ / ____ / ______")

    c.setFont("Helvetica-Oblique", 8)
    c.setFillColor(colors.HexColor("#94A3B8"))
    c.drawRightString(width - 18 * mm, 28, "SaaS Orçamento Premium")

    add_page_footer()

    c.save()
    buffer.seek(0)
    return buffer


def get_plan_label(user_row: dict | None) -> str:
    if not user_row:
        return "Sem plano"

    username = str(user_row.get("username") or "").strip()
    role = str(user_row.get("role") or "").strip().lower()
    premium = int(user_row.get("premium") or 0)
    plan_name = str(user_row.get("plan_name") or "teste").strip()
    plan_expires = user_row.get("plan_expires")

    if role == "admin" or usuario_eh_admin(username):
        return "Administrador"

    if premium != 1:
        return "Sem acesso"

    if plan_expires:
        return f"{plan_name.title()} até {plan_expires}"

    return plan_name.title()


def render_plan_preview() -> None:
    st.markdown("### Planos disponíveis")

    c1, c2, c3 = st.columns(3)

    with c1:
        st.markdown(
            """
            <div style="padding:1rem;border-radius:16px;background:rgba(17,24,39,.92);border:1px solid rgba(255,255,255,.08);color:white;height:100%;">
                <h4 style="margin-top:0;">Teste</h4>
                <p style="color:#cbd5e1;margin-bottom:.4rem;">7 dias ou 3 orçamentos</p>
                <p style="color:#cbd5e1;margin:0;">Ideal para validar o app antes da assinatura.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with c2:
        st.markdown(
            """
            <div style="padding:1rem;border-radius:16px;background:rgba(17,24,39,.92);border:1px solid rgba(255,255,255,.08);color:white;height:100%;">
                <h4 style="margin-top:0;">Mensal</h4>
                <p style="color:#cbd5e1;margin-bottom:.4rem;">Uso contínuo com controle mensal</p>
                <p style="color:#cbd5e1;margin:0;">Perfeito para quem trabalha todos os dias com orçamentos.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with c3:
        st.markdown(
            """
            <div style="padding:1rem;border-radius:16px;background:rgba(17,24,39,.92);border:1px solid rgba(255,255,255,.08);color:white;height:100%;">
                <h4 style="margin-top:0;">Premium</h4>
                <p style="color:#cbd5e1;margin-bottom:.4rem;">Para alto volume</p>
                <p style="color:#cbd5e1;margin:0;">Mais liberdade, mais previsibilidade e experiência completa.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )


# =====================================================
# LOGIN
# =====================================================

def render_login() -> None:
    st.markdown(
        """
        <div style="padding:2rem;background:#111827;border-radius:18px;color:white;margin-bottom:1.25rem;">
            <h1 style="margin:0;">Sistema de Orçamento <span style="color:#f6d365;">Premium</span></h1>
            <p style="margin-top:.5rem;color:#cbd5e1;">Entre para criar orçamentos, gerar PDF e enviar via WhatsApp.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    auth_mode = st.radio(
        "Acesso",
        ["Entrar", "Cadastrar"],
        horizontal=True,
        key="auth_mode_radio",
    )

    username = st.text_input("Usuário", placeholder="Digite seu usuário", key="login_username")
    password = st.text_input("Senha", type="password", placeholder="Digite sua senha", key="login_password")

    col1, col2 = st.columns(2)

    with col1:
        if auth_mode == "Cadastrar":
            if st.button("Criar conta", use_container_width=True):
                if not username.strip() or not password.strip():
                    st.error("Preencha usuário e senha.")
                else:
                    ok = create_user(username.strip(), password.strip())
                    if ok:
                        st.success("Conta criada com sucesso.")
                    else:
                        st.error("Usuário já existe ou houve erro.")
        else:
            if st.button("Entrar", use_container_width=True):
                user = login_user(username.strip(), password.strip())
                if user:
                    st.session_state.logged = True
                    st.session_state.user = username.strip()
                    st.session_state.services = []
                    st.session_state.last_quote = None
                    st.session_state.payment_url = ""
                    _set_query_user(username.strip())
                    st.rerun()
                else:
                    st.error("Usuário ou senha incorretos.")

    with col2:
        st.markdown(
            """
            <div style="padding:1rem;background:rgba(17,24,39,.8);border-radius:14px;border:1px solid rgba(255,255,255,.08);color:#cbd5e1;">
                <b>Dica:</b> crie uma conta de teste para validar o fluxo e depois use o usuário premium.
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.stop()


# =====================================================
# PAYWALL
# =====================================================

def render_paywall() -> None:
    user = st.session_state.user
    access_ok = verificar_acesso(user)
    user_row = get_user(user) or {}
    plan_name = str(user_row.get("plan_name") or "teste").lower()

    st.markdown(
        """
        <div style="padding:2rem;background:#0b1220;border-radius:22px;color:white;margin-bottom:1rem;">
            <h1 style="margin:0;">🔒 Acesso Premium</h1>
            <p style="margin-top:.75rem;color:#cbd5e1;">Seu acesso está bloqueado. Ative sua assinatura para continuar.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    render_plan_preview()

    st.markdown(
        f"""
        <div style="padding:1rem;background:rgba(17,24,39,.8);border-radius:14px;border:1px solid rgba(255,255,255,.08);color:white;margin-top:1rem;">
            <b>Usuário atual:</b> {escape(user)}<br/>
            <b>Status:</b> {"Plano ativo" if access_ok else "Plano expirado ou não ativado"}<br/>
            <b>Plano:</b> {escape(str(user_row.get("plan_name") or "teste")).title()}<br/>
            <b>Limite mensal:</b> {int(user_row.get("monthly_limit") or 0)}
        </div>
        """,
        unsafe_allow_html=True,
    )

    c1, c2 = st.columns([1, 1])

    with c1:
        st.markdown(
            """
            <div style="padding:1rem;border-radius:16px;background:rgba(17,24,39,.86);border:1px solid rgba(255,255,255,.08);color:white;margin-top:1rem;">
                <h4 style="margin-top:0;">Já possui um código?</h4>
                <p style="color:#cbd5e1;">Digite o código de ativação para liberar seu plano imediatamente.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        codigo = st.text_input(
            "Código de ativação",
            placeholder="Ex: VIP123",
            key="activation_code",
        )

        if st.button("🚀 Ativar plano", use_container_width=True):
            if codigo.strip().upper() == "VIP123":
                if ativar_plano(user, dias=30, monthly_limit=30, plan_name="mensal"):
                    st.success("Plano ativado com sucesso.")
                    st.rerun()
                else:
                    st.error("Não foi possível ativar o plano para este usuário.")
            else:
                st.error("Código inválido.")

    with c2:
        st.markdown(
            """
            <div style="padding:1rem;border-radius:16px;background:rgba(17,24,39,.86);border:1px solid rgba(255,255,255,.08);color:white;margin-top:1rem;">
                <h4 style="margin-top:0;">Comprar agora</h4>
                <p style="color:#cbd5e1;">Pagamento rápido para liberar acesso premium.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        mostrar_botao_pagamento(user)

    if plan_name == "teste" and not usuario_eh_admin(user):
        st.markdown(
            """
            <div style="padding:1rem;border-radius:16px;background:rgba(59,130,246,.12);border:1px solid rgba(59,130,246,.25);color:white;margin-top:1rem;">
                Seu plano de teste já está liberado. Quando quiser ampliar os limites, use a opção de compra acima.
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.stop()


# =====================================================
# APP PREMIUM
# =====================================================

def solicitar_limpeza_formulario_servico() -> None:
    st.session_state["clear_service_form"] = True


def adicionar_servico() -> bool:
    if not st.session_state.service_desc.strip():
        st.error("Informe a descrição do serviço.")
        return False

    st.session_state.services.append(
        {
            "servico": st.session_state.service_desc.strip(),
            "quantidade": int(st.session_state.service_qty),
            "preco_unitario": float(st.session_state.service_price),
        }
    )

    solicitar_limpeza_formulario_servico()
    return True


def render_admin_panel() -> None:
    summary = get_admin_summary()
    users_raw = list_users(500)
    payments_raw = list_payments(200)

    users_df = pd.DataFrame(users_raw)
    payments_df = pd.DataFrame(payments_raw)

    st.subheader("Painel administrativo")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Usuários", summary["total_users"])
    c2.metric("Premium ativos", summary["premium_users"])
    c3.metric("Pagamentos aprovados", summary["approved_payments"])
    c4.metric("Orçamentos gerados", summary["total_quotes"])

    st.markdown("### Planos")

    plan_counts = summary.get("plan_counts", {}) or {}
    if plan_counts:
        plan_items = sorted(plan_counts.items(), key=lambda item: (-int(item[1]), str(item[0]).lower()))
        cols = st.columns(min(len(plan_items), 4))
        for idx, (plan_name, count) in enumerate(plan_items):
            with cols[idx % len(cols)]:
                st.metric(plan_name.title(), int(count))
    else:
        st.info("Nenhum plano encontrado.")

    st.divider()
    st.markdown("### Filtros")

    filter_cols = st.columns([2, 1, 1, 1])
    search_term = filter_cols[0].text_input("Buscar usuário", placeholder="Digite parte do nome")
    status_filter = filter_cols[1].selectbox(
        "Status",
        ["Todos", "Admin", "Premium ativos", "Sem acesso", "Expirando em 7 dias", "Teste"],
    )

    available_plans = ["Todos"]
    if not users_df.empty and "plan_name" in users_df.columns:
        available_plans.extend(sorted({str(x).lower() for x in users_df["plan_name"].fillna("") if str(x).strip()}))
    plan_filter = filter_cols[2].selectbox("Plano", available_plans)

    sort_filter = filter_cols[3].selectbox(
        "Ordenar por",
        ["Mais recentes", "Expira mais perto", "Nome (A-Z)"],
    )

    if users_df.empty:
        st.warning("Nenhum usuário encontrado.")
        return

    df = users_df.copy()

    for col in ["username", "role", "plan_name", "plan_expires", "last_payment_id", "quotes_month_key"]:
        if col not in df.columns:
            df[col] = ""

    for col in ["premium", "monthly_limit", "quotes_used_month"]:
        if col not in df.columns:
            df[col] = 0

    for col in ["created_at", "updated_at"]:
        if col not in df.columns:
            df[col] = ""

    df["username"] = df["username"].fillna("").astype(str)
    df["role"] = df["role"].fillna("user").astype(str).str.lower()
    df["plan_name"] = df["plan_name"].fillna("teste").astype(str).str.lower()
    df["plan_expires"] = df["plan_expires"].fillna("").astype(str)
    df["premium"] = pd.to_numeric(df["premium"], errors="coerce").fillna(0).astype(int)
    df["monthly_limit"] = pd.to_numeric(df["monthly_limit"], errors="coerce").fillna(0).astype(int)
    df["quotes_used_month"] = pd.to_numeric(df["quotes_used_month"], errors="coerce").fillna(0).astype(int)
    df["created_at"] = df["created_at"].fillna("").astype(str)
    df["updated_at"] = df["updated_at"].fillna("").astype(str)

    now = datetime.now()
    soon_limit = now + timedelta(days=7)
    df["plan_expires_dt"] = pd.to_datetime(df["plan_expires"], errors="coerce")
    df["is_admin"] = df["role"].eq("admin")
    df["is_premium_active"] = (df["premium"] == 1) & (df["plan_expires_dt"].notna()) & (df["plan_expires_dt"] > now)
    df["is_expiring_soon"] = df["is_premium_active"] & (df["plan_expires_dt"] <= soon_limit)

    if search_term.strip():
        term = search_term.strip().lower()
        df = df[df["username"].str.lower().str.contains(term, na=False)]

    if plan_filter != "Todos":
        df = df[df["plan_name"] == plan_filter.lower()]

    if status_filter == "Admin":
        df = df[df["is_admin"]]
    elif status_filter == "Premium ativos":
        df = df[df["is_premium_active"]]
    elif status_filter == "Sem acesso":
        df = df[~df["is_admin"] & ~df["is_premium_active"]]
    elif status_filter == "Expirando em 7 dias":
        df = df[df["is_expiring_soon"]]
    elif status_filter == "Teste":
        df = df[df["plan_name"] == "teste"]

    if sort_filter == "Mais recentes":
        df = df.sort_values(by=["created_at", "username"], ascending=[False, True], na_position="last")
    elif sort_filter == "Expira mais perto":
        df = df.sort_values(by=["plan_expires_dt", "username"], ascending=[True, True], na_position="last")
    else:
        df = df.sort_values(by=["username"], ascending=[True])

    st.markdown("### Usuários")
    show_cols = [
        "username",
        "role",
        "premium",
        "plan_name",
        "plan_expires",
        "monthly_limit",
        "quotes_used_month",
        "quotes_month_key",
        "last_payment_id",
        "created_at",
        "updated_at",
    ]
    display_df = df[show_cols].copy()
    st.dataframe(display_df, use_container_width=True, hide_index=True)

    st.divider()
    st.markdown("### Ações manuais")

    user_options = df["username"].tolist()
    if user_options:
        selected_user = st.selectbox("Selecionar usuário", user_options)

        old_row = get_user(selected_user) or {}
        action_cols = st.columns(3)

        with action_cols[0]:
            if st.button("Ativar mensal 30 dias", use_container_width=True):
                if ativar_plano(selected_user, dias=30, monthly_limit=30, plan_name="mensal"):
                    log_admin_activity(
                        st.session_state.user,
                        "ativar_plano_mensal",
                        selected_user,
                        f"old_plan={old_row.get('plan_name')} old_limit={old_row.get('monthly_limit')} -> new_plan=mensal limit=30",
                    )
                    st.success(f"Plano mensal ativado para {selected_user}.")
                    st.rerun()
                else:
                    st.error("Não foi possível ativar o plano.")

        with action_cols[1]:
            if st.button("Ativar premium", use_container_width=True):
                if ativar_plano(selected_user, dias=3650, monthly_limit=999999, plan_name="premium"):
                    log_admin_activity(
                        st.session_state.user,
                        "ativar_plano_premium",
                        selected_user,
                        f"old_plan={old_row.get('plan_name')} old_limit={old_row.get('monthly_limit')} -> new_plan=premium limit=999999",
                    )
                    st.success(f"Plano premium ativado para {selected_user}.")
                    st.rerun()
                else:
                    st.error("Não foi possível ativar o premium.")

        with action_cols[2]:
            if st.button("Expirar acesso", use_container_width=True):
                if expirar_plano(selected_user):
                    log_admin_activity(
                        st.session_state.user,
                        "expirar_acesso",
                        selected_user,
                        f"old_plan={old_row.get('plan_name')} old_expires={old_row.get('plan_expires')}",
                    )
                    st.success(f"Acesso expirado para {selected_user}.")
                    st.rerun()
                else:
                    st.error("Não foi possível expirar o acesso.")
    else:
        st.info("Nenhum usuário disponível para ações.")

    st.divider()
    st.markdown("### Pagamentos recentes")
    if not payments_df.empty:
        pay_cols = [c for c in ["username", "plan_name", "payment_id", "status", "amount", "created_at"] if c in payments_df.columns]
        st.dataframe(payments_df[pay_cols], use_container_width=True, hide_index=True)
    else:
        st.info("Nenhum pagamento registrado.")

    st.markdown("### Usuários com assinatura vencendo")
    if summary.get("expiring_soon"):
        st.dataframe(pd.DataFrame(summary["expiring_soon"]), use_container_width=True, hide_index=True)
    else:
        st.info("Nenhuma assinatura vencendo nos próximos 7 dias.")

    st.divider()
    st.markdown("### Histórico de atividades do administrador")
    activities = list_admin_activities(200)
    if activities:
        act_df = pd.DataFrame(activities)
        st.dataframe(act_df, use_container_width=True, hide_index=True)
    else:
        st.info("Nenhuma atividade administrativa registrada ainda.")


def render_upgrade_banner(user: str, user_row: dict) -> None:
    role = str(user_row.get("role") or "").strip().lower()
    plan_name = str(user_row.get("plan_name") or "teste").strip().lower()
    premium = int(user_row.get("premium") or 0)

    if role == "admin":
        return

    if premium != 1 or plan_name != "teste":
        return

    st.markdown(
        """
        <div style="padding:1rem 1.25rem;background:linear-gradient(135deg, rgba(59,130,246,.16), rgba(17,24,39,.96));border-radius:18px;border:1px solid rgba(59,130,246,.25);color:white;margin-bottom:1rem;">
            <h4 style="margin:0 0 .35rem 0;">Seu plano de teste está ativo</h4>
            <p style="margin:0;color:#dbeafe;">Use os 3 orçamentos de teste para validar o fluxo. Para continuar sem limites, faça upgrade abaixo.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    mostrar_botao_pagamento(user)


def render_premium_app() -> None:
    user = st.session_state.user
    user_row = get_user(user) or {}
    admin_access = usuario_eh_admin(user)

    st.markdown(
        """
        <div style="padding:2rem;background:linear-gradient(135deg,#111827,#050816);border-radius:22px;color:white;margin-bottom:1.25rem;">
            <h1 style="margin:0;">Sistema de Orçamento <span style="color:#f6d365;">Premium</span></h1>
            <p style="margin-top:.5rem;color:#cbd5e1;">Plataforma completa para criar orçamentos, exportar PDF e compartilhar via WhatsApp.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    top_left, top_right = st.columns([4, 1])

    with top_right:
        st.markdown(f"**Usuário:** {escape(user)}")
        st.caption(f"Plano: {get_plan_label(user_row)}")
        if st.button("Sair", use_container_width=True):
            st.session_state.logged = False
            st.session_state.user = ""
            st.session_state.payment_url = ""
            st.session_state.services = []
            st.session_state.last_quote = None
            _clear_query_user()
            st.rerun()

    render_upgrade_banner(user, user_row)

    if admin_access:
        tab_orc, tab_admin = st.tabs(["Orçamento", "Admin"])
    else:
        tab_orc = st.container()
        tab_admin = None

    with tab_orc:
        left, right = st.columns([1.35, 1], gap="large")

        with left:
            st.subheader("Dados principais")

            business_name = st.text_input(
                "Nome do negócio",
                placeholder="Ex.: Cílios Karine",
                key="business_name",
            )
            client_name = st.text_input(
                "Cliente",
                placeholder="Ex.: Márcia",
                key="client_name",
            )
            whatsapp = st.text_input(
                "WhatsApp",
                placeholder="Ex.: 5512999999999",
                key="whatsapp",
            )

            st.text_area(
                "Observações do orçamento",
                placeholder="Ex.: validade de 7 dias, prazo de entrega, condições especiais...",
                key="quote_notes",
                height=90,
            )

            st.subheader("Adicionar serviço")

            if st.session_state.get("clear_service_form"):
                st.session_state.service_desc = ""
                st.session_state.service_qty = 1
                st.session_state.service_price = 0.0
                st.session_state["clear_service_form"] = False

            st.text_input(
                "Descrição do serviço",
                placeholder="Ex.: Extensão de cílios",
                key="service_desc",
            )
            st.number_input("Quantidade", min_value=1, step=1, key="service_qty")
            st.number_input("Preço unitário", min_value=0.0, step=10.0, key="service_price")

            if st.button("➕ Adicionar serviço", use_container_width=False):
                if adicionar_servico():
                    st.rerun()

            st.subheader("Serviços adicionados")
            if st.session_state.services:
                remove_idx = None
                for idx, item in enumerate(st.session_state.services):
                    c1, c2, c3, c4, c5 = st.columns([4, 1, 1, 1, 0.7])
                    c1.markdown(f"**{item['servico']}**")
                    c2.write(f"Qtd: {item['quantidade']}")
                    c3.write(format_brl(item["preco_unitario"]))
                    c4.write(format_brl(float(item["quantidade"]) * float(item["preco_unitario"])))
                    if c5.button("🗑️", key=f"remove_service_{idx}"):
                        remove_idx = idx

                if remove_idx is not None:
                    st.session_state.services.pop(remove_idx)
                    st.rerun()
            else:
                st.info("Nenhum serviço adicionado ainda.")

        with right:
            st.subheader("Cálculo")

            desconto = st.number_input("Desconto", min_value=0.0, step=1.0, key="discount")
            taxa_extra = st.number_input("Taxa extra", min_value=0.0, step=1.0, key="extra_fee")

            subtotal, total = calcular_total(st.session_state.services, desconto, taxa_extra)

            st.markdown(
                f"""
                <div style="padding:1rem;border-radius:18px;background:linear-gradient(90deg, rgba(251,191,36,.16), rgba(17,24,39,.95));border:1px solid rgba(251,191,36,.35);font-size:1.2rem;font-weight:800;">
                    TOTAL FINAL: {format_brl(total)}
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.caption(f"Subtotal: {format_brl(subtotal)}")

            allowed = pode_criar_orcamento(user)
            if not allowed and not admin_access:
                st.warning("Você atingiu o limite mensal do seu plano. Faça upgrade para continuar.")

            if st.button("📄 Gerar orçamento", use_container_width=True, disabled=(not allowed and not admin_access)):
                if not business_name.strip():
                    st.error("Informe o nome do negócio.")
                elif not client_name.strip():
                    st.error("Informe o cliente.")
                elif not whatsapp.strip():
                    st.error("Informe o WhatsApp.")
                elif not st.session_state.services:
                    st.error("Adicione pelo menos um serviço.")
                else:
                    quote_id = save_quote(
                        username=user,
                        client_name=client_name.strip(),
                        total=total,
                    )

                    valid_until = (datetime.now() + timedelta(days=QUOTE_VALIDITY_DAYS)).strftime("%d/%m/%Y")

                    st.session_state.last_quote = {
                        "quote_id": quote_id,
                        "business_name": business_name.strip(),
                        "client_name": client_name.strip(),
                        "whatsapp": whatsapp.strip(),
                        "services": [
                            {
                                **dict(item),
                                "total_item": float(item["quantidade"]) * float(item["preco_unitario"]),
                            }
                            for item in st.session_state.services
                        ],
                        "discount": float(desconto),
                        "extra_fee": float(taxa_extra),
                        "subtotal": float(subtotal),
                        "total": float(total),
                        "created_at": datetime.now().isoformat(timespec="seconds"),
                        "valid_until": valid_until,
                        "approve_url": APP_URL,
                        "logo_path": LOGO_PATH,
                        "notes": st.session_state.quote_notes.strip(),
                        "share_url": APP_URL,
                    }
                    st.success(f"Orçamento gerado com sucesso. ID #{quote_id}")

            if st.session_state.last_quote:
                quote = st.session_state.last_quote
                pdf_buffer = generate_pdf(quote)
                pdf_name = (
                    f"orcamento_{sanitize_filename(quote['client_name'])}_"
                    f"{sanitize_filename(quote['created_at'])}.pdf"
                )

                st.download_button(
                    "📥 Baixar PDF",
                    data=pdf_buffer.getvalue(),
                    file_name=pdf_name,
                    mime="application/pdf",
                    use_container_width=True,
                )

                wa_link = gerar_link_whatsapp(quote)
                if wa_link:
                    st.link_button("📲 Enviar via WhatsApp", wa_link, use_container_width=True)
                else:
                    st.warning("Informe um WhatsApp válido para gerar o link.")

        st.divider()
        st.subheader("Histórico recente")

        historico = get_quotes(user, limit=10)
        if historico:
            df = pd.DataFrame(historico)
            cols = [c for c in ["client_name", "total", "created_at"] if c in df.columns]
            st.dataframe(df[cols] if cols else df, use_container_width=True, hide_index=True)
        else:
            st.info("Nenhum orçamento criado ainda.")

    if admin_access and tab_admin is not None:
        with tab_admin:
            render_admin_panel()


# =====================================================
# MAIN
# =====================================================

def main() -> None:
    if not st.session_state.logged:
        render_login()

    if not verificar_acesso(st.session_state.user):
        render_paywall()

    render_premium_app()


main()