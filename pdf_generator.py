from io import BytesIO
from datetime import datetime, timedelta
import os

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.graphics.barcode import qr
from reportlab.graphics import renderPDF
from reportlab.graphics.shapes import Drawing
from reportlab.lib.utils import ImageReader


def generate_pdf(quote_data):
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4

    margin = 18 * mm
    APP_URL = "https://orcamento-premium-prod.onrender.com"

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

    def footer():
        c.setStrokeColor(colors.HexColor("#263247"))
        c.setLineWidth(0.6)
        c.line(margin, 16 * mm, width - margin, 16 * mm)
        c.setFont("Helvetica", 8)
        c.setFillColor(colors.HexColor("#94A3B8"))
        c.drawString(margin, 11 * mm, "Gerado automaticamente pelo Sistema de Orçamento Premium.")
        c.drawRightString(width - margin, 11 * mm, f"Emitido em {datetime.now().strftime('%d/%m/%Y %H:%M')}")

    def page_bg():
        c.setFillColor(colors.HexColor("#070B16"))
        c.rect(0, 0, width, height, fill=1, stroke=0)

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
        page_bg()

        c.setFillColor(colors.HexColor("#0E1528"))
        c.roundRect(14 * mm, height - 104, width - 28 * mm, 96, 18, fill=1, stroke=0)

        c.setStrokeColor(colors.HexColor("#F5D06D"))
        c.setLineWidth(1.2)
        c.line(margin, height - 107, width - margin, height - 107)

        draw_logo()

        title_x = 50 * mm
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.setFont("Helvetica-Bold", 21)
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

    def meta_cards(y):
        card_w = (width - (margin * 2) - 10) / 2
        card_h = 56

        x1 = margin
        c.setFillColor(colors.HexColor("#10192C"))
        c.setStrokeColor(colors.HexColor("#2D3A52"))
        c.roundRect(x1, y - card_h, card_w, card_h, 12, fill=1, stroke=1)

        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawString(x1 + 12, y - 18, "Dados do cliente")

        c.setFont("Helvetica", 9)
        c.setFillColor(colors.white)
        c.drawString(x1 + 12, y - 33, f"Nome: {safe_str(quote_data.get('client_name', ''))}")
        c.drawString(x1 + 12, y - 46, f"Contato: {safe_str(quote_data.get('whatsapp', ''))}")

        x2 = x1 + card_w + 10
        c.setFillColor(colors.HexColor("#10192C"))
        c.setStrokeColor(colors.HexColor("#2D3A52"))
        c.roundRect(x2, y - card_h, card_w, card_h, 12, fill=1, stroke=1)

        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawString(x2 + 12, y - 18, "Dados do orçamento")

        c.setFont("Helvetica", 9)
        c.setFillColor(colors.white)
        c.drawString(x2 + 12, y - 33, f"Data: {datetime.now().strftime('%d/%m/%Y')}")
        c.drawString(x2 + 12, y - 46, "Status: Aguardando aprovação")

        return y - card_h - 14

    def validity_box(y):
        valid_until = safe_str(quote_data.get("valid_until", "")).strip()
        if not valid_until:
            valid_until = (datetime.now() + timedelta(days=7)).strftime("%d/%m/%Y")

        box_h = 38
        c.setFillColor(colors.HexColor("#0F172A"))
        c.setStrokeColor(colors.HexColor("#F5D06D"))
        c.roundRect(margin, y - box_h, width - 2 * margin, box_h, 10, fill=1, stroke=1)

        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawString(30, y - 15, "Validade do orçamento")

        c.setFont("Helvetica", 9)
        c.setFillColor(colors.white)
        c.drawString(30, y - 28, f"Válido até: {valid_until}")

        return y - box_h - 12

    def table_header(y):
        c.setFillColor(colors.HexColor("#10192C"))
        c.setStrokeColor(colors.HexColor("#2D3A52"))
        c.roundRect(margin, y - 24, width - 2 * margin, 24, 8, fill=1, stroke=1)

        c.setFont("Helvetica-Bold", 9)
        c.setFillColor(colors.white)
        c.drawString(24, y - 15, "SERVIÇO")
        c.drawString(width - 230, y - 15, "QTD")
        c.drawString(width - 185, y - 15, "UNITÁRIO")
        c.drawString(width - 110, y - 15, "TOTAL")

        return y - 28

    def service_row(y, item, row_h=20, alt=False):
        servico = safe_str(item.get("servico", ""))
        quantidade = int(item.get("quantidade", 1) or 1)
        preco_unitario = float(item.get("preco_unitario", 0.0) or 0.0)
        total_item = float(item.get("total_item", quantidade * preco_unitario) or (quantidade * preco_unitario))

        bg_row = colors.HexColor("#0B1324") if not alt else colors.HexColor("#10192C")
        c.setFillColor(bg_row)
        c.setStrokeColor(colors.HexColor("#24344A"))
        c.roundRect(margin, y - row_h, width - 2 * margin, row_h, 6, fill=1, stroke=1)

        c.setFont("Helvetica", 9)
        c.setFillColor(colors.white)

        max_servico_w = width - 2 * margin - 180
        lines = wrap_text(servico, "Helvetica", 9, max_servico_w)
        text_y = y - 12.5

        for line in lines[:2]:
            c.drawString(24, text_y, line)
            text_y -= 9.5

        c.setFillColor(colors.HexColor("#E5E7EB"))
        c.drawString(width - 230, y - 12.5, str(quantidade))
        c.drawRightString(width - 120, y - 12.5, brl(preco_unitario))
        c.drawRightString(width - 32, y - 12.5, brl(total_item))

        return y - row_h - 5

    def summary_box(y):
        subtotal = float(quote_data.get("subtotal", 0.0) or 0.0)
        discount = float(quote_data.get("discount", 0.0) or 0.0)
        extra_fee = float(quote_data.get("extra_fee", 0.0) or 0.0)
        total = float(quote_data.get("total", subtotal - discount + extra_fee) or (subtotal - discount + extra_fee))

        box_h = 84
        c.setFillColor(colors.HexColor("#10192C"))
        c.setStrokeColor(colors.HexColor("#F5D06D"))
        c.roundRect(margin, y - box_h, width - 2 * margin, box_h, 12, fill=1, stroke=1)

        left_x = margin + 12
        right_x = width - margin - 12

        c.setFont("Helvetica", 10)
        c.setFillColor(colors.HexColor("#CBD5E1"))
        c.drawString(left_x, y - 18, "Subtotal")
        c.drawRightString(right_x, y - 18, brl(subtotal))

        c.drawString(left_x, y - 33, "Desconto")
        c.drawRightString(right_x, y - 33, brl(discount))

        c.drawString(left_x, y - 48, "Taxa extra")
        c.drawRightString(right_x, y - 48, brl(extra_fee))

        c.setStrokeColor(colors.HexColor("#24344A"))
        c.line(margin + 10, y - 57, width - margin - 10, y - 57)

        c.setFont("Helvetica-Bold", 13)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawString(left_x, y - 74, "TOTAL FINAL")
        c.drawRightString(right_x, y - 74, brl(total))

        return y - box_h - 12

    def page2_approval_notes_signature():
        footer()
        c.showPage()
        page_bg()

        approve_url = safe_str(quote_data.get("approve_url", "")).strip()
        if not approve_url:
            approve_url = safe_str(quote_data.get("share_url", "")).strip()
        if not approve_url:
            approve_url = APP_URL

        # Título da página 2
        c.setFont("Helvetica-Bold", 15)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawString(margin, height - 24 * mm, "Aprovação do orçamento")

        c.setFont("Helvetica", 9)
        c.setFillColor(colors.white)
        c.drawString(margin, height - 31 * mm, "Use o QR Code ou o botão para abrir a página de aprovação.")
        c.drawString(margin, height - 37 * mm, "A confirmação real precisa ser gravada na rota de aprovação do sistema.")

        # Caixa principal de aprovação
        card_x = margin
        card_w = width - 2 * margin
        card_top = height - 48 * mm
        card_h = 48 * mm

        c.setFillColor(colors.HexColor("#0F172A"))
        c.setStrokeColor(colors.HexColor("#2D3A52"))
        c.roundRect(card_x, card_top - card_h, card_w, card_h, 12, fill=1, stroke=1)

        # QR dentro da área, sem tocar borda
        qr_widget = qr.QrCodeWidget(approve_url)
        bounds = qr_widget.getBounds()
        qrw = bounds[2] - bounds[0]
        qrh = bounds[3] - bounds[1]
        qr_size = 24 * mm

        d = Drawing(qr_size, qr_size, transform=[qr_size / qrw, 0, 0, qr_size / qrh, 0, 0])
        d.add(qr_widget)
        renderPDF.draw(d, c, card_x + 8 * mm, card_top - 33 * mm)

        text_x = card_x + 38 * mm
        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawString(text_x, card_top - 12 * mm, "Leia o QR Code")

        c.setFont("Helvetica", 8.4)
        c.setFillColor(colors.white)
        draw_wrapped_text(
            "Ou clique no botão ao lado para abrir a página de aprovação do orçamento.",
            text_x,
            card_top - 18 * mm,
            card_w - 84 * mm,
            font_size=8.4,
            leading=10,
            color=colors.white,
        )

        c.setFont("Helvetica", 7.6)
        c.setFillColor(colors.HexColor("#93C5FD"))
        c.drawString(text_x, card_top - 31 * mm, approve_url[:86])

        # Botão maior e dentro da faixa
        btn_w = 54 * mm
        btn_h = 12 * mm
        btn_x = card_x + card_w - btn_w - 8 * mm
        btn_y = card_top - 33 * mm

        c.setFillColor(colors.HexColor("#F5D06D"))
        c.roundRect(btn_x, btn_y, btn_w, btn_h, 8, fill=1, stroke=0)

        c.setFont("Helvetica-Bold", 8.0)
        c.setFillColor(colors.HexColor("#0B1020"))
        c.drawCentredString(btn_x + btn_w / 2, btn_y + 3.8 * mm, "ABRIR APROVAÇÃO")
        c.linkURL(approve_url, (btn_x, btn_y, btn_x + btn_w, btn_y + btn_h), relative=0)

        # Observações em faixa própria
        note_x = margin
        note_w = width - 2 * margin
        note_h = 24 * mm
        note_top = height - 102 * mm

        c.setFillColor(colors.HexColor("#0B1220"))
        c.setStrokeColor(colors.HexColor("#2D3A52"))
        c.roundRect(note_x, note_top - note_h, note_w, note_h, 10, fill=1, stroke=1)

        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawString(note_x + 12, note_top - 13, "Observações")

        c.setFont("Helvetica", 8.4)
        c.setFillColor(colors.white)
        obs = safe_str(quote_data.get("notes", ""))
        if not obs.strip():
            obs = "Este orçamento foi gerado automaticamente e pode ser revisado antes da aprovação final."
        draw_wrapped_text(obs, note_x + 12, note_top - 24, note_w - 24, font_size=8.4, leading=9.8, color=colors.white)

        # Assinatura em faixa fixa, acima do footer
        sig_x = margin
        sig_y = 48 * mm

        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.white)
        c.drawString(sig_x, sig_y + 16, "Assinatura do responsável:")
        c.setStrokeColor(colors.HexColor("#F5D06D"))
        c.line(sig_x, sig_y + 11, sig_x + 67 * mm, sig_y + 11)

        c.setFont("Helvetica", 8.6)
        c.setFillColor(colors.HexColor("#D1D5DB"))
        c.drawString(sig_x, sig_y - 2, "Nome: _______________________________")
        c.drawString(sig_x, sig_y - 14, "Data: ____ / ____ / ______")

        c.setFont("Helvetica-Oblique", 8)
        c.setFillColor(colors.HexColor("#94A3B8"))
        c.drawRightString(width - margin, sig_y - 14, "SaaS Orçamento Premium")

        footer()

    # Página 1
    draw_header()
    y = height - 122

    y = meta_cards(y)
    y = validity_box(y)
    y = table_header(y)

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

        if y < 190:
            footer()
            c.showPage()
            draw_header()
            y = height - 122
            y = table_header(y)

        y = service_row(y, row_item, alt=alt)
        alt = not alt

    if y < 195:
        footer()
        c.showPage()
        draw_header()
        y = height - 122

    y = summary_box(y)

    # =========================================================
