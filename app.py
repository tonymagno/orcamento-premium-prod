<<<<<<< HEAD
import os
import textwrap
import re
import base64
import hashlib
import hmac
import json
import secrets
from datetime import datetime, timedelta
from io import BytesIO
from urllib.parse import quote as url_quote
from xml.sax.saxutils import escape

import pandas as pd
import streamlit as st
from psycopg2.extras import RealDictCursor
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
    create_reset_token,
    clear_reset_token,
    get_admin_summary,
    get_connection,
    get_quotes,
    get_user,
    get_user_by_reset_token,
    init_db,
    list_admin_activities,
    list_payments,
    list_users,
    login_user,
    log_admin_activity,
    save_quote,
    update_user_email,
    update_user_password,
)
from pagamento_mp import (
    mostrar_botao_pagamento,
    PLAN_PRESETS,
)

# =====================================================
# CONFIG
# =====================================================

MONTHLY_PLAN_DAYS = int(os.getenv("MONTHLY_PLAN_DAYS", "30"))
MONTHLY_PLAN_LIMIT = int(os.getenv("MONTHLY_PLAN_LIMIT", "60"))

# Mantém o checkout e o painel admin alinhados sem exigir mudança imediata no
# arquivo de pagamento. Como PLAN_PRESETS é um dict mutável importado por
# referência, a atualização abaixo também reflete em quem reutiliza o mesmo
# objeto em memória.
if isinstance(PLAN_PRESETS, dict) and "mensal" in PLAN_PRESETS and isinstance(PLAN_PRESETS["mensal"], dict):
    PLAN_PRESETS["mensal"] = {
        **PLAN_PRESETS["mensal"],
        "days": MONTHLY_PLAN_DAYS,
        "monthly_limit": MONTHLY_PLAN_LIMIT,
    }

st.set_page_config(
    page_title="Sistema de Orçamento Premium",
    page_icon="💼",
    layout="wide",
)

APP_URL = os.getenv("APP_URL", "https://orcamento-premium-prod.onrender.com").strip().rstrip("/")
LOGO_PATH = os.getenv("LOGO_PATH", "").strip()
QUOTE_VALIDITY_DAYS = int(os.getenv("QUOTE_VALIDITY_DAYS", "7"))
VIP_CODE_SECRET = (
    os.getenv("VIP_CODE_SECRET", APP_URL).strip()
    or "orcamento-premium-vip"
)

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
        "show_recovery": False,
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


def _read_query_reset() -> str:
    try:
        value = st.query_params.get("reset")
        if isinstance(value, (list, tuple)):
            return str(value[0]).strip() if value else ""
        return str(value).strip() if value else ""
    except Exception:
        return ""


def _clear_query_reset() -> None:
    try:
        if "reset" in st.query_params:
            del st.query_params["reset"]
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

def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("utf-8").rstrip("=")


def _b64url_decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def _get_user_email(username: str) -> str:
    username = (username or "").strip()
    if not username:
        return ""

    conn = None
    cur = None
    try:
        conn = get_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            """
            SELECT email
            FROM users
            WHERE username = %s
            LIMIT 1
            """,
            (username,),
        )
        row = cur.fetchone()
        return str(row.get("email") or "").strip() if row else ""
    except Exception:
        return ""
    finally:
        if cur is not None:
            cur.close()
        if conn is not None:
            conn.close()


def _find_user_by_email(email: str) -> dict | None:
    email = (email or "").strip().lower()
    if not email:
        return None

    conn = None
    cur = None
    try:
        conn = get_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            """
            SELECT
                username, password, role, premium, plan_name, plan_expires,
                monthly_limit, quotes_used_month, quotes_month_key,
                last_payment_id, created_at, updated_at,
                email, reset_token, reset_token_expires
            FROM users
            WHERE LOWER(email) = %s
            LIMIT 1
            """,
            (email,),
        )
        row = cur.fetchone()
        return dict(row) if row else None
    except Exception:
        return None
    finally:
        if cur is not None:
            cur.close()
        if conn is not None:
            conn.close()


def _gerar_link_redefinicao(username: str) -> str:
    username = (username or "").strip()
    if not username:
        return ""

    token = secrets.token_urlsafe(32)
    expires_at = (datetime.now() + timedelta(minutes=30)).isoformat(timespec="seconds")

    if not create_reset_token(username, token, expires_at):
        return ""

    return f"{APP_URL}?reset={token}"


