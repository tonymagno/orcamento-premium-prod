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
        c.setStrokeColor(colors.HexColor("#263247"))
        c.setLineWidth(0.6)
        c.line(18 * mm, 16 * mm, width - 18 * mm, 16 * mm)

        c.setFont("Helvetica", 8)
        c.setFillColor(colors.HexColor("#94A3B8"))
        c.drawString(18 * mm, 11 * mm, "Gerado automaticamente pelo Sistema de Orçamento Premium.")
        c.drawRightString(width - 18 * mm, 11 * mm, f"Emitido em {datetime.now().strftime('%d/%m/%Y %H:%M')}")

    def new_page():
        add_page_footer()
        c.showPage()
        draw_header()

    def draw_page_bg():
        c.setFillColor(colors.HexColor("#070B16"))
        c.rect(0, 0, width, height, fill=1, stroke=0)

    def draw_logo():
        logo_path = safe_str(quote_data.get("logo_path", "")).strip()
        x = 18 * mm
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

        # fallback compacto
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.circle(x + 6, y + 6, 5.5, fill=1, stroke=0)
        c.setFillColor(colors.HexColor("#0B1020"))
        c.setFont("Helvetica-Bold", 6.8)
        c.drawCentredString(x + 6, y + 3.8, "SP")

    def draw_header():
        draw_page_bg()

        c.setFillColor(colors.HexColor("#0E1528"))
        c.roundRect(14 * mm, height - 104, width - 28 * mm, 96, 18, fill=1, stroke=0)

        c.setStrokeColor(colors.HexColor("#F5D06D"))
        c.setLineWidth(1.2)
        c.line(18 * mm, height - 107, width - 18 * mm, height - 107)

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
        c.drawRightString(width - 18 * mm, height - 56, safe_str(quote_data.get("business_name", "Seu Negócio")))

        c.setFont("Helvetica", 9)
        c.setFillColor(colors.HexColor("#CBD5E1"))
        c.drawRightString(width - 18 * mm, height - 70, f"Cliente: {safe_str(quote_data.get('client_name', ''))}")
        c.drawRightString(width - 18 * mm, height - 84, f"WhatsApp: {safe_str(quote_data.get('whatsapp', ''))}")

    def draw_meta_cards(y):
        card_w = (width - (18 * mm * 2) - 10) / 2
        card_h = 56

        x1 = 18 * mm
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

    def draw_validity_box(y):
        valid_until = safe_str(quote_data.get("valid_until", "")).strip()
        if not valid_until:
            valid_until = (datetime.now() + timedelta(days=7)).strftime("%d/%m/%Y")

        box_h = 38
        c.setFillColor(colors.HexColor("#0F172A"))
        c.setStrokeColor(colors.HexColor("#F5D06D"))
        c.roundRect(18 * mm, y - box_h, width - 36 * mm, box_h, 10, fill=1, stroke=1)

        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawString(30, y - 15, "Validade do orçamento")

        c.setFont("Helvetica", 9)
        c.setFillColor(colors.white)
        c.drawString(30, y - 28, f"Válido até: {valid_until}")

        return y - box_h - 12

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

        return y - 28

    def draw_service_row(y, item, row_h=20, alt=False):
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
        text_y = y - 12.5

        for line in lines[:2]:
            c.drawString(24, text_y, line)
            text_y -= 9.5

        c.setFillColor(colors.HexColor("#E5E7EB"))
        c.drawString(width - 230, y - 12.5, str(quantidade))
        c.drawRightString(width - 120, y - 12.5, brl(preco_unitario))
        c.drawRightString(width - 32, y - 12.5, brl(total_item))

        return y - row_h - 5

    def draw_summary_box(y):
        subtotal = float(quote_data.get("subtotal", 0.0) or 0.0)
        discount = float(quote_data.get("discount", 0.0) or 0.0)
        extra_fee = float(quote_data.get("extra_fee", 0.0) or 0.0)
        total = float(quote_data.get("total", subtotal - discount + extra_fee) or (subtotal - discount + extra_fee))

        box_h = 84
        c.setFillColor(colors.HexColor("#10192C"))
        c.setStrokeColor(colors.HexColor("#F5D06D"))
        c.roundRect(18 * mm, y - box_h, width - 36 * mm, box_h, 12, fill=1, stroke=1)

        left_x = 18 * mm + 12
        right_x = width - 18 * mm - 12

        c.setFont("Helvetica", 10)
        c.setFillColor(colors.HexColor("#CBD5E1"))
        c.drawString(left_x, y - 18, "Subtotal")
        c.drawRightString(right_x, y - 18, brl(subtotal))

        c.drawString(left_x, y - 33, "Desconto")
        c.drawRightString(right_x, y - 33, brl(discount))

        c.drawString(left_x, y - 48, "Taxa extra")
        c.drawRightString(right_x, y - 48, brl(extra_fee))

        c.setStrokeColor(colors.HexColor("#24344A"))
        c.line(18 * mm + 10, y - 57, width - 18 * mm - 10, y - 57)

        c.setFont("Helvetica-Bold", 13)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawString(left_x, y - 74, "TOTAL FINAL")
        c.drawRightString(right_x, y - 74, brl(total))

        return y - box_h - 14

    def draw_approval_page(y):
        # Nova página para evitar conflito com observações/assinatura/rodapé
        new_page()
        y = height - 122

        approve_url = safe_str(quote_data.get("approve_url", "")).strip()
        if not approve_url:
            approve_url = safe_str(quote_data.get("share_url", "")).strip()
        if not approve_url:
            approve_url = "https://orcamento-premium-prod.onrender.com"

        # título da seção
        c.setFont("Helvetica-Bold", 15)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawString(18 * mm, y, "Aprovação do orçamento")

        c.setFont("Helvetica", 9)
        c.setFillColor(colors.white)
        c.drawString(18 * mm, y - 14, "O link e o QR Code abaixo devem abrir a página de confirmação do orçamento.")
        c.drawString(18 * mm, y - 26, "A aprovação real precisa ser registrada no sistema ao final do clique.")

        y -= 40

        box_h = 96
        c.setFillColor(colors.HexColor("#0F172A"))
        c.setStrokeColor(colors.HexColor("#2D3A52"))
        c.roundRect(18 * mm, y - box_h, width - 36 * mm, box_h, 12, fill=1, stroke=1)

        # QR dentro da lacuna
        qr_widget = qr.QrCodeWidget(approve_url)
        bounds = qr_widget.getBounds()
        qrw = bounds[2] - bounds[0]
        qrh = bounds[3] - bounds[1]
        d = Drawing(34, 34, transform=[34.0 / qrw, 0, 0, 34.0 / qrh, 0, 0])
        d.add(qr_widget)
        renderPDF.draw(d, c, 28, y - 71)

        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawString(74, y - 22, "Leia o QR Code")

        c.setFont("Helvetica", 8.6)
        c.setFillColor(colors.white)
        msg = "Ou clique no botão ao lado para abrir a página de aprovação do orçamento."
        draw_wrapped_text(msg, 74, y - 36, width - 180, font_size=8.6, leading=10.2, color=colors.white)

        c.setFont("Helvetica", 7.8)
        c.setFillColor(colors.HexColor("#93C5FD"))
        c.drawString(74, y - 58, approve_url[:84])

        btn_w = 110
        btn_h = 22
        btn_x = width - 18 * mm - btn_w - 8
        btn_y = y - 72

        c.setFillColor(colors.HexColor("#F5D06D"))
        c.roundRect(btn_x, btn_y, btn_w, btn_h, 8, fill=1, stroke=0)

        c.setFont("Helvetica-Bold", 8.2)
        c.setFillColor(colors.HexColor("#0B1020"))
        c.drawCentredString(btn_x + btn_w / 2, btn_y + 7.2, "ABRIR APROVAÇÃO")

        c.linkURL(approve_url, (btn_x, btn_y, btn_x + btn_w, btn_y + btn_h), relative=0)

        return y - box_h - 12

    def draw_notes_and_signature(y):
        # Caixa de observações mais próxima da assinatura
        note_h = 42
        c.setFillColor(colors.HexColor("#0B1220"))
        c.setStrokeColor(colors.HexColor("#2D3A52"))
        c.roundRect(18 * mm, y - note_h, width - 36 * mm, note_h, 10, fill=1, stroke=1)

        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawString(30, y - 14, "Observações")

        c.setFont("Helvetica", 8.8)
        c.setFillColor(colors.white)
        obs = safe_str(quote_data.get("notes", ""))
        if not obs.strip():
            obs = "Este orçamento foi gerado automaticamente e pode ser revisado antes da aprovação final."
        draw_wrapped_text(obs, 30, y - 26, width - 60, font_size=8.8, leading=10.2, color=colors.white)

        # Assinatura acima do rodapé, sem sobreposição
        sig_y = 68 * mm
        c.setFont("Helvetica-Bold", 10)
        c.setFillColor(colors.white)
        c.drawString(18 * mm, sig_y + 20, "Assinatura do responsável:")
        c.setStrokeColor(colors.HexColor("#F5D06D"))
        c.line(18 * mm, sig_y + 15, 85 * mm, sig_y + 15)

        c.setFont("Helvetica", 8.8)
        c.setFillColor(colors.HexColor("#D1D5DB"))
        c.drawString(18 * mm, sig_y + 2, "Nome: _______________________________")
        c.drawString(18 * mm, sig_y - 10, "Data: ____ / ____ / ______")

        c.setFont("Helvetica-Oblique", 8)
        c.setFillColor(colors.HexColor("#94A3B8"))
        c.drawRightString(width - 18 * mm, sig_y - 10, "SaaS Orçamento Premium")

    # =====================================================
    # DESENHO PRINCIPAL
    # =====================================================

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

        if y < 190:
            new_page()
            y = height - 122
            y = draw_table_header(y)

        y = draw_service_row(y, row_item, alt=alt)
        alt = not alt

    if y < 195:
        new_page()
        y = height - 122

    y = draw_summary_box(y)

    # aprovação em página própria para não quebrar layout
    y = draw_approval_page(y)

    # observações + assinatura com margem segura
    draw_notes_and_signature(y)

    add_page_footer()
    c.save()
    buffer.seek(0)
    return buffer