# FINALIZA PRIMEIRA PÁGINA
# =========================================================

footer()

# =========================================================
# SEGUNDA PÁGINA
# =========================================================

c.showPage()

page_bg()

approve_url = quote_data.get("approve_url") or APP_URL

# =========================================================
# TÍTULO
# =========================================================

c.setFont("Helvetica-Bold", 22)
c.setFillColor(colors.HexColor("#F5D06D"))

c.drawString(
    40,
    height - 60,
    "APROVAÇÃO DO ORÇAMENTO"
)

c.setFont("Helvetica", 11)
c.setFillColor(colors.white)

c.drawString(
    40,
    height - 82,
    "Escaneie o QR Code ou clique no botão abaixo."
)

# =========================================================
# BOX PRINCIPAL
# =========================================================

box_x = 40
box_y = height - 320

box_w = width - 80
box_h = 190

c.setFillColor(colors.HexColor("#10192C"))
c.setStrokeColor(colors.HexColor("#2D3A52"))

c.roundRect(
    box_x,
    box_y,
    box_w,
    box_h,
    16,
    fill=1,
    stroke=1
)

# =========================================================
# QR CODE
# =========================================================

qr_widget = qr.QrCodeWidget(approve_url)

bounds = qr_widget.getBounds()

qr_w = bounds[2] - bounds[0]
qr_h = bounds[3] - bounds[1]

