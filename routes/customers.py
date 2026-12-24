from flask import Blueprint, flash, redirect, render_template, request, url_for
from extensions import db
from models.billing import Bill
from models.customer import Customer, CustomerBusinessType, CustomerPricingCategory
from models.payment import CreditRecord, Payment
from routes.auth import login_required
from services.audit_service import log_action

customers_bp = Blueprint("customers", __name__, url_prefix="/admin/customers")


@customers_bp.route("/", methods=["GET", "POST"])
@login_required
def list_customers():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        if not name:
            flash("Customer name is required.", "danger")
        else:
            c = Customer(
                name=name,
                mobile=(request.form.get("mobile") or "").strip() or None,
                business_type_id=request.form.get("business_type_id", type=int) or None,
                pricing_category_id=request.form.get("pricing_category_id", type=int) or None,
                address=(request.form.get("address") or "").strip() or None,
                notes=(request.form.get("notes") or "").strip() or None,
                is_credit_eligible=request.form.get("is_credit_eligible") == "1",
            )
            db.session.add(c)
            db.session.flush()
            log_action("customer_created", "customer", c.id, {"name": name})
            db.session.commit()
            flash(f"Customer '{name}' registered.", "success")
            return redirect(url_for("customers.list_customers"))

    q = (request.args.get("q") or "").strip()
    query = Customer.query
    if q:
        query = query.filter((Customer.name.ilike(f"%{q}%")) | (Customer.mobile.ilike(f"%{q}%")))
    customers = query.order_by(Customer.name).all()
    return render_template(
        "admin/customers/list.html",
        customers=customers,
        business_types=CustomerBusinessType.query.filter_by(is_active=True).all(),
        pricing_categories=CustomerPricingCategory.query.filter_by(is_active=True).all(),
        q=q,
    )


@customers_bp.route("/<int:customer_id>")
@login_required
def detail(customer_id):
    c = db.session.get(Customer, customer_id)
    if not c:
        flash("Customer not found.", "danger")
        return redirect(url_for("customers.list_customers"))
    bills = c.bills.order_by(Bill.created_at.desc()).all()
    payments = c.payments.order_by(Payment.paid_at.desc()).all()
    credits = c.credit_records.order_by(CreditRecord.created_at.desc()).all()
    return render_template(
        "admin/customers/detail.html",
        customer=c,
        bills=bills,
        payments=payments,
        credits=credits,
        business_types=CustomerBusinessType.query.filter_by(is_active=True).all(),
        pricing_categories=CustomerPricingCategory.query.filter_by(is_active=True).all(),
    )


@customers_bp.route("/<int:customer_id>/edit", methods=["POST"])
@login_required
def edit_customer(customer_id):
    c = db.session.get(Customer, customer_id)
    if not c:
        flash("Customer not found.", "danger")
        return redirect(url_for("customers.list_customers"))
    c.name = (request.form.get("name") or c.name).strip()
    c.mobile = (request.form.get("mobile") or "").strip() or None
    c.business_type_id = request.form.get("business_type_id", type=int) or None
    c.pricing_category_id = request.form.get("pricing_category_id", type=int) or None
    c.address = (request.form.get("address") or "").strip() or None
    c.notes = (request.form.get("notes") or "").strip() or None
    c.is_credit_eligible = request.form.get("is_credit_eligible") == "1"
    log_action("customer_updated", "customer", c.id, {"name": c.name})
    db.session.commit()
    flash("Customer details updated.", "success")
    return redirect(url_for("customers.detail", customer_id=c.id))
