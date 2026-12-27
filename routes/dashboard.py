from datetime import date, datetime, time, timedelta
from flask import Blueprint, redirect, render_template, session, url_for
from models.billing import Bill
from models.customer import Customer
from models.payment import CreditRecord
from models.product import Product
from models.selection import CustomerSelection
from models.supplier import Purchase
from routes.auth import login_required
from services.stock_service import get_category_stock_setup_summary, get_low_stock_items

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/")
def root():
    if session.get("admin_id"):
        return redirect(url_for("dashboard.index"))
    return redirect(url_for("customer_select.index"))


@dashboard_bp.route("/admin")
@dashboard_bp.route("/admin/dashboard")
@login_required
def index():
    today = date.today()
    start_today = datetime.combine(today, time.min)
    end_today = datetime.combine(today, time.max)
    start_week = datetime.combine(today - timedelta(days=6), time.min)
    start_month = datetime.combine(today.replace(day=1), time.min)

    todays_bills = Bill.query.filter(
        Bill.status == "confirmed",
        Bill.created_at >= start_today,
        Bill.created_at <= end_today,
    ).all()
    week_bills = Bill.query.filter(
        Bill.status == "confirmed",
        Bill.created_at >= start_week,
        Bill.created_at <= end_today,
    ).all()
    month_bills = Bill.query.filter(
        Bill.status == "confirmed",
        Bill.created_at >= start_month,
        Bill.created_at <= end_today,
    ).all()

    total_sales = sum(float(b.total_amount) for b in todays_bills)
    weekly_sales = sum(float(b.total_amount) for b in week_bills)
    monthly_sales = sum(float(b.total_amount) for b in month_bills)
    cash_sales = sum(float(b.cash_paid) for b in todays_bills)
    upi_sales = sum(float(b.upi_paid) for b in todays_bills)
    credit_sales = sum(float(b.credit_amount) for b in todays_bills)

    # 7-day chart series
    chart_labels = []
    chart_values = []
    for offset in range(6, -1, -1):
        d = today - timedelta(days=offset)
        day_total = sum(
            float(b.total_amount)
            for b in week_bills
            if b.created_at.date() == d
        )
        chart_labels.append(d.strftime("%d %b"))
        chart_values.append(round(day_total, 2))

    open_credits = CreditRecord.query.filter(CreditRecord.status.in_(["open", "partial"])).all()
    total_pending_credit = sum(float(c.remaining_balance) for c in open_credits)
    overdue_credit_count = sum(1 for c in open_credits if c.is_overdue)

    new_selections = CustomerSelection.query.filter_by(status="new").count()
    active_products_count = Product.query.filter_by(is_active=True).count()
    total_customers = Customer.query.filter_by(is_active=True).count()
    stock_setup_summary = get_category_stock_setup_summary()
    total_pending_setup = sum(s["pending_count"] for s in stock_setup_summary)
    low_stock_items = get_low_stock_items()

    recent_bills = Bill.query.order_by(Bill.created_at.desc()).limit(6).all()
    recent_selections = (
        CustomerSelection.query.filter(
            CustomerSelection.status.in_(["new", "under_review", "verified", "availability_checked"])
        )
        .order_by(CustomerSelection.created_at.desc())
        .limit(6)
        .all()
    )
    recent_purchases = Purchase.query.order_by(Purchase.purchase_date.desc(), Purchase.id.desc()).limit(5).all()

    return render_template(
        "admin/dashboard.html",
        total_sales=total_sales,
        weekly_sales=weekly_sales,
        monthly_sales=monthly_sales,
        bill_count=len(todays_bills),
        cash_sales=cash_sales,
        upi_sales=upi_sales,
        credit_sales=credit_sales,
        total_pending_credit=total_pending_credit,
        overdue_credit_count=overdue_credit_count,
        new_selections=new_selections,
        active_products_count=active_products_count,
        total_customers=total_customers,
        total_pending_setup=total_pending_setup,
        low_stock_count=len(low_stock_items),
        stock_setup_summary=stock_setup_summary,
        recent_bills=recent_bills,
        recent_selections=recent_selections,
        recent_purchases=recent_purchases,
        chart_labels=chart_labels,
        chart_values=chart_values,
    )
