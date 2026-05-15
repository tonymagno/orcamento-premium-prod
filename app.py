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
from pagamento_mp import mostrar_botao_pagamento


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

def init_state() -> None:
    defaults = {
        "logged": False,
        "user": "",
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
    }

    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


init_state()
    if "user" in st.query_params:

        usuario_url = st.query_params["user"]

        if usuario_url:

            st.session_state.logged = True
            st.session_state.user = usuario_url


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


def calcular_total(services: list[dict], desconto: float, taxa_extra: float):
    subtotal = sum(
        float(item["quantidade"]) * float(item["preco_unitario"])
        for item in services
    )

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
            f"- {item['servico']} | "
            f"Qtd: {item['quantidade']} | "
            f"{format_brl(item['preco_unitario'])} | "
            f"{format_brl(total_item)}"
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

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "TitlePremium",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=20,
        leading=24,
        textColor=colors.HexColor("#111827"),
        spaceAfter=8,
    )

    subtitle_style = ParagraphStyle(
        "SubtitlePremium",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=10,
        leading=14,
        textColor=colors.HexColor("#374151"),
        spaceAfter=6,
    )

    normal_style = ParagraphStyle(
        "NormalPremium",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=9,
        leading=12,
        textColor=colors.HexColor("#111827"),
    )

    story = []

    story.append(Paragraph("ORÇAMENTO PREMIUM", title_style))

    story.append(
        Paragraph(
            "Documento gerado automaticamente pelo sistema.",
            subtitle_style,
        )
    )

    story.append(Spacer(1, 6))

    story.append(
        Paragraph(
            f"<b>Negócio:</b> {escape(quote['business_name'])}",
            normal_style,
        )
    )

    story.append(
        Paragraph(
            f"<b>Cliente:</b> {escape(quote['client_name'])}",
            normal_style,
        )
    )

    story.append(
        Paragraph(
            f"<b>WhatsApp:</b> {escape(quote['whatsapp'])}",
            normal_style,
        )
    )

    story.append(
        Paragraph(
            f"<b>Data:</b> {escape(quote['created_at'])}",
            normal_style,
        )
    )

    story.append(Spacer(1, 10))

    table_data = [
        [
            Paragraph("<b>Serviço</b>", normal_style),
            Paragraph("<b>Qtd</b>", normal_style),
            Paragraph("<b>Preço unit.</b>", normal_style),
            Paragraph("<b>Total</b>", normal_style),
        ]
    ]

    for item in quote["services"]:
        total_item = float(item["quantidade"]) * float(item["preco_unitario"])

        table_data.append(
            [
                Paragraph(escape(str(item["servico"])), normal_style),
                Paragraph(str(item["quantidade"]), normal_style),
                Paragraph(format_brl(item["preco_unitario"]), normal_style),
                Paragraph(format_brl(total_item), normal_style),
            ]
        )

    table = Table(
        table_data,
        colWidths=[82 * mm, 18 * mm, 36 * mm, 34 * mm],
        repeatRows=1,
    )

    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#111827")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D1D5DB")),
                ("BACKGROUND", (0, 1), (-1, -1), colors.white),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
            ]
        )
    )

    story.append(table)

    story.append(Spacer(1, 12))

    resumo = [
        ["Subtotal", format_brl(quote["subtotal"])],
        ["Desconto", format_brl(quote["discount"])],
        ["Taxa extra", format_brl(quote["extra_fee"])],
        ["TOTAL FINAL", format_brl(quote["total"])],
    ]

    resumo_table = Table(
        resumo,
        colWidths=[45 * mm, 40 * mm],
    )

    resumo_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -2), colors.HexColor("#F9FAFB")),
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#111827")),
                ("TEXTCOLOR", (0, -1), (-1, -1), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D1D5DB")),
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
            ]
        )
    )

    story.append(resumo_table)

    doc.build(story)

    pdf_bytes = buffer.getvalue()

    buffer.close()

    return pdf_bytes


