import re
from datetime import datetime, timedelta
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

from billing import (
    ativar_plano,
    expirar_plano,
    verificar_acesso,
    usuario_eh_admin,
    pode_criar_orcamento,
)
from db import (
    create_user,
    get_quotes,
    get_user,
    init_db,
    login_user,
    save_quote,
    log_admin_activity,
    list_admin_activities,
    get_admin_summary,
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
    story.append(Paragraph("Documento gerado automaticamente pelo sistema.", subtitle_style))
    story.append(Spacer(1, 6))

    story.append(Paragraph(f"<b>Negócio:</b> {escape(quote['business_name'])}", normal_style))
    story.append(Paragraph(f"<b>Cliente:</b> {escape(quote['client_name'])}", normal_style))
    story.append(Paragraph(f"<b>WhatsApp:</b> {escape(quote['whatsapp'])}", normal_style))
    story.append(Paragraph(f"<b>Data:</b> {escape(quote['created_at'])}", normal_style))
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

    table = Table(table_data, colWidths=[82 * mm, 18 * mm, 36 * mm, 34 * mm], repeatRows=1)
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
                ("LEADING", (0, 0), (-1, -1), 11),
                ("BOTTOMPADDING", (0, 0), (-1, 0), 8),
                ("TOPPADDING", (0, 0), (-1, 0), 8),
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

    resumo_table = Table(resumo, colWidths=[45 * mm, 40 * mm])
    resumo_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -2), colors.HexColor("#F9FAFB")),
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#111827")),
                ("TEXTCOLOR", (0, -1), (-1, -1), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D1D5DB")),
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )

    story.append(resumo_table)
    story.append(Spacer(1, 12))
    story.append(
        Paragraph(
            "Obrigado pela preferência. Este orçamento foi gerado no Sistema de Orçamento Premium.",
            subtitle_style,
        )
    )

    doc.build(story)
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes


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

    st.session_state.auth_mode = st.radio(
        "Acesso",
        ["Entrar", "Cadastrar"],
        horizontal=True,
        key="auth_mode_radio",
    )

    username = st.text_input("Usuário", placeholder="Digite seu usuário", key="login_username")
    password = st.text_input("Senha", type="password", placeholder="Digite sua senha", key="login_password")

    col1, col2 = st.columns(2)

    with col1:
        if st.session_state.auth_mode == "Cadastrar":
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

def limpar_formulario_servico() -> None:
    st.session_state.service_desc = ""
    st.session_state.service_qty = 1
    st.session_state.service_price = 0.0


def adicionar_servico() -> None:
    if not st.session_state.service_desc.strip():
        st.error("Informe a descrição do serviço.")
        return

    st.session_state.services.append(
        {
            "servico": st.session_state.service_desc.strip(),
            "quantidade": int(st.session_state.service_qty),
            "preco_unitario": float(st.session_state.service_price),
        }
    )

    limpar_formulario_servico()
    st.rerun()


def render_admin_panel() -> None:
    from billing import ativar_plano, expirar_plano, tornar_admin, tornar_usuario_comum

    summary = get_admin_summary()
    users_raw = list_admin_activities(0)  # só para garantir carregamento do módulo, ignorado
    users_raw = []
    payments_raw = []

    from db import list_payments, list_users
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

    st.dataframe(
        display_df,
        use_container_width=True,
        hide_index=True,
    )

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
        st.dataframe(
            payments_df[pay_cols],
            use_container_width=True,
            hide_index=True,
        )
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

        if not act_df.empty:
            activity_user_options = sorted({str(x) for x in act_df["actor_username"].fillna("").tolist() if str(x).strip()})
            if activity_user_options:
                st.caption("Ações registradas por administrador com data, alvo e detalhes.")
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

            st.subheader("Adicionar serviço")
            st.text_input(
                "Descrição do serviço",
                placeholder="Ex.: Extensão de cílios",
                key="service_desc",
            )
            st.number_input("Quantidade", min_value=1, step=1, key="service_qty")
            st.number_input("Preço unitário", min_value=0.0, step=10.0, key="service_price")

            st.button("➕ Adicionar serviço", on_click=adicionar_servico)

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

                    st.session_state.last_quote = {
                        "quote_id": quote_id,
                        "business_name": business_name.strip(),
                        "client_name": client_name.strip(),
                        "whatsapp": whatsapp.strip(),
                        "services": [dict(item) for item in st.session_state.services],
                        "discount": float(desconto),
                        "extra_fee": float(taxa_extra),
                        "subtotal": float(subtotal),
                        "total": float(total),
                        "created_at": datetime.now().isoformat(timespec="seconds"),
                    }
                    st.success(f"Orçamento gerado com sucesso. ID #{quote_id}")

            if st.session_state.last_quote:
                quote = st.session_state.last_quote
                pdf_bytes = gerar_pdf_bytes(quote)
                pdf_name = (
                    f"orcamento_{sanitize_filename(quote['client_name'])}_"
                    f"{sanitize_filename(quote['created_at'])}.pdf"
                )

                st.download_button(
                    "📥 Baixar PDF",
                    data=pdf_bytes,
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