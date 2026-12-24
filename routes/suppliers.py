from flask import Blueprint, flash, redirect, render_template, request, url_for
from extensions import db
from models.product import Category
from models.supplier import Supplier, SupplierCategory
from routes.auth import login_required
from services.audit_service import log_action

suppliers_bp = Blueprint("suppliers", __name__, url_prefix="/admin/suppliers")


@suppliers_bp.route("/", methods=["GET", "POST"])
@login_required
def list_suppliers():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        if not name:
            flash("Supplier name is required.", "danger")
        else:
            s = Supplier(
                name=name,
                mobile=(request.form.get("mobile") or "").strip() or None,
                address=(request.form.get("address") or "").strip() or None,
                notes=(request.form.get("notes") or "").strip() or None,
            )
            db.session.add(s)
            db.session.flush()
            for cat_id in request.form.getlist("category_ids"):
                if cat_id.isdigit():
                    db.session.add(SupplierCategory(supplier_id=s.id, category_id=int(cat_id)))
            log_action("supplier_created", "supplier", s.id, {"name": name})
            db.session.commit()
            flash(f"Supplier '{name}' added.", "success")
            return redirect(url_for("suppliers.list_suppliers"))

    q = (request.args.get("q") or "").strip()
    query = Supplier.query
    if q:
        query = query.filter(Supplier.name.ilike(f"%{q}%"))
    suppliers = query.order_by(Supplier.name).all()
    categories = Category.query.filter_by(is_active=True).order_by(Category.name).all()
    return render_template("admin/suppliers/list.html", suppliers=suppliers, categories=categories, q=q)


@suppliers_bp.route("/<int:supplier_id>")
@login_required
def detail(supplier_id):
    s = db.session.get(Supplier, supplier_id)
    if not s:
        flash("Supplier not found.", "danger")
        return redirect(url_for("suppliers.list_suppliers"))
    categories = Category.query.filter_by(is_active=True).order_by(Category.name).all()
    selected_cat_ids = {link.category_id for link in s.category_links.all()}
    purchases = s.purchases.order_by(db.text("purchase_date DESC")).all()
    return render_template(
        "admin/suppliers/detail.html",
        supplier=s,
        categories=categories,
        selected_cat_ids=selected_cat_ids,
        purchases=purchases,
    )


@suppliers_bp.route("/<int:supplier_id>/edit", methods=["POST"])
@login_required
def edit_supplier(supplier_id):
    s = db.session.get(Supplier, supplier_id)
    if not s:
        flash("Supplier not found.", "danger")
        return redirect(url_for("suppliers.list_suppliers"))
    s.name = (request.form.get("name") or s.name).strip()
    s.mobile = (request.form.get("mobile") or "").strip() or None
    s.address = (request.form.get("address") or "").strip() or None
    s.notes = (request.form.get("notes") or "").strip() or None

    SupplierCategory.query.filter_by(supplier_id=s.id).delete()
    for cat_id in request.form.getlist("category_ids"):
        if cat_id.isdigit():
            db.session.add(SupplierCategory(supplier_id=s.id, category_id=int(cat_id)))

    log_action("supplier_updated", "supplier", s.id, {"name": s.name})
    db.session.commit()
    flash("Supplier updated.", "success")
    return redirect(url_for("suppliers.detail", supplier_id=s.id))
