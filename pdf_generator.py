from io import BytesIO
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.pdfbase.pdfmetrics import stringWidth


def generate_pdf(quote_data):
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4

    # =====================================================
    # HELPERS
    # =====================================================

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

    def add_page_footer():
        c.setStrokeColor(colors.HexColor("#334155"))
        c.setLineWidth(0.6)
        c.line(18 * mm, 16 * mm, width - 18 * mm, 16 * mm)

        c.setFont("Helvetica", 8)
        c.setFillColor(colors.HexColor("#94A3B8"))
        c.drawString(18 * mm, 11 * mm, "Gerado automaticamente pelo Sistema de Orçamento Premium.")

        now_text = datetime.now().strftime("%d/%m/%Y %H:%M")
        c.drawRightString(width - 18 * mm, 11 * mm, f"Emitido em {now_text}")

    def draw_header():
        # Background
        c.setFillColor(colors.HexColor("#0B1020"))
        c.rect(0, 0, width, height, fill=1, stroke=0)

        # Top band
        c.setFillColor(colors.HexColor("#111827"))
        c.rect(0, height - 96, width, 96, fill=1, stroke=0)

        # Accent line
        c.setStrokeColor(colors.HexColor("#F5D06F"))
        c.setLineWidth(1.2)
        c.line(18 * mm, height - 98, width - 18 * mm, height - 98)

        # Title
        c.setFillColor(colors.HexColor("#F5D06F"))
        c.setFont("Helvetica-Bold", 22)
        c.drawString(18 * mm, height - 58, "ORÇAMENTO PREMIUM")

        c.setFont("Helvetica", 10)
        c.setFillColor(colors.HexColor("#E5E7EB"))
        c.drawString(18 * mm, height - 74, "Documento profissional gerado pelo sistema")

        # Meta à direita
        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.white)
        c.drawRightString(width - 18 * mm, height - 50, safe_str(quote_data.get("business_name", "Seu Negócio")))

        c.setFont("Helvetica", 9)
        c.setFillColor(colors.HexColor("#CBD5E1"))
        c.drawRightString(width - 18 * mm, height - 64, f"Cliente: {safe_str(quote_data.get('client_name', ''))}")
        c.drawRightString(width - 18 * mm, height - 78, f"WhatsApp: {safe_str(quote_data.get('whatsapp', ''))}")

    def draw_info_cards(y):
        card_w = (width - (18 * mm * 2) - 10) / 2
        card_h = 56

        # Card cliente
        x1 = 18 * mm
        c.setFillColor(colors.HexColor("#111827"))
        c.setStrokeColor(colors.HexColor("#334155"))
        c.roundRect(x1, y - card_h, card_w, card_h, 10, fill=1, stroke=1)

        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.HexColor("#F5D06F"))
        c.drawString(x1 + 12, y - 16, "Dados do cliente")

        c.setFont("Helvetica", 9)
        c.setFillColor(colors.white)
        c.drawString(x1 + 12, y - 31, f"Nome: {safe_str(quote_data.get('client_name', ''))}")
        c.drawString(x1 + 12, y - 43, f"Contato: {safe_str(quote_data.get('whatsapp', ''))}")

        # Card orçamento
        x2 = x1 + card_w + 10
        c.setFillColor(colors.HexColor("#111827"))
        c.setStrokeColor(colors.HexColor("#334155"))
        c.roundRect(x2, y - card_h, card_w, card_h, 10, fill=1, stroke=1)

        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.HexColor("#F5D06F"))
        c.drawString(x2 + 12, y - 16, "Dados do orçamento")

        c.setFont("Helvetica", 9)
        c.setFillColor(colors.white)
        c.drawString(x2 + 12, y - 31, f"Data: {datetime.now().strftime('%d/%m/%Y')}")
        c.drawString(x2 + 12, y - 43, "Status: Orçamento gerado")

        return y - card_h - 16

    def draw_table_header(y):
        c.setFillColor(colors.HexColor("#111827"))
        c.setStrokeColor(colors.HexColor("#334155"))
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

        bg = colors.HexColor("#0F172A") if not alt else colors.HexColor("#111827")
        c.setFillColor(bg)
        c.setStrokeColor(colors.HexColor("#1F2937"))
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

        box_h = 86
        c.setFillColor(colors.HexColor("#111827"))
        c.setStrokeColor(colors.HexColor("#F5D06F"))
        c.roundRect(18 * mm, y - box_h, width - 36 * mm, box_h, 10, fill=1, stroke=1)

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

        c.setStrokeColor(colors.HexColor("#334155"))
        c.line(18 * mm + 10, y - 60, width - 18 * mm - 10, y - 60)

        c.setFont("Helvetica-Bold", 13)
        c.setFillColor(colors.HexColor("#F5D06F"))
        c.drawString(left_x, y - 76, "TOTAL FINAL")
        c.drawRightString(right_x, y - 76, brl(total))

        return y - box_h - 16

    def draw_notes(y):
        note_h = 58
        c.setFillColor(colors.HexColor("#0B1220"))
        c.setStrokeColor(colors.HexColor("#334155"))
        c.roundRect(18 * mm, y - note_h, width - 36 * mm, note_h, 10, fill=1, stroke=1)

        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.HexColor("#F5D06F"))
        c.drawString(30, y - 16, "Observações")

        c.setFont("Helvetica", 9)
        c.setFillColor(colors.white)
        obs = safe_str(quote_data.get("notes", ""))
        if not obs.strip():
            obs = "Este orçamento foi gerado automaticamente e pode ser revisado antes da aprovação final."

        draw_wrapped_text(obs, 30, y - 30, width - 60, font_size=9, leading=11, color=colors.white)

        return y - note_h - 10

    # =====================================================
    # DESENHO
    # =====================================================

    draw_header()
    y = height - 122

    y = draw_info_cards(y)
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

        if y < 180:
            add_page_footer()
            c.showPage()
            draw_header()
            y = height - 122
            y = draw_table_header(y)

        y = draw_service_row(y, row_item, alt=alt)
        alt = not alt

    if y < 190:
        add_page_footer()
        c.showPage()
        draw_header()
        y = height - 122

    y = draw_summary_box(y)

    if y < 130:
        add_page_footer()
        c.showPage()
        draw_header()
        y = height - 122

    y = draw_notes(y)

    # Assinatura
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(18 * mm, 58, "Assinatura do responsável:")
    c.setStrokeColor(colors.HexColor("#F5D06F"))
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