"""One-page PDF of a bill."""
from fpdf import FPDF

from .months import month_name


def bill_pdf(bill, history, money):
    # The built-in PDF fonts have no rupee sign, so amounts say "Rs."
    def rs(amount):
        return "Rs. " + money(amount, 2).replace("₹", "")

    def safe(text):
        return text.replace("₹", "Rs. ").replace("–", "-").encode("latin-1", "replace").decode("latin-1")

    pdf = FPDF(format="A4")
    pdf.set_title(f"Electricity bill, {month_name(bill['month'])}")
    pdf.set_margins(20, 20)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 20)
    pdf.cell(0, 10, f"Electricity bill, {month_name(bill['month'])}", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(90)
    pdf.cell(0, 6, safe(f"Rates used: {bill['tariff_name']}"), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(6)

    pdf.set_text_color(20)
    pdf.set_font("Helvetica", "B", 30)
    pdf.cell(0, 14, rs(bill["total"]), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)
    pdf.cell(0, 7, f"for {bill['units']:g} units", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(6)

    def row(left, middle, right, bold=False):
        pdf.set_font("Helvetica", "B" if bold else "", 11)
        pdf.cell(80, 9, left, border="B")
        pdf.cell(50, 9, middle, border="B", align="R")
        pdf.cell(40, 9, right, border="B", align="R", new_x="LMARGIN", new_y="NEXT")

    pdf.set_draw_color(200)
    row("Charge", "How", "Amount", bold=True)
    for line in bill["lines"]:
        span = f"Units {line['start'] + 1:f} to {line['end']:f}" if line["end"] else f"Units above {line['start']:f}"
        row(span, f"{float(line['units']):g} x Rs. {line['rate']}", rs(line["amount"]))
    row("Fixed charge", "", rs(bill["fixed"]))
    row("Electricity duty", f"{bill['duty_percent']:f}%", rs(bill["duty"]))
    row("Total", "", rs(bill["total"]), bold=True)
    if bill["printed"] is not None:
        row("Amount on the printed bill", "", rs(bill["printed"]))
    pdf.ln(10)

    recent = [b for b in history if b["month"] <= bill["month"]][-6:]
    if len(recent) > 1:
        pdf.set_font("Helvetica", "B", 11)
        pdf.cell(0, 8, "Units in recent months", new_x="LMARGIN", new_y="NEXT")
        top = max(b["units"] for b in recent) or 1
        for b in recent:
            y, width = pdf.get_y(), 100 * b["units"] / top
            pdf.set_font("Helvetica", "B" if b["month"] == bill["month"] else "", 10)
            pdf.cell(30, 7, month_name(b["month"], short=True))
            pdf.set_fill_color(37, 125, 224)
            if width:
                pdf.rect(50, y + 1.5, width, 4, style="F")
            pdf.set_xy(52 + width, y)
            pdf.cell(30, 7, f"{b['units']:g}", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(6)

    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(90)
    pdf.multi_cell(0, 5, "Worked out by Bill Ahead from the units and rates you entered. "
                         "This is an estimate, not a bill from your electricity company.")
    return bytes(pdf.output())
