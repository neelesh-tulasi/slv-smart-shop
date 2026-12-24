import re
from decimal import Decimal, InvalidOperation
from flask import Blueprint, flash, redirect, render_template, request, url_for
from extensions import db
from models.product import Category, Subcategory, Product
from models.agarbathi import (
    AgarbathiType,
    AgarbathiFragrance,
    AgarbathiWholesaleRate,
    AgarbathiOffer,
)
from routes.auth import login_required
from services.audit_service import log_action

categories_bp = Blueprint("categories", __name__, url_prefix="/admin")


def _slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return s or "category"


@categories_bp.route("/categories", methods=["GET", "POST"])
@login_required
def list_categories():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        description = (request.form.get("description") or "").strip()
        display_order = int(request.form.get("display_order") or 0)
        if not name:
            flash("Category name is required.", "danger")
        elif Category.query.filter_by(name=name).first():
            flash("Category with that name already exists.", "warning")
        else:
            slug = _slugify(name)
            base_slug = slug
            i = 1
            while Category.query.filter_by(slug=slug).first():
                i += 1
                slug = f"{base_slug}-{i}"
            cat = Category(name=name, slug=slug, description=description, display_order=display_order)
            db.session.add(cat)
            db.session.flush()
            log_action("category_created", "category", cat.id, {"name": name})
            db.session.commit()
            flash(f"Category '{name}' added.", "success")
            return redirect(url_for("categories.list_categories"))

    cats = Category.query.order_by(Category.display_order, Category.name).all()
    return render_template("admin/categories/list.html", categories=cats)


@categories_bp.route("/categories/<int:cat_id>/edit", methods=["POST"])
@login_required
def edit_category(cat_id):
    cat = db.session.get(Category, cat_id)
    if not cat:
        flash("Category not found.", "danger")
        return redirect(url_for("categories.list_categories"))
    name = (request.form.get("name") or "").strip()
    if name:
        cat.name = name
    cat.description = (request.form.get("description") or "").strip()
    cat.display_order = int(request.form.get("display_order") or 0)
    cat.is_active = request.form.get("is_active") == "1"
    log_action("category_updated", "category", cat.id, {"name": cat.name})
    db.session.commit()
    flash("Category updated.", "success")
    return redirect(url_for("categories.list_categories"))


@categories_bp.route("/categories/<int:cat_id>/subcategories", methods=["POST"])
@login_required
def add_subcategory(cat_id):
    cat = db.session.get(Category, cat_id)
    name = (request.form.get("name") or "").strip()
    if not cat or not name:
        flash("Subcategory name is required.", "danger")
        return redirect(url_for("categories.list_categories"))
    if Subcategory.query.filter_by(category_id=cat.id, name=name).first():
        flash("Subcategory already exists in this category.", "warning")
    else:
        sub = Subcategory(category_id=cat.id, name=name)
        db.session.add(sub)
        db.session.flush()
        log_action("subcategory_created", "subcategory", sub.id, {"name": name, "category_id": cat.id})
        db.session.commit()
        flash(f"Subcategory '{name}' added.", "success")
    return redirect(url_for("categories.list_categories"))


# ---- Dynamic Agarbathi Configuration ----
@categories_bp.route("/agarbathi", methods=["GET"])
@login_required
def agarbathi_settings():
    types = AgarbathiType.query.order_by(AgarbathiType.name).all()
    fragrances = (
        AgarbathiFragrance.query.join(AgarbathiType)
        .order_by(AgarbathiType.name, AgarbathiFragrance.name)
        .all()
    )
    rates = AgarbathiWholesaleRate.query.order_by(
        AgarbathiWholesaleRate.packet_denomination
    ).all()
    offers = AgarbathiOffer.query.order_by(AgarbathiOffer.id.desc()).all()
    agarbathi_products = Product.query.filter_by(is_agarbathi=True, is_active=True).order_by(Product.name).all()
    return render_template(
        "admin/agarbathi/settings.html",
        types=types,
        fragrances=fragrances,
        rates=rates,
        offers=offers,
        agarbathi_products=agarbathi_products,
        denominations=[1, 5, 10, 20, 25, 50, 100],
    )


@categories_bp.route("/agarbathi/fragrances", methods=["POST"])
@login_required
def add_fragrance():
    type_id = request.form.get("agarbathi_type_id", type=int)
    name = (request.form.get("name") or "").strip()
    description = (request.form.get("description") or "").strip()
    if not type_id or not name:
        flash("Please select a type and enter a fragrance name.", "danger")
    elif AgarbathiFragrance.query.filter_by(agarbathi_type_id=type_id, name=name).first():
        flash("Fragrance already exists for this type.", "warning")
    else:
        frag = AgarbathiFragrance(agarbathi_type_id=type_id, name=name, description=description)
        db.session.add(frag)
        db.session.flush()
        log_action("fragrance_created", "agarbathi_fragrance", frag.id, {"name": name, "type_id": type_id})
        db.session.commit()
        flash(f"Fragrance '{name}' added.", "success")
    return redirect(url_for("categories.agarbathi_settings"))


