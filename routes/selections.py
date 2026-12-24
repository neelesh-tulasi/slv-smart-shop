from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for
from extensions import db
from models.selection import CustomerSelection
from routes.auth import login_required
from services.audit_service import log_action

selections_bp = Blueprint("selections", __name__, url_prefix="/admin/selections")

VALID_STATUSES = [
    ("new", "New"),
    ("under_review", "Under Review"),
    ("availability_checked", "Availability Checked"),
    ("converted_to_bill", "Converted to Bill"),
    ("cancelled", "Cancelled"),
]


@selections_bp.route("/")
@login_required
def list_selections():
    status_filter = request.args.get("status", "active")
    query = CustomerSelection.query
    if status_filter == "active":
        query = query.filter(CustomerSelection.status.in_(["new", "under_review", "availability_checked"]))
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


@selections_bp.route("/<int:sel_id>/status", methods=["POST"])
@login_required
def update_status(sel_id):
    sel = db.session.get(CustomerSelection, sel_id)
    new_status = request.form.get("status")
    allowed = {s[0] for s in VALID_STATUSES}
    if sel and new_status in allowed:
        sel.status = new_status
        log_action("selection_status_updated", "customer_selection", sel.id, {"status": new_status})
        db.session.commit()
        flash(f"Selection {sel.reference_no} marked as {new_status.replace('_', ' ').title()}.", "success")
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