def gerar_codigo_vip(
    plan_name: str,
    dias: int,
    monthly_limit: int,
    validade_minutos: int = 60,
) -> str:
    payload = {
        "plan_name": str(plan_name).strip().lower(),
        "days": int(dias),
        "monthly_limit": int(monthly_limit),
        "nonce": secrets.token_urlsafe(8),
        "exp": (
            datetime.now() + timedelta(minutes=int(validade_minutos))
        ).isoformat(timespec="seconds"),
    }

    raw = json.dumps(
        payload,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")

    signature = hmac.new(
        VIP_CODE_SECRET.encode("utf-8"),
        raw,
        hashlib.sha256,
    ).digest()

    return (
        f"VIP."
        f"{_b64url_encode(raw)}."
        f"{_b64url_encode(signature)}"
    )


def validar_codigo_vip(codigo: str) -> dict | None:
    codigo = (codigo or "").strip()

    if not codigo.startswith("VIP."):
        return None

    try:
        _, payload_part, signature_part = codigo.split(".", 2)

        raw = _b64url_decode(payload_part)
        signature = _b64url_decode(signature_part)

        expected = hmac.new(
            VIP_CODE_SECRET.encode("utf-8"),
            raw,
            hashlib.sha256,
        ).digest()

        if not hmac.compare_digest(expected, signature):
            return None

        payload = json.loads(raw.decode("utf-8"))

        exp = datetime.fromisoformat(
            str(payload.get("exp"))
        )

        if datetime.now() > exp:
            return None

        return payload

    except Exception:
        return None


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
    margin = 18 * mm

    def safe_str(value):
        return "" if value is None else str(value)

    def brl(value):
        try:
            return f"R$ {float(value):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        except Exception:
            return "R$ 0,00"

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

    def draw_centered_wrapped_text(text, center_x, top_y, max_width, font_name="Helvetica", font_size=10, leading=12, color=colors.white, max_lines=None):
        c.setFont(font_name, font_size)
        c.setFillColor(color)
        lines = wrap_text(text, font_name, font_size, max_width)
        if max_lines is not None:
            lines = lines[:max_lines]
        y = top_y
        for line in lines:
            c.drawCentredString(center_x, y, line)
            y -= leading
        return y

    def draw_background():
        c.setFillColor(colors.HexColor("#070B16"))
        c.rect(0, 0, width, height, fill=1, stroke=0)

    def draw_footer():
        c.setStrokeColor(colors.HexColor("#263247"))
        c.setLineWidth(0.6)
        c.line(margin, 16 * mm, width - margin, 16 * mm)
        c.setFont("Helvetica", 8)
        c.setFillColor(colors.HexColor("#94A3B8"))
        c.drawString(margin, 11 * mm, "Gerado automaticamente pelo Sistema de Orçamento Premium.")
        c.drawRightString(width - margin, 11 * mm, f"Emitido em {datetime.now().strftime('%d/%m/%Y %H:%M')}")

    def draw_logo():
        logo_path = safe_str(quote_data.get("logo_path", "")).strip()
        x = margin
        y = height - 78

        if logo_path and os.path.exists(logo_path):
            try:
                img = ImageReader(logo_path)
                c.drawImage(
                    img,
                    x,
                    y,
                    width=28 * mm,
                    height=15 * mm,
                    mask="auto",
                    preserveAspectRatio=True,
                    anchor="sw",
                )
                return
            except Exception:
                pass

        c.setFillColor(colors.HexColor("#F5D06D"))
        c.circle(x + 6, y + 6, 5.5, fill=1, stroke=0)
        c.setFillColor(colors.HexColor("#0B1020"))
        c.setFont("Helvetica-Bold", 6.8)
        c.drawCentredString(x + 6, y + 3.8, "SP")

    def draw_header():
        draw_background()

        c.setFillColor(colors.HexColor("#0E1528"))
        c.roundRect(14 * mm, height - 104, width - 28 * mm, 96, 18, fill=1, stroke=0)

        c.setStrokeColor(colors.HexColor("#F5D06D"))
        c.setLineWidth(1.2)
        c.line(margin, height - 107, width - margin, height - 107)

        draw_logo()

        title_x = 50 * mm
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.setFont("Helvetica-Bold", 22)
        c.drawString(title_x, height - 62, "ORÇAMENTO PREMIUM")

        c.setFont("Helvetica", 10)
        c.setFillColor(colors.HexColor("#D1D5DB"))
        c.drawString(title_x, height - 78, "Proposta profissional gerada automaticamente pelo SaaS")

        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.white)
        c.drawRightString(width - margin, height - 56, safe_str(quote_data.get("business_name", "Seu Negócio")))

        c.setFont("Helvetica", 9)
        c.setFillColor(colors.HexColor("#CBD5E1"))
        c.drawRightString(width - margin, height - 70, f"Cliente: {safe_str(quote_data.get('client_name', ''))}")
        c.drawRightString(width - margin, height - 84, f"WhatsApp: {safe_str(quote_data.get('whatsapp', ''))}")

    def draw_meta_cards(y):
        card_w = (width - (margin * 2) - 10) / 2
        card_h = 62

        x1 = margin
        c.setFillColor(colors.HexColor("#10192C"))
        c.setStrokeColor(colors.HexColor("#2D3A52"))
        c.roundRect(x1, y - card_h, card_w, card_h, 12, fill=1, stroke=1)

        cx1 = x1 + card_w / 2
        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawCentredString(cx1, y - 18, "Dados do cliente")

        c.setFont("Helvetica", 9)
        c.setFillColor(colors.white)
        c.drawCentredString(cx1, y - 34, f"Nome: {safe_str(quote_data.get('client_name', ''))}")
        c.drawCentredString(cx1, y - 48, f"Contato: {safe_str(quote_data.get('whatsapp', ''))}")

        x2 = x1 + card_w + 10
        c.setFillColor(colors.HexColor("#10192C"))
        c.setStrokeColor(colors.HexColor("#2D3A52"))
        c.roundRect(x2, y - card_h, card_w, card_h, 12, fill=1, stroke=1)

        cx2 = x2 + card_w / 2
        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawCentredString(cx2, y - 18, "Dados do orçamento")

        c.setFont("Helvetica", 9)
        c.setFillColor(colors.white)
        c.drawCentredString(cx2, y - 34, f"Data: {datetime.now().strftime('%d/%m/%Y')}")
        c.drawCentredString(cx2, y - 48, "Status: Aguardando aprovação")

        return y - card_h - 16

    def draw_validity_box(y):
        valid_until = safe_str(quote_data.get("valid_until", "")).strip()
        if not valid_until:
            valid_until = (datetime.now() + timedelta(days=QUOTE_VALIDITY_DAYS)).strftime("%d/%m/%Y")

        box_h = 42
        c.setFillColor(colors.HexColor("#0F172A"))
        c.setStrokeColor(colors.HexColor("#F5D06D"))
        c.roundRect(margin, y - box_h, width - 2 * margin, box_h, 10, fill=1, stroke=1)

        center_x = width / 2
        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawCentredString(center_x, y - 16, "Validade do orçamento")

        c.setFont("Helvetica", 9)
        c.setFillColor(colors.white)
        c.drawCentredString(center_x, y - 30, f"Válido até: {valid_until}")

        return y - box_h - 14

    def draw_table_header(y):
        c.setFillColor(colors.HexColor("#10192C"))
        c.setStrokeColor(colors.HexColor("#2D3A52"))
        c.roundRect(margin, y - 24, width - 2 * margin, 24, 8, fill=1, stroke=1)

        c.setFont("Helvetica-Bold", 9)
        c.setFillColor(colors.white)
        c.drawString(24, y - 15, "SERVIÇO")
        c.drawCentredString(width - 230, y - 15, "QTD")
        c.drawCentredString(width - 185, y - 15, "UNITÁRIO")
        c.drawCentredString(width - 110, y - 15, "TOTAL")

        return y - 30

    def draw_service_row(y, item, alt=False):
        serv = safe_str(item.get("servico", ""))
        qty = int(item.get("quantidade", 1) or 1)
        pu = float(item.get("preco_unitario", 0.0) or 0.0)
        total_item = float(item.get("total_item", qty * pu) or (qty * pu))

        service_left = margin + 8
        service_right = width - 2 * margin - 180
        service_center_x = (service_left + service_right) / 2

        service_lines = wrap_text(serv, "Helvetica", 9, service_right - service_left)
        row_h = max(22, 12 + (len(service_lines) - 1) * 10)

        bg = colors.HexColor("#0B1324") if not alt else colors.HexColor("#10192C")
        c.setFillColor(bg)
        c.setStrokeColor(colors.HexColor("#24344A"))
        c.roundRect(margin, y - row_h, width - 2 * margin, row_h, 6, fill=1, stroke=1)

        text_y = y - 12.5
        c.setFont("Helvetica", 9)
        c.setFillColor(colors.white)
        for line in service_lines[:2]:
            c.drawCentredString(service_center_x, text_y, line)
            text_y -= 9.5

        c.setFillColor(colors.HexColor("#E5E7EB"))
        c.drawCentredString(width - 230, y - 12.5, str(qty))
        c.drawCentredString(width - 185, y - 12.5, brl(pu))
        c.drawCentredString(width - 110, y - 12.5, brl(total_item))

        return y - row_h - 5

    def draw_summary_box(y):
        subtotal = float(quote_data.get("subtotal", 0.0) or 0.0)
        discount = float(quote_data.get("discount", 0.0) or 0.0)
        extra = float(quote_data.get("extra_fee", 0.0) or 0.0)
        total = float(quote_data.get("total", subtotal - discount + extra) or (subtotal - discount + extra))

        box_h = 92
        c.setFillColor(colors.HexColor("#10192C"))
        c.setStrokeColor(colors.HexColor("#F5D06D"))
        c.roundRect(margin, y - box_h, width - 2 * margin, box_h, 12, fill=1, stroke=1)

        left_x = margin + 12
        right_x = width - margin - 12

        c.setFont("Helvetica", 10)
        c.setFillColor(colors.HexColor("#CBD5E1"))
        c.drawString(left_x, y - 18, "Subtotal")
        c.drawRightString(right_x, y - 18, brl(subtotal))

        c.drawString(left_x, y - 34, "Desconto")
        c.drawRightString(right_x, y - 34, brl(discount))

        c.drawString(left_x, y - 50, "Taxa extra")
        c.drawRightString(right_x, y - 50, brl(extra))

        c.setStrokeColor(colors.HexColor("#24344A"))
        c.line(margin + 10, y - 60, width - margin - 10, y - 60)

        c.setFont("Helvetica-Bold", 13)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawString(left_x, y - 78, "TOTAL FINAL")
        c.drawRightString(right_x, y - 78, brl(total))

        return y - box_h - 16

    def draw_notes_and_signature_page():
        c.showPage()
        draw_background()

        notes = safe_str(quote_data.get("notes", "")).strip()
        if not notes:
            notes = "Este orçamento foi gerado automaticamente e poderá ser revisado antes da aprovação final."

        c.setFont("Helvetica-Bold", 18)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawCentredString(width / 2, height - 34 * mm, "OBSERVAÇÕES E ASSINATURA")

        box_w = width - 2 * margin
        box_h = 80
        box_x = margin
        box_y = height - 110 * mm

        c.setFillColor(colors.HexColor("#10192C"))
        c.setStrokeColor(colors.HexColor("#2D3A52"))
        c.roundRect(box_x, box_y, box_w, box_h, 14, fill=1, stroke=1)

        center_x = width / 2
        c.setFont("Helvetica-Bold", 12)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawCentredString(center_x, box_y + box_h - 18, "Observações")

        c.setFont("Helvetica", 10)
        c.setFillColor(colors.white)
        draw_centered_wrapped_text(
            notes,
            center_x,
            box_y + box_h - 35,
            box_w - 30,
            font_size=10,
            leading=12,
            color=colors.white,
            max_lines=4,
        )

        c.setFont("Helvetica-Bold", 12)
        c.setFillColor(colors.white)
        c.drawCentredString(center_x, 115, "Assinatura do responsável")

        c.setStrokeColor(colors.HexColor("#F5D06D"))
        c.line(center_x - 90, 100, center_x + 90, 100)

        c.setFont("Helvetica", 10)
        c.setFillColor(colors.white)
        c.drawCentredString(center_x, 78, "Nome: _______________________________")
        c.drawCentredString(center_x, 60, "Data: ____ / ____ / ______")

        c.setFont("Helvetica-Oblique", 8)
        c.setFillColor(colors.HexColor("#94A3B8"))
        c.drawCentredString(center_x, 40, "SaaS Orçamento Premium")

        draw_footer()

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

        preview_lines = wrap_text(str(row_item["servico"]), "Helvetica", 9, width - 2 * margin - 180)
        row_h = max(22, 12 + (len(preview_lines) - 1) * 10)

        if y - row_h < 90 * mm:
            draw_footer()
            c.showPage()
            draw_header()
            y = height - 122
            y = draw_table_header(y)

        y = draw_service_row(y, row_item, alt=alt)
        alt = not alt

    if y < 120 * mm:
        draw_footer()
        c.showPage()
        draw_header()
        y = height - 122

    y = draw_summary_box(y)
    draw_footer()

    draw_notes_and_signature_page()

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


def _render_plan_card(
    title: str,
    subtitle: str,
    description: str,
    value_text: str,
    days_text: str,
    limit_text: str,
) -> None:
    with st.container(border=True):
        st.subheader(title)
        st.caption(subtitle)

        c1, c2, c3 = st.columns(3)
        with c1:
            st.metric("Valor", value_text)
        with c2:
            st.metric("Duração", days_text)
        with c3:
            st.metric("Limite mensal", limit_text)

        st.write(description)


def render_plan_preview() -> None:
    st.markdown("### Planos disponíveis")

    c1, c2, c3 = st.columns(3)

    with c1:
        _render_plan_card(
            title=PLAN_PRESETS["teste"]["label"],
            subtitle="Plano de validação",
            description="Ideal para testar o app antes da assinatura.",
            value_text=format_brl(PLAN_PRESETS["teste"]["amount"]),
            days_text=f"{PLAN_PRESETS['teste']['days']} dias",
            limit_text=f"{PLAN_PRESETS['teste']['monthly_limit']} orçamentos",
        )

    with c2:
        _render_plan_card(
            title=PLAN_PRESETS["mensal"]["label"],
            subtitle="Uso recorrente",
            description="Perfeito para quem emite orçamentos com frequência.",
            value_text=format_brl(PLAN_PRESETS["mensal"]["amount"]),
            days_text=f"{PLAN_PRESETS['mensal']['days']} dias",
            limit_text=f"{PLAN_PRESETS['mensal']['monthly_limit']} orçamentos",
        )

    with c3:
        _render_plan_card(
            title=PLAN_PRESETS["premium"]["label"],
            subtitle="Alto volume",
            description="Mais liberdade, mais previsibilidade e experiência completa.",
            value_text=format_brl(PLAN_PRESETS["premium"]["amount"]),
            days_text=f"{PLAN_PRESETS['premium']['days']} dias",
            limit_text=f"{PLAN_PRESETS['premium']['monthly_limit']} orçamentos",
        )


