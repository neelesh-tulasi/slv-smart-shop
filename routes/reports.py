from datetime import date, datetime, time, timedelta
from flask import Blueprint, render_template, request
from sqlalchemy import func
from extensions import db
from models.billing import Bill, BillItem
from models.customer import Customer
from models.product import Category, Product
from routes.auth import login_required
from services.stock_service import get_low_stock_items

reports_bp = Blueprint("reports", __name__, url_prefix="/admin/reports")


@reports_bp.route("/")
@login_required
def index():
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

    # Product sales aggregation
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

    # Category-wise sales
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

    # Customer summary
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
        customer_rows=customer_rows,
        low_stock=low_stock,
    )
