from io import BytesIO
from datetime import datetime, timedelta
import os

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.lib.utils import ImageReader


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

    def draw_wrapped_text(text, x, y, max_width, font_name="Helvetica", font_size=10, leading=12, color=colors.white):
        c.setFont(font_name, font_size)
        c.setFillColor(color)
        for line in wrap_text(text, font_name, font_size, max_width):
            c.drawString(x, y, line)
            y -= leading
        return y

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

    def draw_meta_cards(y):
        card_w = (width - (margin * 2) - 10) / 2
        card_h = 56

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
        c.drawCentredString(cx1, y - 33, f"Nome: {safe_str(quote_data.get('client_name', ''))}")
        c.drawCentredString(cx1, y - 46, f"Contato: {safe_str(quote_data.get('whatsapp', ''))}")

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
        c.drawCentredString(cx2, y - 33, f"Data: {datetime.now().strftime('%d/%m/%Y')}")
        c.drawCentredString(cx2, y - 46, "Status: Aguardando aprovação")

        return y - card_h - 14

    def draw_validity_box(y):
        valid_until = safe_str(quote_data.get("valid_until", "")).strip()
        if not valid_until:
            valid_until = (datetime.now() + timedelta(days=7)).strftime("%d/%m/%Y")

        box_h = 38
        c.setFillColor(colors.HexColor("#0F172A"))
        c.setStrokeColor(colors.HexColor("#F5D06D"))
        c.roundRect(margin, y - box_h, width - 2 * margin, box_h, 10, fill=1, stroke=1)

        center_x = width / 2
        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawCentredString(center_x, y - 15, "Validade do orçamento")

        c.setFont("Helvetica", 9)
        c.setFillColor(colors.white)
        c.drawCentredString(center_x, y - 28, f"Válido até: {valid_until}")

        return y - box_h - 12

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

        return y - 28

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

        # Serviço centralizado dentro da lacuna
        text_y = y - 12.5
        c.setFont("Helvetica", 9)
        c.setFillColor(colors.white)
        for line in service_lines[:2]:
            c.drawCentredString(service_center_x, text_y, line)
            text_y -= 9.5

        # Colunas centralizadas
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
        c.drawRightString(right_x, y - 48, brl(extra))

        c.setStrokeColor(colors.HexColor("#24344A"))
        c.line(margin + 10, y - 57, width - margin - 10, y - 57)

        c.setFont("Helvetica-Bold", 13)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawString(left_x, y - 74, "TOTAL FINAL")
        c.drawRightString(right_x, y - 74, brl(total))

        return y - box_h - 12

    def draw_notes_and_signature_page():
        c.showPage()
        draw_background()

        notes = safe_str(quote_data.get("notes", "")).strip()
        if not notes:
            notes = "Este orçamento foi gerado automaticamente e poderá ser revisado antes da aprovação final."

        # Título da página 2
        c.setFont("Helvetica-Bold", 18)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawCentredString(width / 2, height - 34 * mm, "OBSERVAÇÕES E ASSINATURA")

        # Caixa de observações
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

        # Assinatura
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

    # =========================
    # PÁGINA 1
    # =========================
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

        # quebra de página se faltar espaço para a linha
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

    # =========================
    # PÁGINA 2
    # =========================
    draw_notes_and_signature_page()

    c.save()
    buffer.seek(0)
    return buffer