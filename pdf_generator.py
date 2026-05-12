from io import BytesIO
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib import colors

def generate_pdf(quote_data):
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4

    def draw_header():
        c.setFillColor(colors.HexColor("#111827"))
        c.rect(0, 0, width, height, fill=1)

        c.setFillColor(colors.HexColor("#F5D06F"))
        c.setFont("Helvetica-Bold", 22)
        c.drawString(50, height - 60, "ORÇAMENTO PREMIUM")

        c.setStrokeColor(colors.HexColor("#F5D06F"))
        c.setLineWidth(1)
        c.line(50, height - 70, width - 50, height - 70)

    draw_header()

    y = height - 110
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, y, f"Cliente: {quote_data['client_name']}")
    y -= 18
    c.drawString(50, y, f"Negócio: {quote_data['business_name']}")
    y -= 18
    c.drawString(50, y, f"WhatsApp: {quote_data['whatsapp']}")
    y -= 28

    c.setFont("Helvetica-Bold", 11)
    c.drawString(50, y, "Serviços")
    y -= 18

    c.setFont("Helvetica", 10)

    for item in quote_data["services"]:
        texto = f"- {item['servico']} | Qtd: {item['quantidade']} | Unit: R$ {item['preco_unitario']:.2f} | Total: R$ {item['total_item']:.2f}"
        c.drawString(50, y, texto)
        y -= 16

    y -= 10
    c.setStrokeColor(colors.HexColor("#F5D06F"))
    c.line(50, y, width - 50, y)
    y -= 25

    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, y, f"Subtotal: R$ {quote_data['subtotal']:.2f}")
    y -= 18
    c.drawString(50, y, f"Desconto: R$ {quote_data['discount']:.2f}")
    y -= 18
    c.drawString(50, y, f"Taxa extra: R$ {quote_data['extra_fee']:.2f}")
    y -= 18
    c.setFont("Helvetica-Bold", 14)
    c.drawString(50, y, f"TOTAL FINAL: R$ {quote_data['total']:.2f}")

    c.setFont("Helvetica-Oblique", 9)
    c.setFillColor(colors.HexColor("#D1D5DB"))
    c.drawString(50, 40, "Documento gerado automaticamente pelo Sistema de Orçamento Premium.")

    c.save()
    buffer.seek(0)
    return buffer