# =====================================================
# RESET / SEGURANÇA
# =====================================================

def render_reset_password_page(reset_token: str) -> None:
    reset_token = (reset_token or "").strip()

    if not reset_token:
        return

    user_row = get_user_by_reset_token(reset_token)

    st.markdown(
        textwrap.dedent("""
        <div style="padding:2rem;background:#111827;border-radius:18px;color:white;margin-bottom:1.25rem;">
            <h1 style="margin:0;">Redefinir senha</h1>
            <p style="margin-top:.5rem;color:#cbd5e1;">Crie uma nova senha para continuar acessando sua conta.</p>
        </div>
        """).strip(),
        unsafe_allow_html=True,
    )

    if not user_row:
        st.error("Link inválido ou token não encontrado.")
        if st.button("Voltar ao login", use_container_width=True):
            _clear_query_reset()
            st.rerun()
        st.stop()

    expires_raw = str(user_row.get("reset_token_expires") or "").strip()
    try:
        expires_at = datetime.fromisoformat(expires_raw)
    except Exception:
        expires_at = None

    if not expires_at or datetime.now() > expires_at:
        clear_reset_token(str(user_row.get("username") or "").strip())
        st.error("Este link expirou. Gere um novo link de redefinição.")
        if st.button("Voltar ao login", use_container_width=True):
            _clear_query_reset()
            st.rerun()
        st.stop()

    st.info(f"Conta: {user_row.get('username')}")

    with st.container(border=True):
        with st.form("reset_password_form", clear_on_submit=False):
            new_password = st.text_input("Nova senha", type="password", placeholder="Digite a nova senha")
            confirm_password = st.text_input("Confirmar nova senha", type="password", placeholder="Repita a nova senha")
            submitted = st.form_submit_button("Salvar nova senha", use_container_width=True)

        if submitted:
            if not new_password.strip() or not confirm_password.strip():
                st.error("Preencha a nova senha e a confirmação.")
            elif new_password != confirm_password:
                st.error("As senhas não conferem.")
            elif len(new_password.strip()) < 4:
                st.error("A senha deve ter pelo menos 4 caracteres.")
            else:
                username = str(user_row.get("username") or "").strip()
                if update_user_password(username, new_password.strip()):
                    clear_reset_token(username)
                    _clear_query_reset()
                    st.success("Senha atualizada com sucesso. Faça login novamente.")
                    st.session_state.logged = False
                    st.session_state.user = ""
                    st.session_state.payment_url = ""
                    st.rerun()
                else:
                    st.error("Não foi possível atualizar a senha.")

    st.stop()


def render_account_security_panel() -> None:
    if not st.session_state.logged:
        return

    username = st.session_state.user
    current_email = _get_user_email(username)

    st.subheader("Conta e segurança")

    with st.container(border=True):
        c1, c2 = st.columns(2)

        with c1:
            st.markdown("#### Atualizar e-mail")
            new_email = st.text_input(
                "E-mail",
                value=current_email,
                placeholder="Digite seu e-mail",
                key="security_new_email",
            )
            if st.button("Salvar e-mail", use_container_width=True):
                if not new_email.strip():
                    st.error("Informe um e-mail válido.")
                elif update_user_email(username, new_email.strip()):
                    st.success("E-mail atualizado com sucesso.")
                else:
                    st.error("Não foi possível atualizar o e-mail.")

        with c2:
            st.markdown("#### Trocar senha")
            with st.form("change_password_form", clear_on_submit=False):
                current_password = st.text_input("Senha atual", type="password", key="security_current_password")
                new_password = st.text_input("Nova senha", type="password", key="security_new_password")
                confirm_password = st.text_input("Confirmar nova senha", type="password", key="security_confirm_password")
                submitted = st.form_submit_button("Trocar senha", use_container_width=True)

            if submitted:
                if not current_password.strip() or not new_password.strip() or not confirm_password.strip():
                    st.error("Preencha a senha atual, a nova senha e a confirmação.")
                elif new_password != confirm_password:
                    st.error("As senhas novas não conferem.")
                elif login_user(username, current_password.strip()) is None:
                    st.error("Senha atual incorreta.")
                elif len(new_password.strip()) < 4:
                    st.error("A nova senha deve ter pelo menos 4 caracteres.")
                else:
                    if update_user_password(username, new_password.strip()):
                        st.success("Senha alterada com sucesso.")
                    else:
                        st.error("Não foi possível alterar a senha.")


# =====================================================
# LOGIN
# =====================================================

def render_login() -> None:
    st.markdown(
        textwrap.dedent("""
        <div style="padding:2rem;background:#111827;border-radius:18px;color:white;margin-bottom:1.25rem;">
            <h1 style="margin:0;">Sistema de Orçamento <span style="color:#f6d365;">Premium</span></h1>
            <p style="margin-top:.5rem;color:#cbd5e1;">Entre para criar orçamentos, gerar PDF e enviar via WhatsApp.</p>
        </div>
        """).strip(),
        unsafe_allow_html=True,
    )

    auth_mode = st.radio(
        "Acesso",
        ["Entrar", "Cadastrar"],
        horizontal=True,
        key="auth_mode_radio",
    )

    if auth_mode == "Cadastrar":
        st.caption("Cadastro com e-mail para suporte, recuperação e segurança da conta.")

        username = st.text_input("Usuário", placeholder="Digite seu usuário", key="register_username")
        email = st.text_input("E-mail", placeholder="Digite seu e-mail", key="register_email")
        password = st.text_input("Senha", type="password", placeholder="Digite sua senha", key="register_password")

        col1, col2 = st.columns(2)

        with col1:
            if st.button("Criar conta", use_container_width=True):
                if not username.strip() or not email.strip() or not password.strip():
                    st.error("Preencha usuário, e-mail e senha.")
                else:
                    ok = create_user(username.strip(), password.strip())
                    if ok:
                        email_ok = update_user_email(username.strip(), email.strip())
                        if email_ok:
                            st.success("Conta criada com sucesso.")
                        else:
                            st.warning("Conta criada, mas o e-mail não pôde ser salvo.")
                    else:
                        st.error("Usuário já existe ou houve erro.")

        with col2:
            st.markdown(
                textwrap.dedent("""
                <div style="padding:1rem;background:rgba(17,24,39,.8);border-radius:14px;border:1px solid rgba(255,255,255,.08);color:#cbd5e1;">
                    <b>Dica:</b> use um e-mail válido para recuperar a senha depois.
                </div>
                """).strip(),
                unsafe_allow_html=True,
            )

    else:
        username = st.text_input("Usuário", placeholder="Digite seu usuário", key="login_username")
        password = st.text_input("Senha", type="password", placeholder="Digite sua senha", key="login_password")

        col1, col2 = st.columns(2)

        with col1:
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
            if st.button("Esqueci minha senha", use_container_width=True):
                st.session_state.show_recovery = not st.session_state.show_recovery

    if st.session_state.show_recovery and auth_mode == "Entrar":
        st.divider()
        st.subheader("Recuperar senha")

        with st.container(border=True):
            st.write("Digite seu e-mail cadastrado ou seu usuário para gerar o link de redefinição.")
            recovery_email = st.text_input(
                "E-mail cadastrado",
                placeholder="Digite o e-mail da conta",
                key="recovery_email",
            )
            recovery_username = st.text_input(
                "Usuário cadastrado",
                placeholder="Digite o usuário da conta",
                key="recovery_username",
            )

            if st.button("Gerar link de redefinição", use_container_width=True):
                target_user = None

                if recovery_username.strip():
                    target_user = get_user(recovery_username.strip())
                elif recovery_email.strip():
                    target_user = _find_user_by_email(recovery_email.strip())

                if not target_user:
                    st.error("Usuário ou e-mail não encontrado.")
                else:
                    reset_link = _gerar_link_redefinicao(str(target_user.get("username") or "").strip())
                    if reset_link:
                        st.success("Link de redefinição gerado com sucesso.")
                        st.code(reset_link, language="text")
                        st.link_button("Abrir link de redefinição", reset_link, use_container_width=True)
                    else:
                        st.error("Não foi possível gerar o link de redefinição.")

    st.stop()


# =====================================================
# PAYWALL
# =====================================================

def render_purchase_box(
    user: str,
    default_plan: str = "mensal",
) -> None:

    st.markdown("### Comprar acesso")

    plan_keys = list(PLAN_PRESETS.keys())

    default_index = (
        plan_keys.index(default_plan)
        if default_plan in plan_keys
        else 1
    )

    selected_plan = st.selectbox(
        "Escolha o plano",
        plan_keys,
        index=default_index,
        format_func=lambda p:
            f"{PLAN_PRESETS[p]['label']} — "
            f"{format_brl(PLAN_PRESETS[p]['amount'])}",
        key=f"purchase_plan_{user}",
    )

    cfg = PLAN_PRESETS[selected_plan]

    with st.container(border=True):
        st.subheader(cfg["label"])

        col1, col2, col3 = st.columns(3)

        with col1:
            st.metric("Valor", format_brl(cfg["amount"]))
        with col2:
            st.metric("Duração", f"{cfg['days']} dias")
        with col3:
            st.metric("Limite mensal", f"{cfg['monthly_limit']} orçamentos")

        st.write("")

        if selected_plan == "teste":
            st.info("Plano ideal para testar o sistema.")
        elif selected_plan == "mensal":
            st.info("Plano recomendado para uso profissional.")
        elif selected_plan == "premium":
            st.info("Plano com acesso praticamente ilimitado.")

    mostrar_botao_pagamento(
        user,
        plan_name=selected_plan,
        amount=cfg["amount"],
    )