qr_size = 85

drawing = Drawing(
    qr_size,
    qr_size,
    transform=[
        qr_size / qr_w,
        0,
        0,
        qr_size / qr_h,
        0,
        0
    ]
)

drawing.add(qr_widget)

renderPDF.draw(
    drawing,
    c,
    box_x + 30,
    box_y + 55
)

# =========================================================
# TEXTO
# =========================================================

text_x = box_x + 150

c.setFont("Helvetica-Bold", 15)
c.setFillColor(colors.HexColor("#F5D06D"))

c.drawString(
    text_x,
    box_y + 145,
    "Aprovar orçamento"
)

c.setFont("Helvetica", 11)
c.setFillColor(colors.white)

c.drawString(
    text_x,
    box_y + 118,
    "O cliente pode abrir a página de aprovação"
)

c.drawString(
    text_x,
    box_y + 100,
    "clicando no botão abaixo."
)

c.drawString(
    text_x,
    box_y + 82,
    "Após isso o sistema poderá registrar"
)

c.drawString(
    text_x,
    box_y + 64,
    "a aprovação oficialmente."
)

# =========================================================
# LINK
# =========================================================

c.setFont("Helvetica", 8)

c.setFillColor(colors.HexColor("#93C5FD"))

c.drawString(
    text_x,
    box_y + 38,
    approve_url[:75]
)

