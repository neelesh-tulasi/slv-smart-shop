from urllib.parse import quote
from models.admin import Setting


def _fmt_qty(val) -> str:
    f = float(val)
    return str(int(f)) if f.is_integer() else f"{f:.3g}"


def build_whatsapp_receipt_text(bill) -> str:
    shop_name = Setting.get(
        "shop_name", "SRI LAKSHMI VENKATESHWARA TAILORING MATERIALS AND AGARBATHIS"
    )
    lines = [
        f"*{shop_name}*",
        f"Bill No: *{bill.bill_number}*",
        f"Date: {bill.created_at.strftime('%d-%b-%Y %I:%M %p')}",
        f"Customer: {bill.customer_name_snapshot}",
        "------------------------",
    ]
    for idx, item in enumerate(bill.items.all(), start=1):
        label = item.product_name_snapshot
        if item.variant_label_snapshot:
            label += f" ({item.variant_label_snapshot})"
        qty_text = f"{_fmt_qty(item.paid_qty)} {item.unit_snapshot}"
        if float(item.free_qty) > 0:
            qty_text += f" + {_fmt_qty(item.free_qty)} FREE"
        lines.append(f"{idx}. {label}")
        lines.append(f"   {qty_text} x ₹{float(item.actual_unit_price):.2f} = ₹{float(item.line_total):.2f}")
        if float(item.discount_amount) > 0:
            lines.append(f"   (Discount: ₹{float(item.discount_amount):.2f})")

    lines.extend(
        [
            "------------------------",
            f"*Total: ₹{float(bill.total_amount):.2f}*",
            f"Cash: ₹{float(bill.cash_paid):.2f} | UPI: ₹{float(bill.upi_paid):.2f}",
        ]
    )
    if float(bill.credit_amount) > 0:
        lines.append(f"Credit: ₹{float(bill.credit_amount):.2f}")
    lines.append(f"Balance: ₹{float(bill.remaining_balance):.2f}")
    lines.append(f"Status: *{bill.payment_status.upper()}*")
    lines.append("Thank you for your visit!")
    return "\n".join(lines)


def build_whatsapp_share_url(bill) -> str:
    text = build_whatsapp_receipt_text(bill)
    encoded = quote(text)
    mobile = (bill.customer_mobile_snapshot or "").strip()
    digits = "".join(ch for ch in mobile if ch.isdigit())
    if len(digits) == 10:
        return f"https://wa.me/91{digits}?text={encoded}"
    if len(digits) > 10:
        return f"https://wa.me/{digits}?text={encoded}"
    return f"https://wa.me/?text={encoded}"
