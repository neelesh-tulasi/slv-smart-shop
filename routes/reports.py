import csv
import io
from datetime import date, datetime, time, timedelta
from flask import Blueprint, Response, render_template, request
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from sqlalchemy import func
from extensions import db
from models.admin import Setting
from models.billing import Bill, BillItem
from models.customer import Customer
from models.inventory import StockMovement
from models.product import Category, Product
from models.supplier import Purchase
from routes.auth import login_required
from services.stock_service import get_low_stock_items

reports_bp = Blueprint("reports", __name__, url_prefix="/admin/reports")


def _resolve_date_range():
    period = request.args.get("period", "today")
    today = date.today()
    start_str = request.args.get("start_date")
    end_str = request.args.get("end_date")

    if period == "today":
        start_date, end_date = today, today
    elif period == "week":
        start_date, end_date = today - timedelta(days=6), today
    elif period == "month":
        start_date, end_date = today.replace(day=1), today
    elif period == "custom" and start_str and end_str:
        try:
            start_date = date.fromisoformat(start_str)
            end_date = date.fromisoformat(end_str)
        except ValueError:
            start_date, end_date = today, today
    else:
        start_date, end_date = today, today
    return period, start_date, end_date


def _get_report_data(start_date: date, end_date: date):
    start_dt = datetime.combine(start_date, time.min)
    end_dt = datetime.combine(end_date, time.max)

    bills = Bill.query.filter(
        Bill.status == "confirmed",
        Bill.created_at >= start_dt,
        Bill.created_at <= end_dt,
    ).order_by(Bill.created_at.desc()).all()

    summary = {
        "bill_count": len(bills),
        "total_sales": sum(float(b.total_amount) for b in bills),
        "cash_received": sum(float(b.cash_paid) for b in bills),
        "upi_received": sum(float(b.upi_paid) for b in bills),
        "credit_sales": sum(float(b.credit_amount) for b in bills),
        "pending_balance": sum(float(b.remaining_balance) for b in bills),
    }

    product_stats = (
        db.session.query(
            BillItem.product_name_snapshot,
            func.sum(BillItem.paid_qty).label("paid_qty"),
            func.sum(BillItem.free_qty).label("free_qty"),
            func.sum(BillItem.line_total).label("sales_amount"),
        )
        .join(Bill)
        .filter(Bill.status == "confirmed", Bill.created_at >= start_dt, Bill.created_at <= end_dt)
        .group_by(BillItem.product_name_snapshot)
        .order_by(func.sum(BillItem.line_total).desc())
        .all()
    )

    category_stats = (
        db.session.query(
            Category.name,
            func.sum(BillItem.line_total).label("sales_amount"),
        )
        .select_from(BillItem)
        .join(Bill, BillItem.bill_id == Bill.id)
        .join(Product, BillItem.product_id == Product.id)
        .join(Category, Product.category_id == Category.id)
        .filter(Bill.status == "confirmed", Bill.created_at >= start_dt, Bill.created_at <= end_dt)
        .group_by(Category.name)
        .order_by(func.sum(BillItem.line_total).desc())
        .all()
    )

    purchases = Purchase.query.filter(
        Purchase.status == "confirmed",
        Purchase.purchase_date >= start_date,
        Purchase.purchase_date <= end_date,
    ).order_by(Purchase.purchase_date.desc()).all()

    adjustments = StockMovement.query.filter(
        StockMovement.movement_type.in_(["manual_adjustment", "damaged_adjustment"]),
        StockMovement.created_at >= start_dt,
        StockMovement.created_at <= end_dt,
    ).order_by(StockMovement.created_at.desc()).all()

    return summary, bills, product_stats, category_stats, purchases, adjustments


@reports_bp.route("/")
@login_required
def index():
    period, start_date, end_date = _resolve_date_range()
    summary, bills, product_stats, category_stats, purchases, adjustments = _get_report_data(start_date, end_date)

    customers = Customer.query.filter_by(is_active=True).order_by(Customer.name).all()
    customer_rows = []
    for c in customers:
        c_bills = c.bills.filter_by(status="confirmed").all()
        last_bill = max((b.created_at for b in c_bills), default=None)
        customer_rows.append(
            {
                "customer": c,
                "bill_count": len(c_bills),
                "total_purchases": sum(float(b.total_amount) for b in c_bills),
                "total_paid": sum(float(b.total_paid) for b in c_bills),
                "outstanding": c.outstanding_balance,
                "last_purchase": last_bill,
            }
        )

    low_stock = get_low_stock_items()

    return render_template(
        "admin/reports/index.html",
        period=period,
        start_date=start_date,
        end_date=end_date,
        summary=summary,
        bills=bills,
        product_stats=product_stats,
        category_stats=category_stats,
        purchases=purchases,
        adjustments=adjustments,
        customer_rows=customer_rows,
        low_stock=low_stock,
    )