# =========================================================
# BOTÃO
# =========================================================

btn_w = 190
btn_h = 38

btn_x = text_x
btn_y = box_y + 5

c.setFillColor(colors.HexColor("#F5D06D"))

c.roundRect(
    btn_x,
    btn_y,
    btn_w,
    btn_h,
    10,
    fill=1,
    stroke=0
)

c.setFont("Helvetica-Bold", 12)

c.setFillColor(colors.HexColor("#0B1020"))

c.drawCentredString(
    btn_x + (btn_w / 2),
    btn_y + 14,
    "ABRIR APROVAÇÃO"
)

c.linkURL(
    approve_url,
    (
        btn_x,
        btn_y,
        btn_x + btn_w,
        btn_y + btn_h
    ),
    relative=0
)

# =========================================================
# OBSERVAÇÕES
# =========================================================

obs_y = box_y - 120

c.setFillColor(colors.HexColor("#10192C"))
c.setStrokeColor(colors.HexColor("#2D3A52"))

c.roundRect(
    40,
    obs_y,
    width - 80,
    90,
    14,
    fill=1,
    stroke=1
)

c.setFont("Helvetica-Bold", 13)
c.setFillColor(colors.HexColor("#F5D06D"))

c.drawString(
    55,
    obs_y + 60,
    "Observações"
)

obs = quote_data.get("notes") or (
    "Este orçamento foi gerado automaticamente "
    "e poderá ser revisado antes da aprovação final."
)

c.setFont("Helvetica", 10)
c.setFillColor(colors.white)

c.drawString(
    55,
    obs_y + 35,
    obs[:120]
)

# =========================================================
# ASSINATURA
# =========================================================

sign_y = 120

c.setFont("Helvetica-Bold", 13)
c.setFillColor(colors.white)

c.drawString(
    50,
    sign_y + 45,
    "Assinatura do responsável:"
)

c.setStrokeColor(colors.HexColor("#F5D06D"))

c.line(
    50,
    sign_y + 30,
    300,
    sign_y + 30
)

c.setFont("Helvetica", 10)

c.drawString(
    50,
    sign_y + 5,
    "Nome: _______________________________"
)

c.drawString(
    50,
    sign_y - 15,
    "Data: ____ / ____ / ______"
)

# =========================================================
# FOOTER
# =========================================================

c.setStrokeColor(colors.HexColor("#263247"))

c.line(
    40,
    40,
    width - 40,
    40
)

c.setFont("Helvetica", 8)

c.setFillColor(colors.HexColor("#94A3B8"))

c.drawString(
    40,
    24,
    "Gerado automaticamente pelo Sistema de Orçamento Premium."
)

c.drawRightString(
    width - 40,
    24,
    f"Emitido em {datetime.now().strftime('%d/%m/%Y %H:%M')}"
)

# =========================================================
# FINALIZA PDF
# =========================================================

c.save()

buffer.seek(0)

return buffer