def render_paywall() -> None:
    user = st.session_state.user
    access_ok = verificar_acesso(user)
    user_row = get_user(user) or {}
    plan_name = str(user_row.get("plan_name") or "teste").lower()

    st.markdown(
        textwrap.dedent("""
        <div style="padding:2rem;background:#0b1220;border-radius:22px;color:white;margin-bottom:1rem;">
            <h1 style="margin:0;">🔒 Acesso Premium</h1>
            <p style="margin-top:.75rem;color:#cbd5e1;">Seu acesso está bloqueado. Ative sua assinatura para continuar.</p>
        </div>
        """).strip(),
        unsafe_allow_html=True,
    )

    render_plan_preview()

    with st.container(border=True):
        st.write(f"**Usuário atual:** {escape(user)}")
        st.write(f"**Status:** {'Plano ativo' if access_ok else 'Plano expirado ou não ativado'}")
        st.write(f"**Plano:** {escape(str(user_row.get('plan_name') or 'teste')).title()}")
        st.write(f"**Limite mensal:** {int(user_row.get('monthly_limit') or 0)}")

    c1, c2 = st.columns([1, 1])

    with c1:
        with st.container(border=True):
            st.subheader("Já possui um código?")
            st.write("Digite o código de ativação para liberar seu plano imediatamente.")

        codigo = st.text_input(
            "Código de ativação",
            placeholder="Ex: VIP.xxxxxxxxx",
            key="activation_code",
        )

        if st.button("🚀 Ativar plano", use_container_width=True):
            payload = validar_codigo_vip(codigo)

            if payload:
                if ativar_plano(
                    user,
                    dias=int(payload["days"]),
                    monthly_limit=int(payload["monthly_limit"]),
                    plan_name=str(payload["plan_name"]),
                ):
                    st.success("Plano ativado com sucesso.")
                    st.rerun()
                else:
                    st.error("Não foi possível ativar o plano.")
            else:
                st.error("Código inválido ou expirado.")

    with c2:
        with st.container(border=True):
            st.subheader("Comprar agora")
            st.write("Pagamento rápido para liberar acesso premium.")

        render_purchase_box(
            user,
            default_plan="mensal",
        )

    if plan_name == "teste" and not usuario_eh_admin(user):
        st.info(
            "Seu plano de teste já está liberado. "
            "Quando quiser ampliar os limites, use a opção de compra acima."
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
    c1.metric("Usuários", int(summary.get("total_users", 0) or 0))
    c2.metric("Premium ativos", int(summary.get("premium_users", 0) or 0))
    c3.metric("Pagamentos aprovados", int(summary.get("approved_payments", 0) or 0))
    c4.metric("Orçamentos gerados", int(summary.get("total_quotes", 0) or 0))

    st.markdown("### Planos")
    plan_counts = summary.get("plan_counts", {}) or {}
    if plan_counts:
        plan_items = sorted(
            plan_counts.items(),
            key=lambda item: (-int(item[1]), str(item[0]).lower()),
        )
        cols = st.columns(min(len(plan_items), 4))
        for idx, (plan_name, count) in enumerate(plan_items):
            with cols[idx % len(cols)]:
                st.metric(str(plan_name).title(), int(count))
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
        available_plans.extend(
            sorted(
                {
                    str(x).strip().lower()
                    for x in users_df["plan_name"].fillna("")
                    if str(x).strip()
                }
            )
        )
    plan_filter = filter_cols[2].selectbox("Plano", available_plans)

    sort_filter = filter_cols[3].selectbox(
        "Ordenar por",
        ["Mais recentes", "Expira mais perto", "Nome (A-Z)"],
    )

    if users_df.empty:
        st.warning("Nenhum usuário encontrado.")
        return

    df = users_df.copy()

    for col in [
        "username",
        "role",
        "plan_name",
        "plan_expires",
        "last_payment_id",
        "quotes_month_key",
        "created_at",
        "updated_at",
    ]:
        if col not in df.columns:
            df[col] = ""

    for col in ["premium", "monthly_limit", "quotes_used_month"]:
        if col not in df.columns:
            df[col] = 0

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
    display_df = df[
        [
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
    ].copy()

    display_df = display_df.rename(
        columns={
            "username": "Usuário",
            "role": "Perfil",
            "premium": "Ativo",
            "plan_name": "Plano",
            "plan_expires": "Vence em",
            "monthly_limit": "Limite mensal",
            "quotes_used_month": "Usados no mês",
            "quotes_month_key": "Mês",
            "last_payment_id": "Último pagamento",
            "created_at": "Criado em",
            "updated_at": "Atualizado em",
        }
    )

    for col in ["Vence em", "Criado em", "Atualizado em"]:
        if col in display_df.columns:
            display_df[col] = display_df[col].astype(str).str.slice(0, 10)

    if "Ativo" in display_df.columns:
        display_df["Ativo"] = display_df["Ativo"].replace({1: "Sim", 0: "Não", True: "Sim", False: "Não"})

    st.dataframe(display_df, use_container_width=True, hide_index=True)

    st.divider()
    st.markdown("### Ações manuais")

    st.divider()

    st.markdown("### Gerar código VIP")

    vip_cols = st.columns([1.2, 1, 1, 1])

    with vip_cols[0]:
        vip_plan = st.selectbox(
            "Plano",
            list(PLAN_PRESETS.keys()),
            key="vip_admin_plan",
        )

    vip_cfg = PLAN_PRESETS[vip_plan]

    with vip_cols[1]:
        vip_days = st.number_input(
            "Dias",
            min_value=1,
            value=int(vip_cfg["days"]),
            step=1,
            key="vip_admin_days",
        )

    with vip_cols[2]:
        vip_limit = st.number_input(
            "Limite mensal",
            min_value=1,
            value=int(vip_cfg["monthly_limit"]),
            step=1,
            key="vip_admin_limit",
        )

    with vip_cols[3]:
        vip_validity = st.number_input(
            "Validade (min)",
            min_value=5,
            value=60,
            step=5,
            key="vip_admin_validity",
        )

    if st.button("Gerar código VIP", use_container_width=True):
        st.session_state["generated_vip_code"] = gerar_codigo_vip(
            vip_plan,
            int(vip_days),
            int(vip_limit),
            int(vip_validity),
        )

        st.session_state["generated_vip_meta"] = {
            "plan_name": vip_plan,
            "days": int(vip_days),
            "monthly_limit": int(vip_limit),
        }

    if st.session_state.get("generated_vip_code"):
        st.code(
            st.session_state["generated_vip_code"],
            language="text",
        )

        meta = st.session_state.get("generated_vip_meta", {})
        st.caption(
            f"Plano: {str(meta.get('plan_name', '')).title()} • "
            f"Dias: {meta.get('days')} • "
            f"Limite: {meta.get('monthly_limit')}"
        )

    user_options = df["username"].tolist()
    if user_options:
        selected_user = st.selectbox("Selecionar usuário", user_options)

        old_row = get_user(selected_user) or {}
        action_cols = st.columns(3)

        with action_cols[0]:
            if st.button("Ativar mensal 30 dias", use_container_width=True):
                if ativar_plano(selected_user, dias=MONTHLY_PLAN_DAYS, monthly_limit=MONTHLY_PLAN_LIMIT, plan_name="mensal"):
                    log_admin_activity(
                        st.session_state.user,
                        "ativar_plano_mensal",
                        selected_user,
                        f"old_plan={old_row.get('plan_name')} old_limit={old_row.get('monthly_limit')} -> new_plan=mensal limit={MONTHLY_PLAN_LIMIT}",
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

    with st.container(border=True):
        st.subheader("Seu plano de teste está ativo")
        st.write("Use os 3 orçamentos de teste para validar o fluxo. Para continuar sem limites, faça upgrade abaixo.")

    render_purchase_box(
        user,
        default_plan="mensal",
    )


def render_premium_app() -> None:
    user = st.session_state.user
    user_row = get_user(user) or {}
    admin_access = usuario_eh_admin(user)

    st.markdown(textwrap.dedent("""
        <div style="padding:2rem;background:linear-gradient(135deg,#111827,#050816);border-radius:22px;color:white;margin-bottom:1.25rem;">
            <h1 style="margin:0;">Sistema de Orçamento <span style="color:#f6d365;">Premium</span></h1>
            <p style="margin-top:.5rem;color:#cbd5e1;">Plataforma completa para criar orçamentos, exportar PDF e compartilhar via WhatsApp.</p>
        </div>
        """).strip(), unsafe_allow_html=True)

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

    with st.expander("Conta e segurança", expanded=False):
        render_account_security_panel()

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

            st.markdown(textwrap.dedent(f"""
                <div style="padding:1rem;border-radius:18px;background:linear-gradient(90deg, rgba(251,191,36,.16), rgba(17,24,39,.95));border:1px solid rgba(251,191,36,.35);font-size:1.2rem;font-weight:800;">
                    TOTAL FINAL: {format_brl(total)}
                </div>
                """).strip(), unsafe_allow_html=True)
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
    reset_token = _read_query_reset()
    if reset_token:
        render_reset_password_page(reset_token)

    if not st.session_state.logged:
        render_login()

    if not verificar_acesso(st.session_state.user):
        render_paywall()

    render_premium_app()


=======
import os
import textwrap
import re
import base64
import hashlib
import hmac
import json
import secrets
from datetime import datetime, timedelta
from io import BytesIO
from urllib.parse import quote as url_quote
from xml.sax.saxutils import escape

import pandas as pd
import streamlit as st
from psycopg2.extras import RealDictCursor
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
    create_reset_token,
    clear_reset_token,
    get_admin_summary,
    get_connection,
    get_quotes,
    get_user,
    get_user_by_reset_token,
    init_db,
    list_admin_activities,
    list_payments,
    list_users,
    login_user,
    log_admin_activity,
    save_quote,
    update_user_email,
    update_user_password,
)
from pagamento_mp import (
    mostrar_botao_pagamento,
    PLAN_PRESETS,
)

# =====================================================
# CONFIG
# =====================================================

MONTHLY_PLAN_DAYS = int(os.getenv("MONTHLY_PLAN_DAYS", "30"))
MONTHLY_PLAN_LIMIT = int(os.getenv("MONTHLY_PLAN_LIMIT", "60"))

# Mantém o checkout e o painel admin alinhados sem exigir mudança imediata no
# arquivo de pagamento. Como PLAN_PRESETS é um dict mutável importado por
# referência, a atualização abaixo também reflete em quem reutiliza o mesmo
# objeto em memória.
if isinstance(PLAN_PRESETS, dict) and "mensal" in PLAN_PRESETS and isinstance(PLAN_PRESETS["mensal"], dict):
    PLAN_PRESETS["mensal"] = {
        **PLAN_PRESETS["mensal"],
        "days": MONTHLY_PLAN_DAYS,
        "monthly_limit": MONTHLY_PLAN_LIMIT,
    }

st.set_page_config(
    page_title="Sistema de Orçamento Premium",
    page_icon="💼",
    layout="wide",
)

APP_URL = os.getenv("APP_URL", "https://orcamento-premium-prod.onrender.com").strip().rstrip("/")
LOGO_PATH = os.getenv("LOGO_PATH", "").strip()
QUOTE_VALIDITY_DAYS = int(os.getenv("QUOTE_VALIDITY_DAYS", "7"))
VIP_CODE_SECRET = (
    os.getenv("VIP_CODE_SECRET", APP_URL).strip()
    or "orcamento-premium-vip"
)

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
        "show_recovery": False,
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


def _read_query_reset() -> str:
    try:
        value = st.query_params.get("reset")
        if isinstance(value, (list, tuple)):
            return str(value[0]).strip() if value else ""
        return str(value).strip() if value else ""
    except Exception:
        return ""


def _clear_query_reset() -> None:
    try:
        if "reset" in st.query_params:
            del st.query_params["reset"]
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

def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("utf-8").rstrip("=")


def _b64url_decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def _get_user_email(username: str) -> str:
    username = (username or "").strip()
    if not username:
        return ""

    conn = None
    cur = None
    try:
        conn = get_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            """
            SELECT email
            FROM users
            WHERE username = %s
            LIMIT 1
            """,
            (username,),
        )
        row = cur.fetchone()
        return str(row.get("email") or "").strip() if row else ""
    except Exception:
        return ""
    finally:
        if cur is not None:
            cur.close()
        if conn is not None:
            conn.close()


def _find_user_by_email(email: str) -> dict | None:
    email = (email or "").strip().lower()
    if not email:
        return None

    conn = None
    cur = None
    try:
        conn = get_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            """
            SELECT
                username, password, role, premium, plan_name, plan_expires,
                monthly_limit, quotes_used_month, quotes_month_key,
                last_payment_id, created_at, updated_at,
                email, reset_token, reset_token_expires
            FROM users
            WHERE LOWER(email) = %s
            LIMIT 1
            """,
            (email,),
        )
        row = cur.fetchone()
        return dict(row) if row else None
    except Exception:
        return None
    finally:
        if cur is not None:
            cur.close()
        if conn is not None:
            conn.close()