def aplicar_css():
    st.markdown(
        """
        <style>

        html, body, [class*="css"] {
            background: radial-gradient(circle at top, #111827 0%, #050816 55%, #02030a 100%);
            color: white;
        }

        .block-container {
            max-width: 1400px;
            padding-top: 1.25rem;
        }

        .hero {
            background: linear-gradient(135deg, rgba(17,24,39,0.95), rgba(2,6,23,0.95));
            border: 1px solid rgba(251,191,36,0.25);
            border-radius: 28px;
            padding: 2rem;
            margin-bottom: 1.5rem;
        }

        .gold {
            color: #f6d365;
        }

        .total-box {
            background: linear-gradient(90deg, rgba(251,191,36,0.16), rgba(17,24,39,0.95));
            border: 1px solid rgba(251,191,36,0.35);
            border-radius: 20px;
            padding: 1.25rem;
            font-size: 1.2rem;
            font-weight: 800;
        }

        .card-soft {
            background: rgba(15,23,42,0.75);
            border: 1px solid rgba(255,255,255,0.08);
            border-radius: 20px;
            padding: 1rem;
            margin-bottom: 1rem;
        }

        .stButton button {
            border-radius: 14px;
            font-weight: 700;
        }

        </style>
        """,
        unsafe_allow_html=True,
    )


# =====================================================
# LOGIN
# =====================================================