@reports_bp.route("/export/csv")
@login_required
def export_csv():
    _, start_date, end_date = _resolve_date_range()
    summary, bills, _, _, _, _ = _get_report_data(start_date, end_date)

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Bill Number", "Date", "Customer", "Subtotal", "Discount", "Total", "Cash", "UPI", "Credit", "Balance", "Status"])
    for b in bills:
        writer.writerow([
            b.bill_number,
            b.created_at.strftime("%Y-%m-%d %H:%M"),
            b.customer_name_snapshot,
            f"{float(b.subtotal_amount):.2f}",
            f"{float(b.item_discount_total + b.bill_discount_amount):.2f}",
            f"{float(b.total_amount):.2f}",
            f"{float(b.cash_paid):.2f}",
            f"{float(b.upi_paid):.2f}",
            f"{float(b.credit_amount):.2f}",
            f"{float(b.remaining_balance):.2f}",
            b.payment_status.upper(),
        ])
    writer.writerow([])
    writer.writerow(["TOTAL SALES", f"{summary['total_sales']:.2f}", "CASH", f"{summary['cash_received']:.2f}", "UPI", f"{summary['upi_received']:.2f}", "CREDIT", f"{summary['credit_sales']:.2f}"])

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f'attachment; filename="slv_sales_{start_date}_{end_date}.csv"'},
    )


@reports_bp.route("/export/pdf")
@login_required
def export_pdf():
    _, start_date, end_date = _resolve_date_range()
    summary, bills, product_stats, _, _, _ = _get_report_data(start_date, end_date)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, rightMargin=15 * mm, leftMargin=15 * mm, topMargin=15 * mm, bottomMargin=15 * mm)
    styles = getSampleStyleSheet()
    shop_name = Setting.get("shop_name", "SRI LAKSHMI VENKATESHWARA TAILORING MATERIALS AND AGARBATHIS")
    elements = [
        Paragraph(f"<b>{shop_name}</b>", styles["Heading3"]),
        Paragraph(f"Sales Report: {start_date.strftime('%d-%b-%Y')} to {end_date.strftime('%d-%b-%Y')}", styles["Normal"]),
        Spacer(1, 5 * mm),
    ]

    sum_table = Table([
        ["Total Bills", str(summary["bill_count"]), "Total Sales", f"Rs. {summary['total_sales']:.2f}"],
        ["Cash Received", f"Rs. {summary['cash_received']:.2f}", "UPI Received", f"Rs. {summary['upi_received']:.2f}"],
        ["Credit Sales", f"Rs. {summary['credit_sales']:.2f}", "Pending Balance", f"Rs. {summary['pending_balance']:.2f}"],
    ], colWidths=[38 * mm, 45 * mm, 38 * mm, 45 * mm])
    sum_table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#FAF6F0")),
        ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#FAF6F0")),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]))
    elements.append(sum_table)
    elements.append(Spacer(1, 6 * mm))

    if bills:
        rows = [["Bill No", "Date", "Customer", "Total (Rs.)", "Paid (Rs.)", "Status"]]
        for b in bills[:50]:
            rows.append([
                b.bill_number,
                b.created_at.strftime("%d-%b %H:%M"),
                b.customer_name_snapshot[:24],
                f"{float(b.total_amount):.2f}",
                f"{float(b.total_paid):.2f}",
                b.payment_status.upper(),
            ])
        t = Table(rows, colWidths=[30 * mm, 28 * mm, 48 * mm, 25 * mm, 25 * mm, 22 * mm], repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#5B2333")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey),
            ("ALIGN", (3, 0), (4, -1), "RIGHT"),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("PADDING", (0, 0), (-1, -1), 4),
        ]))
        elements.append(t)

    doc.build(elements)
    buf.seek(0)
    return Response(
        buf.getvalue(),
        mimetype="application/pdf",
        headers={"Content-Disposition": f'inline; filename="slv_report_{start_date}_{end_date}.pdf"'},
    )