def _gerar_link_redefinicao(username: str) -> str:
    username = (username or "").strip()
    if not username:
        return ""

    token = secrets.token_urlsafe(32)
    expires_at = (datetime.now() + timedelta(minutes=30)).isoformat(timespec="seconds")

    if not create_reset_token(username, token, expires_at):
        return ""

    return f"{APP_URL}?reset={token}"


def gerar_codigo_vip(
    plan_name: str,
    dias: int,
    monthly_limit: int,
    validade_minutos: int = 60,
) -> str:
    payload = {
        "plan_name": str(plan_name).strip().lower(),
        "days": int(dias),
        "monthly_limit": int(monthly_limit),
        "nonce": secrets.token_urlsafe(8),
        "exp": (
            datetime.now() + timedelta(minutes=int(validade_minutos))
        ).isoformat(timespec="seconds"),
    }

    raw = json.dumps(
        payload,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")

    signature = hmac.new(
        VIP_CODE_SECRET.encode("utf-8"),
        raw,
        hashlib.sha256,
    ).digest()

    return (
        f"VIP."
        f"{_b64url_encode(raw)}."
        f"{_b64url_encode(signature)}"
    )


def validar_codigo_vip(codigo: str) -> dict | None:
    codigo = (codigo or "").strip()

    if not codigo.startswith("VIP."):
        return None

    try:
        _, payload_part, signature_part = codigo.split(".", 2)

        raw = _b64url_decode(payload_part)
        signature = _b64url_decode(signature_part)

        expected = hmac.new(
            VIP_CODE_SECRET.encode("utf-8"),
            raw,
            hashlib.sha256,
        ).digest()

        if not hmac.compare_digest(expected, signature):
            return None

        payload = json.loads(raw.decode("utf-8"))

        exp = datetime.fromisoformat(
            str(payload.get("exp"))
        )

        if datetime.now() > exp:
            return None

        return payload

    except Exception:
        return None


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
    margin = 18 * mm

    def safe_str(value):
        return "" if value is None else str(value)

    def brl(value):
        try:
            return f"R$ {float(value):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        except Exception:
            return "R$ 0,00"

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

    def draw_centered_wrapped_text(text, center_x, top_y, max_width, font_name="Helvetica", font_size=10, leading=12, color=colors.white, max_lines=None):
        c.setFont(font_name, font_size)
        c.setFillColor(color)
        lines = wrap_text(text, font_name, font_size, max_width)
        if max_lines is not None:
            lines = lines[:max_lines]
        y = top_y
        for line in lines:
            c.drawCentredString(center_x, y, line)
            y -= leading
        return y

    def draw_background():
        c.setFillColor(colors.HexColor("#070B16"))
        c.rect(0, 0, width, height, fill=1, stroke=0)

    def draw_footer():
        c.setStrokeColor(colors.HexColor("#263247"))
        c.setLineWidth(0.6)
        c.line(margin, 16 * mm, width - margin, 16 * mm)
        c.setFont("Helvetica", 8)
        c.setFillColor(colors.HexColor("#94A3B8"))
        c.drawString(margin, 11 * mm, "Gerado automaticamente pelo Sistema de Orçamento Premium.")
        c.drawRightString(width - margin, 11 * mm, f"Emitido em {datetime.now().strftime('%d/%m/%Y %H:%M')}")

    def draw_logo():
        logo_path = safe_str(quote_data.get("logo_path", "")).strip()
        x = margin
        y = height - 78

        if logo_path and os.path.exists(logo_path):
            try:
                img = ImageReader(logo_path)
                c.drawImage(
                    img,
                    x,
                    y,
                    width=28 * mm,
                    height=15 * mm,
                    mask="auto",
                    preserveAspectRatio=True,
                    anchor="sw",
                )
                return
            except Exception:
                pass

        c.setFillColor(colors.HexColor("#F5D06D"))
        c.circle(x + 6, y + 6, 5.5, fill=1, stroke=0)
        c.setFillColor(colors.HexColor("#0B1020"))
        c.setFont("Helvetica-Bold", 6.8)
        c.drawCentredString(x + 6, y + 3.8, "SP")

    def draw_header():
        draw_background()

        c.setFillColor(colors.HexColor("#0E1528"))
        c.roundRect(14 * mm, height - 104, width - 28 * mm, 96, 18, fill=1, stroke=0)

        c.setStrokeColor(colors.HexColor("#F5D06D"))
        c.setLineWidth(1.2)
        c.line(margin, height - 107, width - margin, height - 107)

        draw_logo()

        title_x = 50 * mm
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.setFont("Helvetica-Bold", 22)
        c.drawString(title_x, height - 62, "ORÇAMENTO PREMIUM")

        c.setFont("Helvetica", 10)
        c.setFillColor(colors.HexColor("#D1D5DB"))
        c.drawString(title_x, height - 78, "Proposta profissional gerada automaticamente pelo SaaS")

        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.white)
        c.drawRightString(width - margin, height - 56, safe_str(quote_data.get("business_name", "Seu Negócio")))

        c.setFont("Helvetica", 9)
        c.setFillColor(colors.HexColor("#CBD5E1"))
        c.drawRightString(width - margin, height - 70, f"Cliente: {safe_str(quote_data.get('client_name', ''))}")
        c.drawRightString(width - margin, height - 84, f"WhatsApp: {safe_str(quote_data.get('whatsapp', ''))}")

    def draw_meta_cards(y):
        card_w = (width - (margin * 2) - 10) / 2
        card_h = 62

        x1 = margin
        c.setFillColor(colors.HexColor("#10192C"))
        c.setStrokeColor(colors.HexColor("#2D3A52"))
        c.roundRect(x1, y - card_h, card_w, card_h, 12, fill=1, stroke=1)

        cx1 = x1 + card_w / 2
        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawCentredString(cx1, y - 18, "Dados do cliente")

        c.setFont("Helvetica", 9)
        c.setFillColor(colors.white)
        c.drawCentredString(cx1, y - 34, f"Nome: {safe_str(quote_data.get('client_name', ''))}")
        c.drawCentredString(cx1, y - 48, f"Contato: {safe_str(quote_data.get('whatsapp', ''))}")

        x2 = x1 + card_w + 10
        c.setFillColor(colors.HexColor("#10192C"))
        c.setStrokeColor(colors.HexColor("#2D3A52"))
        c.roundRect(x2, y - card_h, card_w, card_h, 12, fill=1, stroke=1)

        cx2 = x2 + card_w / 2
        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawCentredString(cx2, y - 18, "Dados do orçamento")

        c.setFont("Helvetica", 9)
        c.setFillColor(colors.white)
        c.drawCentredString(cx2, y - 34, f"Data: {datetime.now().strftime('%d/%m/%Y')}")
        c.drawCentredString(cx2, y - 48, "Status: Aguardando aprovação")

        return y - card_h - 16

    def draw_validity_box(y):
        valid_until = safe_str(quote_data.get("valid_until", "")).strip()
        if not valid_until:
            valid_until = (datetime.now() + timedelta(days=QUOTE_VALIDITY_DAYS)).strftime("%d/%m/%Y")

        box_h = 42
        c.setFillColor(colors.HexColor("#0F172A"))
        c.setStrokeColor(colors.HexColor("#F5D06D"))
        c.roundRect(margin, y - box_h, width - 2 * margin, box_h, 10, fill=1, stroke=1)

        center_x = width / 2
        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawCentredString(center_x, y - 16, "Validade do orçamento")

        c.setFont("Helvetica", 9)
        c.setFillColor(colors.white)
        c.drawCentredString(center_x, y - 30, f"Válido até: {valid_until}")

        return y - box_h - 14

    def draw_table_header(y):
        c.setFillColor(colors.HexColor("#10192C"))
        c.setStrokeColor(colors.HexColor("#2D3A52"))
        c.roundRect(margin, y - 24, width - 2 * margin, 24, 8, fill=1, stroke=1)

        c.setFont("Helvetica-Bold", 9)
        c.setFillColor(colors.white)
        c.drawString(24, y - 15, "SERVIÇO")
        c.drawCentredString(width - 230, y - 15, "QTD")
        c.drawCentredString(width - 185, y - 15, "UNITÁRIO")
        c.drawCentredString(width - 110, y - 15, "TOTAL")

        return y - 30

    def draw_service_row(y, item, alt=False):
        serv = safe_str(item.get("servico", ""))
        qty = int(item.get("quantidade", 1) or 1)
        pu = float(item.get("preco_unitario", 0.0) or 0.0)
        total_item = float(item.get("total_item", qty * pu) or (qty * pu))

        service_left = margin + 8
        service_right = width - 2 * margin - 180
        service_center_x = (service_left + service_right) / 2

        service_lines = wrap_text(serv, "Helvetica", 9, service_right - service_left)
        row_h = max(22, 12 + (len(service_lines) - 1) * 10)

        bg = colors.HexColor("#0B1324") if not alt else colors.HexColor("#10192C")
        c.setFillColor(bg)
        c.setStrokeColor(colors.HexColor("#24344A"))
        c.roundRect(margin, y - row_h, width - 2 * margin, row_h, 6, fill=1, stroke=1)

        text_y = y - 12.5
        c.setFont("Helvetica", 9)
        c.setFillColor(colors.white)
        for line in service_lines[:2]:
            c.drawCentredString(service_center_x, text_y, line)
            text_y -= 9.5

        c.setFillColor(colors.HexColor("#E5E7EB"))
        c.drawCentredString(width - 230, y - 12.5, str(qty))
        c.drawCentredString(width - 185, y - 12.5, brl(pu))
        c.drawCentredString(width - 110, y - 12.5, brl(total_item))

        return y - row_h - 5

    def draw_summary_box(y):
        subtotal = float(quote_data.get("subtotal", 0.0) or 0.0)
        discount = float(quote_data.get("discount", 0.0) or 0.0)
        extra = float(quote_data.get("extra_fee", 0.0) or 0.0)
        total = float(quote_data.get("total", subtotal - discount + extra) or (subtotal - discount + extra))

        box_h = 92
        c.setFillColor(colors.HexColor("#10192C"))
        c.setStrokeColor(colors.HexColor("#F5D06D"))
        c.roundRect(margin, y - box_h, width - 2 * margin, box_h, 12, fill=1, stroke=1)

        left_x = margin + 12
        right_x = width - margin - 12

        c.setFont("Helvetica", 10)
        c.setFillColor(colors.HexColor("#CBD5E1"))
        c.drawString(left_x, y - 18, "Subtotal")
        c.drawRightString(right_x, y - 18, brl(subtotal))

        c.drawString(left_x, y - 34, "Desconto")
        c.drawRightString(right_x, y - 34, brl(discount))

        c.drawString(left_x, y - 50, "Taxa extra")
        c.drawRightString(right_x, y - 50, brl(extra))

        c.setStrokeColor(colors.HexColor("#24344A"))
        c.line(margin + 10, y - 60, width - margin - 10, y - 60)

        c.setFont("Helvetica-Bold", 13)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawString(left_x, y - 78, "TOTAL FINAL")
        c.drawRightString(right_x, y - 78, brl(total))

        return y - box_h - 16

    def draw_notes_and_signature_page():
        c.showPage()
        draw_background()

        notes = safe_str(quote_data.get("notes", "")).strip()
        if not notes:
            notes = "Este orçamento foi gerado automaticamente e poderá ser revisado antes da aprovação final."

        c.setFont("Helvetica-Bold", 18)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawCentredString(width / 2, height - 34 * mm, "OBSERVAÇÕES E ASSINATURA")

        box_w = width - 2 * margin
        box_h = 80
        box_x = margin
        box_y = height - 110 * mm

        c.setFillColor(colors.HexColor("#10192C"))
        c.setStrokeColor(colors.HexColor("#2D3A52"))
        c.roundRect(box_x, box_y, box_w, box_h, 14, fill=1, stroke=1)

        center_x = width / 2
        c.setFont("Helvetica-Bold", 12)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawCentredString(center_x, box_y + box_h - 18, "Observações")

        c.setFont("Helvetica", 10)
        c.setFillColor(colors.white)
        draw_centered_wrapped_text(
            notes,
            center_x,
            box_y + box_h - 35,
            box_w - 30,
            font_size=10,
            leading=12,
            color=colors.white,
            max_lines=4,
        )

        c.setFont("Helvetica-Bold", 12)
        c.setFillColor(colors.white)
        c.drawCentredString(center_x, 115, "Assinatura do responsável")

        c.setStrokeColor(colors.HexColor("#F5D06D"))
        c.line(center_x - 90, 100, center_x + 90, 100)

        c.setFont("Helvetica", 10)
        c.setFillColor(colors.white)
        c.drawCentredString(center_x, 78, "Nome: _______________________________")
        c.drawCentredString(center_x, 60, "Data: ____ / ____ / ______")

        c.setFont("Helvetica-Oblique", 8)
        c.setFillColor(colors.HexColor("#94A3B8"))
        c.drawCentredString(center_x, 40, "SaaS Orçamento Premium")

        draw_footer()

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

        preview_lines = wrap_text(str(row_item["servico"]), "Helvetica", 9, width - 2 * margin - 180)
        row_h = max(22, 12 + (len(preview_lines) - 1) * 10)

        if y - row_h < 90 * mm:
            draw_footer()
            c.showPage()
            draw_header()
            y = height - 122
            y = draw_table_header(y)

        y = draw_service_row(y, row_item, alt=alt)
        alt = not alt

    if y < 120 * mm:
        draw_footer()
        c.showPage()
        draw_header()
        y = height - 122

    y = draw_summary_box(y)
    draw_footer()

    draw_notes_and_signature_page()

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


