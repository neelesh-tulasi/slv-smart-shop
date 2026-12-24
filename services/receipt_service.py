import io
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from models.admin import Setting


def _fmt_qty(val) -> str:
    f = float(val)
    return str(int(f)) if f.is_integer() else f"{f:.3g}"


def generate_bill_pdf(bill) -> bytes:
    """Generate a clean, professional PDF receipt for a confirmed bill."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=15 * mm,
        leftMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ShopTitle",
        parent=styles["Heading1"],
        fontSize=15,
        leading=19,
        textColor=colors.HexColor("#5B2333"),
        alignment=1,
        spaceAfter=4,
    )
    sub_style = ParagraphStyle(
        "ShopSub",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#444444"),
        alignment=1,
        spaceAfter=10,
    )
    normal = styles["Normal"]
    small = ParagraphStyle("Small", parent=normal, fontSize=8.5, textColor=colors.HexColor("#555555"))

    shop_name = Setting.get(
        "shop_name", "SRI LAKSHMI VENKATESHWARA TAILORING MATERIALS AND AGARBATHIS"
    )
    shop_address = Setting.get("shop_address", "")
    shop_phone = Setting.get("shop_phone", "")

    elements = []
    elements.append(Paragraph(shop_name, title_style))
    meta_parts = []
    if shop_address:
        meta_parts.append(shop_address)
    if shop_phone:
        meta_parts.append(f"Phone: {shop_phone}")
    if meta_parts:
        elements.append(Paragraph(" | ".join(meta_parts), sub_style))
    else:
        elements.append(Spacer(1, 4 * mm))

    # Bill header info table
    status_note = " (CANCELLED)" if bill.status == "cancelled" else ""
    info_data = [
        [
            Paragraph(f"<b>Bill No:</b> {bill.bill_number}{status_note}", normal),
            Paragraph(f"<b>Date:</b> {bill.created_at.strftime('%d-%b-%Y %I:%M %p')}", normal),
        ],
        [
            Paragraph(f"<b>Customer:</b> {bill.customer_name_snapshot}", normal),
            Paragraph(f"<b>Mobile:</b> {bill.customer_mobile_snapshot or '-'}", normal),
        ],
    ]
    info_table = Table(info_data, colWidths=[100 * mm, 80 * mm])
    info_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FAF6F0")),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#D8C7B8")),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(info_table)
    elements.append(Spacer(1, 6 * mm))

    # Items table
    rows = [["#", "Product", "Paid Qty", "Free Qty", "Rate (Rs.)", "Disc.", "Total (Rs.)"]]
    for idx, item in enumerate(bill.items.all(), start=1):
        name_text = item.product_name_snapshot
        if item.variant_label_snapshot:
            name_text += f"\n({item.variant_label_snapshot})"
        rows.append(
            [
                str(idx),
                Paragraph(name_text, normal),
                f"{_fmt_qty(item.paid_qty)} {item.unit_snapshot}",
                _fmt_qty(item.free_qty) if float(item.free_qty) > 0 else "-",
                f"{float(item.actual_unit_price):.2f}",
                f"{float(item.discount_amount):.2f}" if float(item.discount_amount) > 0 else "-",
                f"{float(item.line_total):.2f}",
            ]
        )

    item_table = Table(
        rows,
        colWidths=[10 * mm, 64 * mm, 24 * mm, 18 * mm, 22 * mm, 18 * mm, 24 * mm],
        repeatRows=1,
    )
    item_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#5B2333")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 9),
                ("ALIGN", (0, 0), (0, -1), "CENTER"),
                ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D5D5D5")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FCFBF9")]),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(item_table)
    elements.append(Spacer(1, 5 * mm))

    # Totals & payment summary
    summary_rows = [
        ["Subtotal", f"Rs. {float(bill.subtotal_amount):.2f}"],
    ]
    if float(bill.item_discount_total) > 0:
        summary_rows.append(["Item Discounts", f"- Rs. {float(bill.item_discount_total):.2f}"])
    if float(bill.bill_discount_amount) > 0:
        summary_rows.append(["Bill Discount", f"- Rs. {float(bill.bill_discount_amount):.2f}"])
    summary_rows.append(["Grand Total", f"Rs. {float(bill.total_amount):.2f}"])
    summary_rows.append(["Cash Paid", f"Rs. {float(bill.cash_paid):.2f}"])
    summary_rows.append(["UPI Paid", f"Rs. {float(bill.upi_paid):.2f}"])
    if float(bill.credit_amount) > 0:
        summary_rows.append(["Credit Amount", f"Rs. {float(bill.credit_amount):.2f}"])
    summary_rows.append(["Remaining Balance", f"Rs. {float(bill.remaining_balance):.2f}"])
    summary_rows.append(["Payment Status", bill.payment_status.upper()])

    sum_table = Table(summary_rows, colWidths=[48 * mm, 38 * mm], hAlign="RIGHT")
    sum_table.setStyle(
        TableStyle(
            [
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D5D5D5")),
                ("BACKGROUND", (0, 0), (-1, -1), colors.white),
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(sum_table)
    elements.append(Spacer(1, 8 * mm))

    if bill.status == "cancelled" and bill.cancel_reason:
        elements.append(Paragraph(f"<b>Cancellation Reason:</b> {bill.cancel_reason}", normal))
        elements.append(Spacer(1, 4 * mm))

    elements.append(
        Paragraph("Thank you for shopping with us! Visit again.", small)
    )
    doc.build(elements)
    buffer.seek(0)
    return buffer.getvalue()
