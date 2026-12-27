from decimal import Decimal, InvalidOperation
from flask import Blueprint, flash, jsonify, redirect, render_template, request, session, url_for
from extensions import db
from models.admin import utcnow
from models.selection import CustomerSelection
from routes.auth import login_required
from services.audit_service import log_action

selections_bp = Blueprint("selections", __name__, url_prefix="/admin/selections")

VALID_STATUSES = [
    ("new", "New"),
    ("under_review", "Under Review"),
    ("verified", "Verified – Ready for Billing"),
    ("bill_created", "Bill Created"),
    ("rejected", "Rejected"),
    ("cancelled", "Cancelled"),
]


@selections_bp.route("/")
@login_required
def list_selections():
    status_filter = request.args.get("status", "active")
    query = CustomerSelection.query
    if status_filter == "active":
        query = query.filter(CustomerSelection.status.in_(["new", "under_review", "verified", "availability_checked"]))
    elif status_filter == "bill_created":
        query = query.filter(CustomerSelection.status.in_(["bill_created", "converted_to_bill"]))
    elif status_filter != "all":
        query = query.filter_by(status=status_filter)
    selections = query.order_by(CustomerSelection.created_at.desc()).all()
    return render_template(
        "admin/selections/list.html",
        selections=selections,
        status_filter=status_filter,
        statuses=VALID_STATUSES,
    )


@selections_bp.route("/<int:sel_id>")
@login_required
def detail(sel_id):
    sel = db.session.get(CustomerSelection, sel_id)
    if not sel:
        flash("Selection not found.", "danger")
        return redirect(url_for("selections.list_selections"))
    return render_template("admin/selections/detail.html", selection=sel, statuses=VALID_STATUSES)


@selections_bp.route("/<int:sel_id>/verify", methods=["POST"])
@login_required
def verify_selection(sel_id):
    sel = db.session.get(CustomerSelection, sel_id)
    if not sel:
        flash("Selection not found.", "danger")
        return redirect(url_for("selections.list_selections"))

    if sel.converted_bill_id or sel.status in ("bill_created", "converted_to_bill"):
        flash("A bill has already been created for this selection and it cannot be modified.", "warning")
        return redirect(url_for("selections.detail", sel_id=sel_id))

    action = request.form.get("action") or "save_review"

    if action == "reject":
        reason = (request.form.get("rejection_reason") or "").strip()
        sel.status = "rejected"
        sel.rejection_reason = reason or "Rejected by owner"
        log_action("selection_rejected", "customer_selection", sel.id, {"reason": sel.rejection_reason})
        db.session.commit()
        flash(f"Selection {sel.reference_no} marked as Rejected.", "warning")
        return redirect(url_for("selections.detail", sel_id=sel_id))

    if action == "cancel":
        sel.status = "cancelled"
        log_action("selection_cancelled", "customer_selection", sel.id, {})
        db.session.commit()
        flash(f"Selection {sel.reference_no} marked as Cancelled.", "secondary")
        return redirect(url_for("selections.detail", sel_id=sel_id))

    # Update item-level availability & approved quantities (never deducts stock!)
    available_count = 0
    for item in sel.items.all():
        is_avail = request.form.get(f"available_{item.id}") == "1"
        raw_qty = request.form.get(f"approved_qty_{item.id}")
        note = (request.form.get(f"note_{item.id}") or "").strip() or None

        try:
            qty = Decimal(str(raw_qty)) if raw_qty is not None and str(raw_qty).strip() != "" else item.requested_qty
        except InvalidOperation:
            qty = item.requested_qty

        if qty < 0:
            qty = Decimal("0")
        if not is_avail or qty == 0:
            item.is_available = False
            item.approved_qty = Decimal("0")
        else:
            item.is_available = True
            item.approved_qty = qty
            available_count += 1
        item.verification_note = note

    if action == "verify_ready":
        if available_count == 0:
            db.session.rollback()
            flash("Cannot mark Verified – Ready for Billing when all items are unavailable or 0. Reject or keep at least 1 available item.", "danger")
            return redirect(url_for("selections.detail", sel_id=sel_id))
        sel.status = "verified"
        sel.verified_by = session.get("admin_id")
        sel.verified_at = utcnow()
        sel.rejection_reason = None
        log_action("selection_verified", "customer_selection", sel.id, {"available_items": available_count})
        db.session.commit()
        flash(f"Selection {sel.reference_no} is Verified – Ready for Billing. You can now click Create Bill.", "success")
    else:
        sel.status = "under_review"
        log_action("selection_reviewed", "customer_selection", sel.id, {"available_items": available_count})
        db.session.commit()
        flash(f"Review saved for {sel.reference_no} (Under Review).", "info")

    return redirect(url_for("selections.detail", sel_id=sel_id))


@selections_bp.route("/<int:sel_id>/status", methods=["POST"])
@login_required
def update_status(sel_id):
    sel = db.session.get(CustomerSelection, sel_id)
    if not sel:
        return redirect(url_for("selections.list_selections"))
    if sel.converted_bill_id or sel.status in ("bill_created", "converted_to_bill"):
        flash("Cannot change status after a bill has been created.", "warning")
        return redirect(url_for("selections.detail", sel_id=sel_id))
    new_status = request.form.get("status")
    allowed = {"new", "under_review", "verified", "rejected", "cancelled"}
    if new_status in allowed:
        sel.status = new_status
        if new_status == "verified":
            sel.verified_by = session.get("admin_id")
            sel.verified_at = utcnow()
        log_action("selection_status_updated", "customer_selection", sel.id, {"status": new_status})
        db.session.commit()
        flash(f"Selection {sel.reference_no} marked as {sel.status_label}.", "success")
    return redirect(url_for("selections.detail", sel_id=sel_id))


@selections_bp.route("/api/pending-count")
@login_required
def pending_count_api():
    new_count = CustomerSelection.query.filter_by(status="new").count()
    latest = CustomerSelection.query.filter_by(status="new").order_by(CustomerSelection.id.desc()).first()
    return jsonify({
        "new_count": new_count,
        "latest_ref": latest.reference_no if latest else None,
        "latest_customer": (latest.customer_name or "Walk-in") if latest else None,
    })