def _render_plan_card(
    title: str,
    subtitle: str,
    description: str,
    value_text: str,
    days_text: str,
    limit_text: str,
) -> None:
    with st.container(border=True):
        st.subheader(title)
        st.caption(subtitle)

        c1, c2, c3 = st.columns(3)
        with c1:
            st.metric("Valor", value_text)
        with c2:
            st.metric("Duração", days_text)
        with c3:
            st.metric("Limite mensal", limit_text)

        st.write(description)


def render_plan_preview() -> None:
    st.markdown("### Planos disponíveis")

    c1, c2, c3 = st.columns(3)

    with c1:
        _render_plan_card(
            title=PLAN_PRESETS["teste"]["label"],
            subtitle="Plano de validação",
            description="Ideal para testar o app antes da assinatura.",
            value_text=format_brl(PLAN_PRESETS["teste"]["amount"]),
            days_text=f"{PLAN_PRESETS['teste']['days']} dias",
            limit_text=f"{PLAN_PRESETS['teste']['monthly_limit']} orçamentos",
        )

    with c2:
        _render_plan_card(
            title=PLAN_PRESETS["mensal"]["label"],
            subtitle="Uso recorrente",
            description="Perfeito para quem emite orçamentos com frequência.",
            value_text=format_brl(PLAN_PRESETS["mensal"]["amount"]),
            days_text=f"{PLAN_PRESETS['mensal']['days']} dias",
            limit_text=f"{PLAN_PRESETS['mensal']['monthly_limit']} orçamentos",
        )

    with c3:
        _render_plan_card(
            title=PLAN_PRESETS["premium"]["label"],
            subtitle="Alto volume",
            description="Mais liberdade, mais previsibilidade e experiência completa.",
            value_text=format_brl(PLAN_PRESETS["premium"]["amount"]),
            days_text=f"{PLAN_PRESETS['premium']['days']} dias",
            limit_text=f"{PLAN_PRESETS['premium']['monthly_limit']} orçamentos",
        )


