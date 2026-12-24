from decimal import Decimal, InvalidOperation
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from extensions import db
from models.payment import CreditRecord, Payment
from routes.auth import login_required
from services.audit_service import log_action

payments_bp = Blueprint("payments", __name__, url_prefix="/admin/payments")


@payments_bp.route("/")
@login_required
def index():
    payments = Payment.query.order_by(Payment.paid_at.desc()).limit(100).all()
    open_credits = (
        CreditRecord.query.filter(CreditRecord.status.in_(["open", "partial"]))
        .order_by(CreditRecord.due_date.asc())
        .all()
    )
    total_pending = sum(float(c.remaining_balance) for c in open_credits)
    overdue_count = sum(1 for c in open_credits if c.is_overdue)
    return render_template(
        "admin/payments/index.html",
        payments=payments,
        open_credits=open_credits,
        total_pending=total_pending,
        overdue_count=overdue_count,
    )


@payments_bp.route("/credit/<int:credit_id>/pay", methods=["POST"])
@login_required
def pay_credit_installment(credit_id):
    cr = db.session.get(CreditRecord, credit_id)
    if not cr or cr.status not in ("open", "partial"):
        flash("Credit record not found or already settled.", "danger")
        return redirect(url_for("payments.index"))

    method = request.form.get("payment_method") or "cash"
    ref_no = (request.form.get("reference_no") or "").strip() or None
    notes = (request.form.get("notes") or "").strip() or None
    try:
        amount = Decimal(str(request.form.get("amount") or "0")).quantize(Decimal("0.01"))
    except InvalidOperation:
        amount = Decimal("0.00")

    if amount <= 0:
        flash("Payment amount must be greater than zero.", "danger")
        return redirect(request.referrer or url_for("payments.index"))
    if amount > Decimal(str(cr.remaining_balance)):
        flash("Amount cannot exceed remaining balance.", "danger")
        return redirect(request.referrer or url_for("payments.index"))

    payment = Payment(
        bill_id=cr.bill_id,
        customer_id=cr.customer_id,
        payment_method=method,
        amount=amount,
        reference_no=ref_no,
        payment_type="credit_installment",
        notes=notes or f"Credit installment for {cr.bill.bill_number}",
        recorded_by=session["admin_id"],
    )
    db.session.add(payment)

    cr.paid_amount = Decimal(str(cr.paid_amount)) + amount
    cr.remaining_balance = Decimal(str(cr.remaining_balance)) - amount
    if cr.remaining_balance <= Decimal("0.00"):
        cr.remaining_balance = Decimal("0.00")
        cr.status = "settled"
    else:
        cr.status = "partial"

    # Update parent bill payment totals
    bill = cr.bill
    if method == "cash":
        bill.cash_paid = Decimal(str(bill.cash_paid)) + amount
    else:
        bill.upi_paid = Decimal(str(bill.upi_paid)) + amount
    bill.total_paid = Decimal(str(bill.total_paid)) + amount
    bill.remaining_balance = Decimal(str(bill.remaining_balance)) - amount
    if bill.remaining_balance <= Decimal("0.00"):
        bill.remaining_balance = Decimal("0.00")
        bill.payment_status = "paid"
    else:
        bill.payment_status = "partial"

    log_action("credit_installment_recorded", "credit_record", cr.id, {
        "amount": str(amount), "method": method, "bill_number": bill.bill_number
    })
    db.session.commit()
    flash(f"Recorded ₹{amount:.2f} ({method.upper()}) for {bill.bill_number}.", "success")
    return redirect(request.referrer or url_for("payments.index"))
