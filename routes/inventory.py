from decimal import Decimal, InvalidOperation
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from extensions import db
from models.inventory import StockMovement
from models.product import Category, Product
from routes.auth import login_required
from services.stock_service import (
    adjust_stock,
    get_category_stock_setup_summary,
    get_low_stock_items,
    record_opening_stock,
)
from services.audit_service import log_action

inventory_bp = Blueprint("inventory", __name__, url_prefix="/admin/inventory")


@inventory_bp.route("/")
@login_required
def index():
    setup_summary = get_category_stock_setup_summary()
    low_stock = get_low_stock_items()
    recent_movements = StockMovement.query.order_by(StockMovement.created_at.desc()).limit(30).all()
    return render_template(
        "admin/inventory/index.html",
        setup_summary=setup_summary,
        low_stock=low_stock,
        recent_movements=recent_movements,
    )


@inventory_bp.route("/opening-stock", methods=["GET", "POST"])
@login_required
def opening_stock():
    if request.method == "POST":
        product_id = request.form.get("product_id", type=int)
        variant_id = request.form.get("variant_id", type=int) or None
        raw_qty = request.form.get("quantity")
        notes = (request.form.get("notes") or "").strip() or None
        try:
            qty = Decimal(str(raw_qty))
            record_opening_stock(
                product_id=product_id,
                variant_id=variant_id,
                quantity=qty,
                admin_id=session["admin_id"],
                notes=notes,
            )
            log_action("opening_stock_set", "product", product_id, {
                "variant_id": variant_id, "quantity": str(qty)
            })
            db.session.commit()
            flash("Opening stock recorded.", "success")
        except (InvalidOperation, ValueError) as e:
            db.session.rollback()
            flash(str(e) or "Invalid quantity.", "danger")
        cat_id = request.form.get("category_id", type=int)
        return redirect(url_for("inventory.opening_stock", category_id=cat_id) if cat_id else url_for("inventory.opening_stock"))

    cat_id = request.args.get("category_id", type=int)
    setup_summary = get_category_stock_setup_summary()
    selected_summary = None
    if cat_id:
        selected_summary = next((s for s in setup_summary if s["category"].id == cat_id), None)
    elif setup_summary:
        selected_summary = setup_summary[0]

    return render_template(
        "admin/inventory/opening_stock.html",
        setup_summary=setup_summary,
        selected_summary=selected_summary,
    )


@inventory_bp.route("/adjust", methods=["GET", "POST"])
@login_required
def adjust():
    if request.method == "POST":
        product_id = request.form.get("product_id", type=int)
        variant_id = request.form.get("variant_id", type=int) or None
        adj_type = request.form.get("movement_type") or "manual_adjustment"
        direction = request.form.get("direction") or "add"
        reason = (request.form.get("reason") or "").strip()
        try:
            qty = abs(Decimal(str(request.form.get("quantity") or "0")))
        except InvalidOperation:
            qty = Decimal("0")

        if not product_id or qty <= 0 or not reason:
            flash("Product, positive quantity, and reason are required.", "danger")
        else:
            delta = qty if direction == "add" else -qty
            if adj_type == "damaged_adjustment":
                delta = -qty
            try:
                adjust_stock(
                    product_id=product_id,
                    variant_id=variant_id,
                    quantity_change=delta,
                    movement_type=adj_type,
                    admin_id=session["admin_id"],
                    reference_type="manual",
                    reason=reason,
                )
                log_action("stock_adjusted", "product", product_id, {
                    "variant_id": variant_id, "delta": str(delta), "reason": reason
                })
                db.session.commit()
                flash("Stock adjustment saved with reason.", "success")
                return redirect(url_for("inventory.index"))
            except ValueError as e:
                db.session.rollback()
                flash(str(e), "danger")

    products = Product.query.filter_by(is_active=True).order_by(Product.name).all()
    return render_template("admin/inventory/adjust.html", products=products)


@inventory_bp.route("/movements")
@login_required
def movements():
    product_id = request.args.get("product_id", type=int)
    m_type = request.args.get("type", "all")
    query = StockMovement.query
    if product_id:
        query = query.filter_by(product_id=product_id)
    if m_type != "all":
        query = query.filter_by(movement_type=m_type)
    items = query.order_by(StockMovement.created_at.desc()).limit(200).all()
    products = Product.query.order_by(Product.name).all()
    return render_template(
        "admin/inventory/movements.html",
        movements=items,
        products=products,
        selected_product_id=product_id,
        selected_type=m_type,
    )