def render_login():

    st.markdown(
        """
        <div class="hero">
            <h1>
                Sistema de Orçamento
                <span class="gold">Premium</span>
            </h1>

            <div style="color:#cbd5e1;font-size:18px;margin-top:10px;">
                Plataforma profissional para orçamentos,
                PDF e WhatsApp.
        </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    modo = st.radio(
        "Acesso",
        ["Entrar", "Cadastrar"],
        horizontal=True,
    )

    username = st.text_input("Usuário")
    password = st.text_input("Senha", type="password")

    if modo == "Cadastrar":

        if st.button("Criar conta", use_container_width=True):

            ok = create_user(username, password)

            if ok:
                st.success("Conta criada.")
            else:
                st.error("Usuário já existe.")

    else:

        if st.button("Entrar", use_container_width=True):

            user = login_user(username, password)

            if user:
                st.session_state.logged = True
                st.session_state.user = username

                st.query_params["user"] = username
            else:
                st.error("Login inválido.")

    st.stop()


# =====================================================
# PAYWALL
# =====================================================

def render_paywall():

    user = st.session_state.user

    st.markdown(
        """
        <div class="hero">
            <h1>🔒 Acesso Premium</h1>
            <p>
                Seu acesso está bloqueado.
                Ative sua assinatura.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown(
        f"""
        <div class="card-soft">
            <b>Usuário:</b> {escape(user)}
        </div>
        """,
        unsafe_allow_html=True,
    )

    codigo = st.text_input(
        "Digite seu código de ativação",
        placeholder="Ex: VIP123",
    )

    col1, col2 = st.columns(2)

    with col1:

        if st.button("🚀 Ativar plano", use_container_width=True):

            if codigo.strip().upper() == "VIP123":

                ok = ativar_plano(user, dias=30)

                if ok:
                    st.success("Plano ativado.")
                    st.rerun()

            else:
                st.error("Código inválido.")

    with col2:

        mostrar_botao_pagamento(user)

    st.stop()


# =====================================================
# SERVIÇOS
# =====================================================

def adicionar_servico():

    if not st.session_state.service_desc.strip():
        st.error("Informe o serviço.")
        return

    st.session_state.services.append(
        {
            "servico": st.session_state.service_desc,
            "quantidade": st.session_state.service_qty,
            "preco_unitario": st.session_state.service_price,
        }
    )

    st.session_state.service_desc = ""
    st.session_state.service_qty = 1
    st.session_state.service_price = 0.0

    st.rerun()


# =====================================================
# APP PREMIUM
# =====================================================

def render_premium_app():

    user = st.session_state.user

    st.markdown(
        """
        <div class="hero">
            <h1>
                Sistema de Orçamento
                <span class="gold">Premium</span>
            </h1>
        </div>
        """,
        unsafe_allow_html=True,
    )

    col_top_1, col_top_2 = st.columns([4, 1])

    with col_top_2:

        st.write(f"Usuário: {user}")

        if st.button("Sair", use_container_width=True):

            st.session_state.logged = False
            st.session_state.user = ""

            st.rerun()

    left, right = st.columns([1.35, 1])

    with left:

        st.subheader("Dados")

        business_name = st.text_input(
            "Nome do negócio",
            key="business_name",
        )

        client_name = st.text_input(
            "Cliente",
            key="client_name",
        )

        whatsapp = st.text_input(
            "WhatsApp",
            key="whatsapp",
        )

        st.subheader("Adicionar serviço")

        st.text_input(
            "Descrição",
            key="service_desc",
        )

        st.number_input(
            "Quantidade",
            min_value=1,
            step=1,
            key="service_qty",
        )

        st.number_input(
            "Preço unitário",
            min_value=0.0,
            step=10.0,
            key="service_price",
        )

        st.button(
            "➕ Adicionar serviço",
            on_click=adicionar_servico,
        )

        st.subheader("Serviços")

        if st.session_state.services:

            remover = None

            for idx, item in enumerate(st.session_state.services):

                c1, c2, c3, c4, c5 = st.columns([4,1,1,1,0.7])

                c1.write(item["servico"])

                c2.write(item["quantidade"])

                c3.write(format_brl(item["preco_unitario"]))

                total_item = (
                    float(item["quantidade"])
                    * float(item["preco_unitario"])
                )

                c4.write(format_brl(total_item))

                if c5.button("🗑️", key=f"remove_{idx}"):

                    remover = idx

            if remover is not None:

                st.session_state.services.pop(remover)

                st.rerun()

        else:

            st.info("Nenhum serviço.")

    with right:

        st.subheader("Resumo")

        desconto = st.number_input(
            "Desconto",
            min_value=0.0,
            step=1.0,
            key="discount",
        )

        taxa_extra = st.number_input(
            "Taxa extra",
            min_value=0.0,
            step=1.0,
            key="extra_fee",
        )

        subtotal, total = calcular_total(
            st.session_state.services,
            desconto,
            taxa_extra,
        )

        st.markdown(
            f"""
            <div class="total-box">
                TOTAL FINAL: {format_brl(total)}
            </div>
            """,
            unsafe_allow_html=True,
        )

        if st.button("📄 Gerar orçamento", use_container_width=True):

            if not business_name.strip():

                st.error("Informe o negócio.")

            elif not client_name.strip():

                st.error("Informe o cliente.")

            elif not whatsapp.strip():

                st.error("Informe o WhatsApp.")

            elif not st.session_state.services:

                st.error("Adicione serviços.")

            else:

                quote_id = save_quote(
                    username=user,
                    client_name=client_name,
                    total=total,
                )

                quote = {
                    "quote_id": quote_id,
                    "business_name": business_name,
                    "client_name": client_name,
                    "whatsapp": whatsapp,
                    "services": st.session_state.services,
                    "discount": desconto,
                    "extra_fee": taxa_extra,
                    "subtotal": subtotal,
                    "total": total,
                    "created_at": datetime.now().isoformat(timespec="seconds"),
                }

                st.session_state.last_quote = quote

                st.success("Orçamento criado.")

        if st.session_state.last_quote:

            quote = st.session_state.last_quote

            pdf_bytes = gerar_pdf_bytes(quote)

            nome_pdf = (
                f"orcamento_"
                f"{sanitize_filename(quote['client_name'])}.pdf"
            )

            st.download_button(
                "📥 Baixar PDF",
                data=pdf_bytes,
                file_name=nome_pdf,
                mime="application/pdf",
                use_container_width=True,
            )

            wa_link = gerar_link_whatsapp(quote)

            if wa_link:

                st.link_button(
                    "📲 Enviar WhatsApp",
                    wa_link,
                    use_container_width=True,
                )

    st.divider()

    st.subheader("Histórico")

    historico = get_quotes(user, limit=10)

    if historico:

        df = pd.DataFrame(historico)

        st.dataframe(
            df,
            use_container_width=True,
            hide_index=True,
        )

    else:

        st.info("Sem histórico.")


# =====================================================
# MAIN
# =====================================================

aplicar_css()

if not st.session_state.logged:
    render_login()

if not verificar_acesso(st.session_state.user):
    render_paywall()

render_premium_app()