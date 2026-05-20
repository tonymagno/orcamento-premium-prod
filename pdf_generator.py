from io import BytesIO
from datetime import datetime, timedelta
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.graphics.barcode import qr
from reportlab.graphics.shapes import Drawing
from reportlab.graphics import renderPDF

def generate_pdf(quote_data):
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    margin = 18 * mm
    APP_URL = quote_data.get("APP_URL", "").strip() or "https://orcamento-premium-prod.onrender.com"

    # Formatação BRL
    def brl(value):
        try:
            return f"R$ {float(value):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        except:
            return "R$ 0,00"
    def safe_str(text):
        return "" if text is None else str(text)

    # Quebra de texto em largura máxima
    def wrap_text(text, font_name, font_size, max_width):
        words = safe_str(text).split()
        if not words: return [""]
        lines, current = [], words[0]
        for word in words[1:]:
            test = f"{current} {word}"
            if c.stringWidth(test, font_name, font_size) <= max_width:
                current = test
            else:
                lines.append(current); current = word
        lines.append(current)
        return lines

    def draw_wrapped_text(text, x, y, max_width, font_name="Helvetica", font_size=10, leading=12, color=colors.white):
        c.setFont(font_name, font_size); c.setFillColor(color)
        for line in wrap_text(text, font_name, font_size, max_width):
            c.drawString(x, y, line)
            y -= leading
        return y

    # Função para rodapé consistente
    def draw_footer():
        c.setStrokeColor(colors.HexColor("#263247")); c.setLineWidth(0.6)
        c.line(margin, 16*mm, width - margin, 16*mm)
        c.setFont("Helvetica", 8); c.setFillColor(colors.HexColor("#94A3B8"))
        timestamp = datetime.now().strftime("%d/%m/%Y %H:%M")
        c.drawString(margin, 11*mm, "Gerado automaticamente pelo Sistema de Orçamento Premium.")
        c.drawRightString(width - margin, 11*mm, f"Emitido em {timestamp}")

    # Preenche fundo escuro da página
    def draw_background():
        c.setFillColor(colors.HexColor("#070B16"))
        c.rect(0, 0, width, height, fill=1, stroke=0)

    # Desenha logo no canto superior esquerdo
    def draw_logo():
        logo_path = safe_str(quote_data.get("logo_path","")).strip()
        x, y = margin, height - 78
        if logo_path:
            try:
                c.drawImage(logo_path, x, y, width=28*mm, height=15*mm, mask='auto', preserveAspectRatio=True, anchor="sw")
                return
            except:
                pass
        # Logo alternativo (círculo com "SP")
        c.setFillColor(colors.HexColor("#F5D06D"))
        c.circle(x+6, y+6, 5.5, fill=1, stroke=0)
        c.setFillColor(colors.HexColor("#0B1020"))
        c.setFont("Helvetica-Bold", 6.8)
        c.drawCentredString(x+6, y+3.8, "SP")

    # Cabeçalho da página de orçamento
    def draw_header():
        draw_background()
        c.setFillColor(colors.HexColor("#0E1528"))
        c.roundRect(14*mm, height-104, width-28*mm, 96, 18, fill=1, stroke=0)
        c.setStrokeColor(colors.HexColor("#F5D06D")); c.setLineWidth(1.2)
        c.line(margin, height-107, width-margin, height-107)
        draw_logo()
        c.setFont("Helvetica-Bold", 21); c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawString(50*mm, height-62, "ORÇAMENTO PREMIUM")
        c.setFont("Helvetica", 10); c.setFillColor(colors.HexColor("#D1D5DB"))
        c.drawString(50*mm, height-78, "Proposta profissional gerada automaticamente pelo SaaS")
        # Informações do negócio/cliente
        c.setFont("Helvetica-Bold", 10); c.setFillColor(colors.white)
        c.drawRightString(width-margin, height-56, safe_str(quote_data.get("business_name","")))
        c.setFont("Helvetica", 9); c.setFillColor(colors.HexColor("#CBD5E1"))
        c.drawRightString(width-margin, height-70, f"Cliente: {safe_str(quote_data.get('client_name',''))}")
        c.drawRightString(width-margin, height-84, f"WhatsApp: {safe_str(quote_data.get('whatsapp',''))}")

    # Cartões de dados (cliente vs orçamento)
    def draw_meta_cards(y):
        card_w = (width - 2*margin - 10) / 2
        card_h = 56
        x1 = margin
        c.setFillColor(colors.HexColor("#10192C")); c.setStrokeColor(colors.HexColor("#2D3A52"))
        c.roundRect(x1, y-card_h, card_w, card_h, 12, fill=1, stroke=1)
        c.setFont("Helvetica-Bold", 10); c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawString(x1+12, y-18, "Dados do cliente")
        c.setFont("Helvetica", 9); c.setFillColor(colors.white)
        c.drawString(x1+12, y-33, f"Nome: {safe_str(quote_data.get('client_name',''))}")
        c.drawString(x1+12, y-46, f"Contato: {safe_str(quote_data.get('whatsapp',''))}")
        x2 = x1 + card_w + 10
        c.setFillColor(colors.HexColor("#10192C")); c.setStrokeColor(colors.HexColor("#2D3A52"))
        c.roundRect(x2, y-card_h, card_w, card_h, 12, fill=1, stroke=1)
        c.setFont("Helvetica-Bold", 10); c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawString(x2+12, y-18, "Dados do orçamento")
        c.setFont("Helvetica", 9); c.setFillColor(colors.white)
        c.drawString(x2+12, y-33, f"Data: {datetime.now().strftime('%d/%m/%Y')}")
        c.drawString(x2+12, y-46, "Status: Aguardando aprovação")
        return y - card_h - 14

    # Caixa de validade
    def draw_validity_box(y):
        valid_until = safe_str(quote_data.get("valid_until",""))
        if not valid_until:
            valid_until = (datetime.now() + timedelta(days=7)).strftime("%d/%m/%Y")
        box_h = 38
        c.setFillColor(colors.HexColor("#0F172A")); c.setStrokeColor(colors.HexColor("#F5D06D"))
        c.roundRect(margin, y-box_h, width-2*margin, box_h, 10, fill=1, stroke=1)
        c.setFont("Helvetica-Bold", 10); c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawString(30, y-15, "Validade do orçamento")
        c.setFont("Helvetica", 9); c.setFillColor(colors.white)
        c.drawString(30, y-28, f"Válido até: {valid_until}")
        return y - box_h - 12

    # Cabeçalho da tabela de serviços
    def draw_table_header(y):
        c.setFillColor(colors.HexColor("#10192C")); c.setStrokeColor(colors.HexColor("#2D3A52"))
        c.roundRect(margin, y-24, width-2*margin, 24, 8, fill=1, stroke=1)
        c.setFont("Helvetica-Bold", 9); c.setFillColor(colors.white)
        c.drawString(24, y-15, "SERVIÇO")
        c.drawString(width-230, y-15, "QTD")
        c.drawString(width-185, y-15, "UNITÁRIO")
        c.drawString(width-110, y-15, "TOTAL")
        return y - 28

    # Linha de um serviço na tabela
    def draw_service_row(y, item, alt=False):
        serv = safe_str(item.get("servico",""))
        qty = int(item.get("quantidade", 1))
        pu = float(item.get("preco_unitario", 0.0))
        total_item = float(item.get("total_item", qty*pu))
        bg = colors.HexColor("#0B1324") if not alt else colors.HexColor("#10192C")
        c.setFillColor(bg); c.setStrokeColor(colors.HexColor("#24344A"))
        c.roundRect(margin, y-20, width-2*margin, 20, 6, fill=1, stroke=1)
        c.setFont("Helvetica", 9); c.setFillColor(colors.white)
        # Quebra manual em até 2 linhas se necessário
        lines = wrap_text(serv, "Helvetica", 9, width-2*margin-180); t_y = y-12.5
        for line in lines[:2]:
            c.drawString(24, t_y, line)
            t_y -= 9.5
        c.setFillColor(colors.HexColor("#E5E7EB"))
        c.drawString(width-230, y-12.5, str(qty))
        c.drawRightString(width-120, y-12.5, brl(pu))
        c.drawRightString(width-32, y-12.5, brl(total_item))
        return y - 25

    # Resumo (subtotal, desconto, total)
    def draw_summary_box(y):
        subtotal = float(quote_data.get("subtotal", 0.0))
        discount = float(quote_data.get("discount", 0.0))
        extra = float(quote_data.get("extra_fee", 0.0))
        total = float(quote_data.get("total", subtotal - discount + extra))
        box_h = 84
        c.setFillColor(colors.HexColor("#10192C")); c.setStrokeColor(colors.HexColor("#F5D06D"))
        c.roundRect(margin, y-box_h, width-2*margin, box_h, 12, fill=1, stroke=1)
        left_x = margin+12; right_x = width-margin-12
        c.setFont("Helvetica", 10); c.setFillColor(colors.HexColor("#CBD5E1"))
        c.drawString(left_x, y-18, "Subtotal"); c.drawRightString(right_x, y-18, brl(subtotal))
        c.drawString(left_x, y-33, "Desconto"); c.drawRightString(right_x, y-33, brl(discount))
        c.drawString(left_x, y-48, "Taxa extra"); c.drawRightString(right_x, y-48, brl(extra))
        c.setStrokeColor(colors.HexColor("#24344A"))
        c.line(margin+10, y-57, width-margin-10, y-57)
        c.setFont("Helvetica-Bold", 13); c.setFillColor(colors.HexColor("#F5D06D"))
        c.drawString(left_x, y-74, "TOTAL FINAL"); c.drawRightString(right_x, y-74, brl(total))
        return y - box_h - 12

    # -------- Página 1: Orçamento --------
    draw_header()
    y = height - 122
    y = draw_meta_cards(y)
    y = draw_validity_box(y)
    y = draw_table_header(y)
    # Serviços (1 ou mais linhas)
    services = quote_data.get("services", [])
    if not services:
        services = [{"servico": "Nenhum serviço informado", "quantidade":0, "preco_unitario":0.0, "total_item":0.0}]
    alt = False
    for item in services:
        if y < 100:
            draw_footer(); c.showPage(); draw_header(); y = height-122; y = draw_table_header(y)
        y = draw_service_row(y, item, alt)
        alt = not alt
    if y < 140:  # espaço final antes do rodapé
        draw_footer(); c.showPage(); draw_header(); y = height-122
    y = draw_summary_box(y)
    draw_footer()

    # -------- Página 2: Aprovação --------
    c.showPage()
    draw_background()
    # Construir a URL de aprovação (ex.: APP_URL/aprovar/<quote_id>)
    approve_url = quote_data.get("approve_url", "") or ""
    if not approve_url and quote_data.get("quote_id"):
        approve_url = f"{APP_URL.rstrip('/')}/aprovar/{quote_data.get('quote_id')}"
    # Título e instruções
    c.setFont("Helvetica-Bold", 22); c.setFillColor(colors.HexColor("#F5D06D"))
    c.drawString(40, height-60, "APROVAÇÃO DO ORÇAMENTO")
    c.setFont("Helvetica", 11); c.setFillColor(colors.white)
    c.drawString(40, height-82, "Escaneie o QR Code ou clique no botão abaixo.")
    # Caixa principal de aprovação
    box_w = width - 2*40; box_h = 190
    c.setFillColor(colors.HexColor("#10192C")); c.setStrokeColor(colors.HexColor("#2D3A52"))
    c.roundRect(40, height-320, box_w, box_h, 16, fill=1, stroke=1)
    # QR Code interno à caixa
    qr_widget = qr.QrCodeWidget(approve_url)
    bounds = qr_widget.getBounds()
    qr_size = 85
    d = Drawing(qr_size, qr_size, transform=[qr_size/(bounds[2]-bounds[0]), 0, 0, qr_size/(bounds[3]-bounds[1]), 0, 0])
    d.add(qr_widget)
    renderPDF.draw(d, c, 70, height-320+55)  # desloca 30pt da esquerda do box
    # Texto explicativo
    text_x = 190
    c.setFont("Helvetica-Bold", 15); c.setFillColor(colors.HexColor("#F5D06D"))
    c.drawString(text_x, height-80, "Aprovar orçamento")
    c.setFont("Helvetica", 11); c.setFillColor(colors.white)
    c.drawString(text_x, height-102, "O cliente pode abrir a página de aprovação")
    c.drawString(text_x, height-120, "clicando no botão abaixo.")
    c.drawString(text_x, height-138, "Após isso o sistema poderá registrar")
    c.drawString(text_x, height-156, "a aprovação oficialmente.")
    # Link (URL visível)
    c.setFont("Helvetica", 8); c.setFillColor(colors.HexColor("#93C5FD"))
    c.drawString(text_x, height-180, approve_url[:75])
    # Botão "ABRIR APROVAÇÃO"
    btn_w = 190; btn_h = 38
    btn_x = text_x; btn_y = height-225
    c.setFillColor(colors.HexColor("#F5D06D"))
    c.roundRect(btn_x, btn_y, btn_w, btn_h, 10, fill=1, stroke=0)
    c.setFont("Helvetica-Bold", 12); c.setFillColor(colors.HexColor("#0B1020"))
    c.drawCentredString(btn_x + btn_w/2, btn_y+14, "ABRIR APROVAÇÃO")
    c.linkURL(approve_url, (btn_x, btn_y, btn_x+btn_w, btn_y+btn_h), relative=0)
    # Observações
    obs_y = height-370
    c.setFillColor(colors.HexColor("#10192C")); c.setStrokeColor(colors.HexColor("#2D3A52"))
    c.roundRect(40, obs_y, width-80, 90, 14, fill=1, stroke=1)
    c.setFont("Helvetica-Bold", 13); c.setFillColor(colors.HexColor("#F5D06D"))
    c.drawString(55, obs_y+62, "Observações")
    obs_text = quote_data.get("notes") or "Este orçamento foi gerado automaticamente e poderá ser revisado antes da aprovação final."
    c.setFont("Helvetica", 10); c.setFillColor(colors.white)
    draw_wrapped_text(obs_text, 55, obs_y+42, width-110)
    # Assinatura
    sign_y = 120
    c.setFont("Helvetica-Bold", 13); c.setFillColor(colors.white)
    c.drawString(50, sign_y+45, "Assinatura do responsável:")
    c.setStrokeColor(colors.HexColor("#F5D06D"))
    c.line(50, sign_y+30, 300, sign_y+30)
    c.setFont("Helvetica", 10); c.drawString(50, sign_y+5,  "Nome: _______________________________")
    c.drawString(50, sign_y-15, "Data: ____ / ____ / ______")
    c.setFont("Helvetica-Oblique", 8); c.setFillColor(colors.HexColor("#94A3B8"))
    c.drawRightString(width-margin, sign_y-15, "SaaS Orçamento Premium")
    draw_footer()

    c.save()
    buffer.seek(0)
    return buffer