@categories_bp.route("/agarbathi/fragrances/<int:frag_id>/toggle", methods=["POST"])
@login_required
def toggle_fragrance(frag_id):
    frag = db.session.get(AgarbathiFragrance, frag_id)
    if frag:
        frag.is_active = not frag.is_active
        db.session.commit()
        flash(f"Fragrance '{frag.name}' {'activated' if frag.is_active else 'deactivated'}.", "info")
    return redirect(url_for("categories.agarbathi_settings"))


@categories_bp.route("/agarbathi/fragrances/<int:frag_id>/edit", methods=["POST"])
@login_required
def edit_fragrance(frag_id):
    frag = db.session.get(AgarbathiFragrance, frag_id)
    name = (request.form.get("name") or "").strip()
    type_id = request.form.get("agarbathi_type_id", type=int)
    if frag and name:
        frag.name = name
        if type_id:
            frag.agarbathi_type_id = type_id
        frag.description = (request.form.get("description") or "").strip()
        db.session.commit()
        flash("Fragrance updated.", "success")
    return redirect(url_for("categories.agarbathi_settings"))


@categories_bp.route("/agarbathi/rates", methods=["POST"])
@login_required
def save_wholesale_rate():
    type_id = request.form.get("agarbathi_type_id", type=int) or None
    try:
        denom = Decimal(str(request.form.get("packet_denomination") or "0"))
        dozen_rate = Decimal(str(request.form.get("wholesale_dozen_rate") or "0"))
    except InvalidOperation:
        flash("Enter valid numeric amounts.", "danger")
        return redirect(url_for("categories.agarbathi_settings"))

    if denom <= 0 or dozen_rate <= 0:
        flash("Denomination and wholesale dozen rate must be greater than zero.", "danger")
        return redirect(url_for("categories.agarbathi_settings"))

    existing = AgarbathiWholesaleRate.query.filter_by(
        agarbathi_type_id=type_id, packet_denomination=denom
    ).first()
    if existing:
        existing.wholesale_dozen_rate = dozen_rate
        existing.is_active = True
        log_action("wholesale_rate_updated", "agarbathi_wholesale_rate", existing.id, {
            "denomination": str(denom),
            "dozen_rate": str(dozen_rate),
        })
        flash(f"Updated ₹{int(denom)} dozen rate to ₹{dozen_rate:.2f}.", "success")
    else:
        rate = AgarbathiWholesaleRate(
            agarbathi_type_id=type_id,
            packet_denomination=denom,
            wholesale_dozen_rate=dozen_rate,
        )
        db.session.add(rate)
        db.session.flush()
        log_action("wholesale_rate_created", "agarbathi_wholesale_rate", rate.id, {
            "denomination": str(denom),
            "dozen_rate": str(dozen_rate),
        })
        flash(f"Saved ₹{int(denom)} dozen rate as ₹{dozen_rate:.2f}.", "success")
    db.session.commit()
    return redirect(url_for("categories.agarbathi_settings"))


@categories_bp.route("/agarbathi/offers", methods=["POST"])
@login_required
def save_offer():
    name = (request.form.get("name") or "").strip()
    product_id = request.form.get("product_id", type=int)
    try:
        buy_qty = Decimal(str(request.form.get("buy_qty") or "12"))
        free_qty = Decimal(str(request.form.get("free_qty") or "1"))
    except InvalidOperation:
        flash("Invalid offer quantities.", "danger")
        return redirect(url_for("categories.agarbathi_settings"))

    if not name or not product_id or buy_qty <= 0 or free_qty <= 0:
        flash("Please provide offer name, target product, and positive quantities.", "danger")
        return redirect(url_for("categories.agarbathi_settings"))

    offer = AgarbathiOffer(
        name=name,
        product_id=product_id,
        buy_qty=buy_qty,
        free_qty=free_qty,
        is_active=True,
        notes=(request.form.get("notes") or "").strip(),
    )
    db.session.add(offer)
    db.session.flush()
    log_action("agarbathi_offer_created", "agarbathi_offer", offer.id, {
        "name": name, "product_id": product_id, "buy_qty": str(buy_qty), "free_qty": str(free_qty)
    })
    db.session.commit()
    flash(f"Offer '{name}' saved for selected product only.", "success")
    return redirect(url_for("categories.agarbathi_settings"))


@categories_bp.route("/agarbathi/offers/<int:offer_id>/toggle", methods=["POST"])
@login_required
def toggle_offer(offer_id):
    offer = db.session.get(AgarbathiOffer, offer_id)
    if offer:
        offer.is_active = not offer.is_active
        db.session.commit()
        flash(f"Offer '{offer.name}' {'enabled' if offer.is_active else 'disabled'}.", "info")
    return redirect(url_for("categories.agarbathi_settings"))
