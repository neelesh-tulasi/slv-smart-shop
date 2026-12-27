import json
import uuid
from flask import Blueprint, Response, flash, jsonify, redirect, render_template, request, session, url_for
from extensions import db
from models.billing import Bill
from models.customer import Customer
from models.product import Product
from models.selection import CustomerSelection
from routes.auth import login_required
from services.billing_service import create_confirmed_bill, cancel_bill, record_bill_payment
from services.pricing_service import get_reference_price_info
from services.receipt_service import generate_bill_pdf
from services.whatsapp_service import build_whatsapp_receipt_text, build_whatsapp_share_url

billing_bp = Blueprint("billing", __name__, url_prefix="/admin/billing")


@billing_bp.route("/")
@login_required
def list_bills():
    status = request.args.get("status", "all")
    q = (request.args.get("q") or "").strip()
    query = Bill.query
    if status in ("confirmed", "cancelled"):
        query = query.filter_by(status=status)
    elif status in ("paid", "partial", "credit", "unpaid"):
        query = query.filter_by(payment_status=status, status="confirmed")
    if q:
        query = query.filter(
            (Bill.bill_number.ilike(f"%{q}%")) | (Bill.customer_name_snapshot.ilike(f"%{q}%"))
        )
    bills = query.order_by(Bill.created_at.desc()).limit(100).all()
    return render_template("admin/billing/list.html", bills=bills, status=status, q=q)


@billing_bp.route("/new", methods=["GET", "POST"])
@login_required
def new_bill():
    if request.method == "POST":
        raw_items = request.form.get("items_json") or "[]"
        try:
            items_data = json.loads(raw_items)
        except json.JSONDecodeError:
            flash("Invalid bill items data.", "danger")
            return redirect(url_for("billing.new_bill"))

        customer_id = request.form.get("customer_id", type=int) or None
        selection_id = request.form.get("selection_id", type=int) or None
        try:
            bill = create_confirmed_bill(
                admin_id=session["admin_id"],
                items_data=items_data,
                cash_paid=request.form.get("cash_paid") or 0,
                upi_paid=request.form.get("upi_paid") or 0,
                credit_amount=request.form.get("credit_amount") or 0,
                customer_id=customer_id,
                walkin_name=request.form.get("walkin_name"),
                walkin_mobile=request.form.get("walkin_mobile"),
                selection_id=selection_id,
                bill_discount_amount=request.form.get("bill_discount_amount") or 0,
                notes=request.form.get("notes"),
                credit_approved=request.form.get("credit_approved") == "1",
                credit_due_days=request.form.get("credit_due_days", type=int) or 25,
                credit_approval_note=request.form.get("credit_approval_note"),
                upi_reference=request.form.get("upi_reference"),
                idempotency_token=request.form.get("idempotency_token") or None,
            )
            db.session.commit()
            flash(f"Bill {bill.bill_number} confirmed!", "success")
            return redirect(url_for("billing.view_bill", bill_id=bill.id))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "danger")
            return redirect(request.url)

    customers = Customer.query.filter_by(is_active=True).order_by(Customer.name).all()
    prefill_items = []
    selection = None
    matched_customer_id = None
    sel_id = request.args.get("selection_id", type=int)
    if sel_id:
        selection = db.session.get(CustomerSelection, sel_id)
        if not selection:
            flash("Customer selection not found.", "danger")
            return redirect(url_for("selections.list_selections"))
        if selection.converted_bill_id or selection.status in ("bill_created", "converted_to_bill"):
            flash(f"A bill has already been created for {selection.reference_no}.", "warning")
            return redirect(url_for("billing.view_bill", bill_id=selection.converted_bill_id))
        if selection.status != "verified":
            flash("Please verify this selection ('Verified – Ready for Billing') before creating a bill.", "warning")
            return redirect(url_for("selections.detail", sel_id=selection.id))

        if selection.customer_mobile:
            matched = Customer.query.filter_by(mobile=selection.customer_mobile, is_active=True).first()
            if matched:
                matched_customer_id = matched.id

        for si in selection.items.all():
            if not si.is_available:
                continue
            qty = float(si.effective_qty)
            if qty <= 0:
                continue
            ref = get_reference_price_info(si.product_id, si.variant_id, matched_customer_id)
            prefill_items.append(
                {
                    "product_id": si.product_id,
                    "variant_id": si.variant_id,
                    "product_name": si.product_name_snapshot,
                    "variant_label": si.variant_label_snapshot or "",
                    "unit": si.unit_snapshot,
                    "paid_qty": qty,
                    "free_qty": 0,
                    "unit_price": "",
                    "discount": 0,
                    "ref_info": ref,
                }
            )

    return render_template(
        "admin/billing/new.html",
        customers=customers,
        selection=selection,
        matched_customer_id=matched_customer_id,
        prefill_items_json=json.dumps(prefill_items),
        idempotency_token=uuid.uuid4().hex,
    )