# =====================================================
# RESET / SEGURANÇA
# =====================================================

def render_reset_password_page(reset_token: str) -> None:
    reset_token = (reset_token or "").strip()

    if not reset_token:
        return

    user_row = get_user_by_reset_token(reset_token)

    st.markdown(
        textwrap.dedent("""
        <div style="padding:2rem;background:#111827;border-radius:18px;color:white;margin-bottom:1.25rem;">
            <h1 style="margin:0;">Redefinir senha</h1>
            <p style="margin-top:.5rem;color:#cbd5e1;">Crie uma nova senha para continuar acessando sua conta.</p>
        </div>
        """).strip(),
        unsafe_allow_html=True,
    )

    if not user_row:
        st.error("Link inválido ou token não encontrado.")
        if st.button("Voltar ao login", use_container_width=True):
            _clear_query_reset()
            st.rerun()
        st.stop()

    expires_raw = str(user_row.get("reset_token_expires") or "").strip()
    try:
        expires_at = datetime.fromisoformat(expires_raw)
    except Exception:
        expires_at = None

    if not expires_at or datetime.now() > expires_at:
        clear_reset_token(str(user_row.get("username") or "").strip())
        st.error("Este link expirou. Gere um novo link de redefinição.")
        if st.button("Voltar ao login", use_container_width=True):
            _clear_query_reset()
            st.rerun()
        st.stop()

    st.info(f"Conta: {user_row.get('username')}")

    with st.container(border=True):
        with st.form("reset_password_form", clear_on_submit=False):
            new_password = st.text_input("Nova senha", type="password", placeholder="Digite a nova senha")
            confirm_password = st.text_input("Confirmar nova senha", type="password", placeholder="Repita a nova senha")
            submitted = st.form_submit_button("Salvar nova senha", use_container_width=True)

        if submitted:
            if not new_password.strip() or not confirm_password.strip():
                st.error("Preencha a nova senha e a confirmação.")
            elif new_password != confirm_password:
                st.error("As senhas não conferem.")
            elif len(new_password.strip()) < 4:
                st.error("A senha deve ter pelo menos 4 caracteres.")
            else:
                username = str(user_row.get("username") or "").strip()
                if update_user_password(username, new_password.strip()):
                    clear_reset_token(username)
                    _clear_query_reset()
                    st.success("Senha atualizada com sucesso. Faça login novamente.")
                    st.session_state.logged = False
                    st.session_state.user = ""
                    st.session_state.payment_url = ""
                    st.rerun()
                else:
                    st.error("Não foi possível atualizar a senha.")

    st.stop()


def render_account_security_panel() -> None:
    if not st.session_state.logged:
        return

    username = st.session_state.user
    current_email = _get_user_email(username)

    st.subheader("Conta e segurança")

    with st.container(border=True):
        c1, c2 = st.columns(2)

        with c1:
            st.markdown("#### Atualizar e-mail")
            new_email = st.text_input(
                "E-mail",
                value=current_email,
                placeholder="Digite seu e-mail",
                key="security_new_email",
            )
            if st.button("Salvar e-mail", use_container_width=True):
                if not new_email.strip():
                    st.error("Informe um e-mail válido.")
                elif update_user_email(username, new_email.strip()):
                    st.success("E-mail atualizado com sucesso.")
                else:
                    st.error("Não foi possível atualizar o e-mail.")

        with c2:
            st.markdown("#### Trocar senha")
            with st.form("change_password_form", clear_on_submit=False):
                current_password = st.text_input("Senha atual", type="password", key="security_current_password")
                new_password = st.text_input("Nova senha", type="password", key="security_new_password")
                confirm_password = st.text_input("Confirmar nova senha", type="password", key="security_confirm_password")
                submitted = st.form_submit_button("Trocar senha", use_container_width=True)

            if submitted:
                if not current_password.strip() or not new_password.strip() or not confirm_password.strip():
                    st.error("Preencha a senha atual, a nova senha e a confirmação.")
                elif new_password != confirm_password:
                    st.error("As senhas novas não conferem.")
                elif login_user(username, current_password.strip()) is None:
                    st.error("Senha atual incorreta.")
                elif len(new_password.strip()) < 4:
                    st.error("A nova senha deve ter pelo menos 4 caracteres.")
                else:
                    if update_user_password(username, new_password.strip()):
                        st.success("Senha alterada com sucesso.")
                    else:
                        st.error("Não foi possível alterar a senha.")


# =====================================================
# LOGIN
# =====================================================

def render_login() -> None:
    st.markdown(
        textwrap.dedent("""
        <div style="padding:2rem;background:#111827;border-radius:18px;color:white;margin-bottom:1.25rem;">
            <h1 style="margin:0;">Sistema de Orçamento <span style="color:#f6d365;">Premium</span></h1>
            <p style="margin-top:.5rem;color:#cbd5e1;">Entre para criar orçamentos, gerar PDF e enviar via WhatsApp.</p>
        </div>
        """).strip(),
        unsafe_allow_html=True,
    )

    auth_mode = st.radio(
        "Acesso",
        ["Entrar", "Cadastrar"],
        horizontal=True,
        key="auth_mode_radio",
    )

    if auth_mode == "Cadastrar":
        st.caption("Cadastro com e-mail para suporte, recuperação e segurança da conta.")

        username = st.text_input("Usuário", placeholder="Digite seu usuário", key="register_username")
        email = st.text_input("E-mail", placeholder="Digite seu e-mail", key="register_email")
        password = st.text_input("Senha", type="password", placeholder="Digite sua senha", key="register_password")

        col1, col2 = st.columns(2)

        with col1:
            if st.button("Criar conta", use_container_width=True):
                if not username.strip() or not email.strip() or not password.strip():
                    st.error("Preencha usuário, e-mail e senha.")
                else:
                    ok = create_user(username.strip(), password.strip())
                    if ok:
                        email_ok = update_user_email(username.strip(), email.strip())
                        if email_ok:
                            st.success("Conta criada com sucesso.")
                        else:
                            st.warning("Conta criada, mas o e-mail não pôde ser salvo.")
                    else:
                        st.error("Usuário já existe ou houve erro.")

        with col2:
            st.markdown(
                textwrap.dedent("""
                <div style="padding:1rem;background:rgba(17,24,39,.8);border-radius:14px;border:1px solid rgba(255,255,255,.08);color:#cbd5e1;">
                    <b>Dica:</b> use um e-mail válido para recuperar a senha depois.
                </div>
                """).strip(),
                unsafe_allow_html=True,
            )

    else:
        username = st.text_input("Usuário", placeholder="Digite seu usuário", key="login_username")
        password = st.text_input("Senha", type="password", placeholder="Digite sua senha", key="login_password")

        col1, col2 = st.columns(2)

        with col1:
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
            if st.button("Esqueci minha senha", use_container_width=True):
                st.session_state.show_recovery = not st.session_state.show_recovery

    if st.session_state.show_recovery and auth_mode == "Entrar":
        st.divider()
        st.subheader("Recuperar senha")

        with st.container(border=True):
            st.write("Digite seu e-mail cadastrado ou seu usuário para gerar o link de redefinição.")
            recovery_email = st.text_input(
                "E-mail cadastrado",
                placeholder="Digite o e-mail da conta",
                key="recovery_email",
            )
            recovery_username = st.text_input(
                "Usuário cadastrado",
                placeholder="Digite o usuário da conta",
                key="recovery_username",
            )

            if st.button("Gerar link de redefinição", use_container_width=True):
                target_user = None

                if recovery_username.strip():
                    target_user = get_user(recovery_username.strip())
                elif recovery_email.strip():
                    target_user = _find_user_by_email(recovery_email.strip())

                if not target_user:
                    st.error("Usuário ou e-mail não encontrado.")
                else:
                    reset_link = _gerar_link_redefinicao(str(target_user.get("username") or "").strip())
                    if reset_link:
                        st.success("Link de redefinição gerado com sucesso.")
                        st.code(reset_link, language="text")
                        st.link_button("Abrir link de redefinição", reset_link, use_container_width=True)
                    else:
                        st.error("Não foi possível gerar o link de redefinição.")

    st.stop()


# =====================================================
# PAYWALL
# =====================================================

def render_purchase_box(
    user: str,
    default_plan: str = "mensal",
) -> None:

    st.markdown("### Comprar acesso")

    plan_keys = list(PLAN_PRESETS.keys())

    default_index = (
        plan_keys.index(default_plan)
        if default_plan in plan_keys
        else 1
    )

    selected_plan = st.selectbox(
        "Escolha o plano",
        plan_keys,
        index=default_index,
        format_func=lambda p:
            f"{PLAN_PRESETS[p]['label']} — "
            f"{format_brl(PLAN_PRESETS[p]['amount'])}",
        key=f"purchase_plan_{user}",
    )

    cfg = PLAN_PRESETS[selected_plan]

    with st.container(border=True):
        st.subheader(cfg["label"])

        col1, col2, col3 = st.columns(3)

        with col1:
            st.metric("Valor", format_brl(cfg["amount"]))
        with col2:
            st.metric("Duração", f"{cfg['days']} dias")
        with col3:
            st.metric("Limite mensal", f"{cfg['monthly_limit']} orçamentos")

        st.write("")

        if selected_plan == "teste":
            st.info("Plano ideal para testar o sistema.")
        elif selected_plan == "mensal":
            st.info("Plano recomendado para uso profissional.")
        elif selected_plan == "premium":
            st.info("Plano com acesso praticamente ilimitado.")

    mostrar_botao_pagamento(
        user,
        plan_name=selected_plan,
        amount=cfg["amount"],
    )


def render_paywall() -> None:
    user = st.session_state.user
    access_ok = verificar_acesso(user)
    user_row = get_user(user) or {}
    plan_name = str(user_row.get("plan_name") or "teste").lower()

    st.markdown(
        textwrap.dedent("""
        <div style="padding:2rem;background:#0b1220;border-radius:22px;color:white;margin-bottom:1rem;">
            <h1 style="margin:0;">🔒 Acesso Premium</h1>
            <p style="margin-top:.75rem;color:#cbd5e1;">Seu acesso está bloqueado. Ative sua assinatura para continuar.</p>
        </div>
        """).strip(),
        unsafe_allow_html=True,
    )

    render_plan_preview()

    with st.container(border=True):
        st.write(f"**Usuário atual:** {escape(user)}")
        st.write(f"**Status:** {'Plano ativo' if access_ok else 'Plano expirado ou não ativado'}")
        st.write(f"**Plano:** {escape(str(user_row.get('plan_name') or 'teste')).title()}")
        st.write(f"**Limite mensal:** {int(user_row.get('monthly_limit') or 0)}")

    c1, c2 = st.columns([1, 1])

    with c1:
        with st.container(border=True):
            st.subheader("Já possui um código?")
            st.write("Digite o código de ativação para liberar seu plano imediatamente.")

        codigo = st.text_input(
            "Código de ativação",
            placeholder="Ex: VIP.xxxxxxxxx",
            key="activation_code",
        )

        if st.button("🚀 Ativar plano", use_container_width=True):
            payload = validar_codigo_vip(codigo)

            if payload:
                if ativar_plano(
                    user,
                    dias=int(payload["days"]),
                    monthly_limit=int(payload["monthly_limit"]),
                    plan_name=str(payload["plan_name"]),
                ):
                    st.success("Plano ativado com sucesso.")
                    st.rerun()
                else:
                    st.error("Não foi possível ativar o plano.")
            else:
                st.error("Código inválido ou expirado.")

    with c2:
        with st.container(border=True):
            st.subheader("Comprar agora")
            st.write("Pagamento rápido para liberar acesso premium.")

        render_purchase_box(
            user,
            default_plan="mensal",
        )

    if plan_name == "teste" and not usuario_eh_admin(user):
        st.info(
            "Seu plano de teste já está liberado. "
            "Quando quiser ampliar os limites, use a opção de compra acima."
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
    c1.metric("Usuários", int(summary.get("total_users", 0) or 0))
    c2.metric("Premium ativos", int(summary.get("premium_users", 0) or 0))
    c3.metric("Pagamentos aprovados", int(summary.get("approved_payments", 0) or 0))
    c4.metric("Orçamentos gerados", int(summary.get("total_quotes", 0) or 0))

    st.markdown("### Planos")
    plan_counts = summary.get("plan_counts", {}) or {}
    if plan_counts:
        plan_items = sorted(
            plan_counts.items(),
            key=lambda item: (-int(item[1]), str(item[0]).lower()),
        )
        cols = st.columns(min(len(plan_items), 4))
        for idx, (plan_name, count) in enumerate(plan_items):
            with cols[idx % len(cols)]:
                st.metric(str(plan_name).title(), int(count))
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
        available_plans.extend(
            sorted(
                {
                    str(x).strip().lower()
                    for x in users_df["plan_name"].fillna("")
                    if str(x).strip()
                }
            )
        )
    plan_filter = filter_cols[2].selectbox("Plano", available_plans)

    sort_filter = filter_cols[3].selectbox(
        "Ordenar por",
        ["Mais recentes", "Expira mais perto", "Nome (A-Z)"],
    )

    if users_df.empty:
        st.warning("Nenhum usuário encontrado.")
        return

    df = users_df.copy()

    for col in [
        "username",
        "role",
        "plan_name",
        "plan_expires",
        "last_payment_id",
        "quotes_month_key",
        "created_at",
        "updated_at",
    ]:
        if col not in df.columns:
            df[col] = ""

    for col in ["premium", "monthly_limit", "quotes_used_month"]:
        if col not in df.columns:
            df[col] = 0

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
    display_df = df[
        [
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
    ].copy()

    display_df = display_df.rename(
        columns={
            "username": "Usuário",
            "role": "Perfil",
            "premium": "Ativo",
            "plan_name": "Plano",
            "plan_expires": "Vence em",
            "monthly_limit": "Limite mensal",
            "quotes_used_month": "Usados no mês",
            "quotes_month_key": "Mês",
            "last_payment_id": "Último pagamento",
            "created_at": "Criado em",
            "updated_at": "Atualizado em",
        }
    )

    for col in ["Vence em", "Criado em", "Atualizado em"]:
        if col in display_df.columns:
            display_df[col] = display_df[col].astype(str).str.slice(0, 10)

    if "Ativo" in display_df.columns:
        display_df["Ativo"] = display_df["Ativo"].replace({1: "Sim", 0: "Não", True: "Sim", False: "Não"})

    st.dataframe(display_df, use_container_width=True, hide_index=True)

    st.divider()
    st.markdown("### Ações manuais")

    st.divider()

    st.markdown("### Gerar código VIP")

    vip_cols = st.columns([1.2, 1, 1, 1])

    with vip_cols[0]:
        vip_plan = st.selectbox(
            "Plano",
            list(PLAN_PRESETS.keys()),
            key="vip_admin_plan",
        )

    vip_cfg = PLAN_PRESETS[vip_plan]

    with vip_cols[1]:
        vip_days = st.number_input(
            "Dias",
            min_value=1,
            value=int(vip_cfg["days"]),
            step=1,
            key="vip_admin_days",
        )

    with vip_cols[2]:
        vip_limit = st.number_input(
            "Limite mensal",
            min_value=1,
            value=int(vip_cfg["monthly_limit"]),
            step=1,
            key="vip_admin_limit",
        )

    with vip_cols[3]:
        vip_validity = st.number_input(
            "Validade (min)",
            min_value=5,
            value=60,
            step=5,
            key="vip_admin_validity",
        )

    if st.button("Gerar código VIP", use_container_width=True):
        st.session_state["generated_vip_code"] = gerar_codigo_vip(
            vip_plan,
            int(vip_days),
            int(vip_limit),
            int(vip_validity),
        )

        st.session_state["generated_vip_meta"] = {
            "plan_name": vip_plan,
            "days": int(vip_days),
            "monthly_limit": int(vip_limit),
        }

    if st.session_state.get("generated_vip_code"):
        st.code(
            st.session_state["generated_vip_code"],
            language="text",
        )

        meta = st.session_state.get("generated_vip_meta", {})
        st.caption(
            f"Plano: {str(meta.get('plan_name', '')).title()} • "
            f"Dias: {meta.get('days')} • "
            f"Limite: {meta.get('monthly_limit')}"
        )

    user_options = df["username"].tolist()
    if user_options:
        selected_user = st.selectbox("Selecionar usuário", user_options)

        old_row = get_user(selected_user) or {}
        action_cols = st.columns(3)

        with action_cols[0]:
            if st.button("Ativar mensal 30 dias", use_container_width=True):
                if ativar_plano(selected_user, dias=MONTHLY_PLAN_DAYS, monthly_limit=MONTHLY_PLAN_LIMIT, plan_name="mensal"):
                    log_admin_activity(
                        st.session_state.user,
                        "ativar_plano_mensal",
                        selected_user,
                        f"old_plan={old_row.get('plan_name')} old_limit={old_row.get('monthly_limit')} -> new_plan=mensal limit={MONTHLY_PLAN_LIMIT}",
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

    with st.container(border=True):
        st.subheader("Seu plano de teste está ativo")
        st.write("Use os 3 orçamentos de teste para validar o fluxo. Para continuar sem limites, faça upgrade abaixo.")

    render_purchase_box(
        user,
        default_plan="mensal",
    )


def render_premium_app() -> None:
    user = st.session_state.user
    user_row = get_user(user) or {}
    admin_access = usuario_eh_admin(user)

    st.markdown(textwrap.dedent("""
        <div style="padding:2rem;background:linear-gradient(135deg,#111827,#050816);border-radius:22px;color:white;margin-bottom:1.25rem;">
            <h1 style="margin:0;">Sistema de Orçamento <span style="color:#f6d365;">Premium</span></h1>
            <p style="margin-top:.5rem;color:#cbd5e1;">Plataforma completa para criar orçamentos, exportar PDF e compartilhar via WhatsApp.</p>
        </div>
        """).strip(), unsafe_allow_html=True)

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

    with st.expander("Conta e segurança", expanded=False):
        render_account_security_panel()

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

            st.markdown(textwrap.dedent(f"""
                <div style="padding:1rem;border-radius:18px;background:linear-gradient(90deg, rgba(251,191,36,.16), rgba(17,24,39,.95));border:1px solid rgba(251,191,36,.35);font-size:1.2rem;font-weight:800;">
                    TOTAL FINAL: {format_brl(total)}
                </div>
                """).strip(), unsafe_allow_html=True)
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
    reset_token = _read_query_reset()
    if reset_token:
        render_reset_password_page(reset_token)

    if not st.session_state.logged:
        render_login()

    if not verificar_acesso(st.session_state.user):
        render_paywall()

    render_premium_app()


>>>>>>> 5fe7d92c583b7d119e422e0dbdddb65a990edbe4
main()