@billing_bp.route("/api/search-products")
@login_required
def search_products_api():
    q = (request.args.get("q") or "").strip()
    customer_id = request.args.get("customer_id", type=int) or None
    query = Product.query.filter_by(is_active=True)
    if q:
        query = query.filter(Product.name.ilike(f"%{q}%"))
    products = query.order_by(Product.name).limit(20).all()

    results = []
    for p in products:
        if p.has_variants and p.active_variants:
            for v in p.active_variants:
                ref = get_reference_price_info(p.id, v.id, customer_id)
                results.append(
                    {
                        "product_id": p.id,
                        "variant_id": v.id,
                        "product_name": p.name,
                        "variant_label": v.variant_label,
                        "unit": v.effective_unit,
                        "stock_display": v.stock_display,
                        "is_agarbathi": p.is_agarbathi,
                        "ref_info": ref,
                    }
                )
        else:
            ref = get_reference_price_info(p.id, None, customer_id)
            results.append(
                {
                    "product_id": p.id,
                    "variant_id": None,
                    "product_name": p.name,
                    "variant_label": "",
                    "unit": p.unit,
                    "stock_display": p.stock_display,
                    "is_agarbathi": p.is_agarbathi,
                    "ref_info": ref,
                }
            )
    return jsonify(results)


@billing_bp.route("/<int:bill_id>")
@login_required
def view_bill(bill_id):
    bill = db.session.get(Bill, bill_id)
    if not bill:
        flash("Bill not found.", "danger")
        return redirect(url_for("billing.list_bills"))
    wa_text = build_whatsapp_receipt_text(bill)
    wa_url = build_whatsapp_share_url(bill)
    return render_template("admin/billing/view.html", bill=bill, wa_text=wa_text, wa_url=wa_url)


@billing_bp.route("/<int:bill_id>/pdf")
@login_required
def bill_pdf(bill_id):
    bill = db.session.get(Bill, bill_id)
    if not bill:
        flash("Bill not found.", "danger")
        return redirect(url_for("billing.list_bills"))
    pdf_bytes = generate_bill_pdf(bill)
    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{bill.bill_number}.pdf"'},
    )


@billing_bp.route("/<int:bill_id>/pay", methods=["POST"])
@login_required
def record_payment(bill_id):
    try:
        bill = record_bill_payment(
            bill_id=bill_id,
            admin_id=session["admin_id"],
            amount=request.form.get("amount") or 0,
            payment_method=request.form.get("payment_method") or "cash",
            reference_no=request.form.get("reference_no"),
            notes=request.form.get("notes"),
        )
        db.session.commit()
        flash(f"Payment recorded! Bill status is now {bill.payment_status.upper()}.", "success")
    except ValueError as e:
        db.session.rollback()
        flash(str(e), "danger")
    return redirect(url_for("billing.view_bill", bill_id=bill_id))


@billing_bp.route("/<int:bill_id>/cancel", methods=["POST"])
@login_required
def cancel(bill_id):
    reason = request.form.get("reason") or ""
    try:
        bill = cancel_bill(bill_id, session["admin_id"], reason)
        db.session.commit()
        flash(f"Bill {bill.bill_number} cancelled and stock reversed.", "warning")
    except ValueError as e:
        db.session.rollback()
        flash(str(e), "danger")
    return redirect(url_for("billing.view_bill", bill_id=bill_id))
