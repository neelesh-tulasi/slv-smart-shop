import uuid
from datetime import date
from decimal import Decimal, InvalidOperation
from flask import Blueprint, flash, jsonify, redirect, render_template, request, session, url_for
from extensions import db
from models.product import Category, Product, ProductVariant
from models.selection import CustomerSelection, SelectionItem

customer_select_bp = Blueprint("customer_select", __name__, url_prefix="/select")


def _get_session_id() -> str:
    if not session.get("sel_session_id"):
        session["sel_session_id"] = uuid.uuid4().hex
    return session["sel_session_id"]


def _get_cart() -> list[dict]:
    return session.get("sel_cart", [])


def _save_cart(cart: list[dict]) -> None:
    session["sel_cart"] = cart
    session.modified = True


def _generate_ref_no() -> str:
    today_str = date.today().strftime("%Y%m%d")
    prefix = f"SEL-{today_str}-"
    last = (
        CustomerSelection.query.filter(CustomerSelection.reference_no.like(f"{prefix}%"))
        .order_by(CustomerSelection.id.desc())
        .first()
    )
    seq = 1
    if last:
        try:
            seq = int(last.reference_no.rsplit("-", 1)[-1]) + 1
        except (ValueError, IndexError):
            seq = CustomerSelection.query.count() + 1
    return f"{prefix}{seq:04d}"


@customer_select_bp.route("/")
def index():
    """Customer home page — NO prices, NO login, NO stock counts."""
    _get_session_id()
    source = request.args.get("source")
    if source in ("qr", "tablet"):
        session["sel_source"] = source
    categories = Category.query.filter_by(is_active=True).order_by(Category.display_order, Category.name).all()
    cart_count = len(_get_cart())
    return render_template("customer/index.html", categories=categories, cart_count=cart_count)


@customer_select_bp.route("/category/<int:cat_id>")
def browse_category(cat_id):
    category = db.session.get(Category, cat_id)
    if not category or not category.is_active:
        flash("Category not found.", "warning")
        return redirect(url_for("customer_select.index"))
    q = (request.args.get("q") or "").strip()
    query = Product.query.filter_by(category_id=cat_id, is_active=True)
    if q:
        query = query.filter(Product.name.ilike(f"%{q}%"))
    products = query.order_by(Product.name).all()
    return render_template(
        "customer/products.html",
        category=category,
        products=products,
        q=q,
        cart_count=len(_get_cart()),
    )


@customer_select_bp.route("/cart/add", methods=["POST"])
def cart_add():
    """Add product/variant to temporary session selection cart. NEVER touches stock or prices."""
    product_id = request.form.get("product_id", type=int)
    variant_id = request.form.get("variant_id", type=int) or None
    raw_qty = request.form.get("qty", "1")
    note = (request.form.get("note") or "").strip()[:200]

    product = db.session.get(Product, product_id)
    if not product or not product.is_active:
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return jsonify({"ok": False, "error": "Product not found."}), 404
        flash("Product not found.", "danger")
        return redirect(url_for("customer_select.index"))

    variant = None
    if variant_id:
        variant = db.session.get(ProductVariant, variant_id)
        if not variant or variant.product_id != product.id or not variant.is_active:
            variant = None

    try:
        qty = float(Decimal(str(raw_qty)))
    except (InvalidOperation, ValueError):
        qty = 1.0
    if qty <= 0:
        qty = 1.0

    cart = _get_cart()
    key = f"{product.id}:{variant.id if variant else 0}"
    found = False
    for item in cart:
        if item["key"] == key:
            item["qty"] = round(item["qty"] + qty, 3)
            if note:
                item["note"] = note
            found = True
            break
    if not found:
        cart.append(
            {
                "key": key,
                "product_id": product.id,
                "variant_id": variant.id if variant else None,
                "product_name": product.name,
                "variant_label": variant.variant_label if variant else None,
                "brand": (variant.brand if variant and variant.brand else product.brand),
                "unit": variant.effective_unit if variant else product.unit,
                "qty": qty,
                "note": note,
            }
        )
    _save_cart(cart)

    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return jsonify({"ok": True, "cart_count": len(cart), "message": f"Added {product.name}"})
    flash(f"Added {product.name} to your list.", "success")
    return redirect(request.referrer or url_for("customer_select.index"))


@customer_select_bp.route("/review", methods=["GET"])
def review():
    return render_template("customer/review.html", cart=_get_cart(), cart_count=len(_get_cart()))


@customer_select_bp.route("/cart/update", methods=["POST"])
def cart_update():
    key = request.form.get("key")
    action = request.form.get("action")
    cart = _get_cart()
    if action == "remove":
        cart = [i for i in cart if i["key"] != key]
    else:
        try:
            qty = float(Decimal(str(request.form.get("qty", "1"))))
        except (InvalidOperation, ValueError):
            qty = 1.0
        for i in cart:
            if i["key"] == key:
                if qty <= 0:
                    cart = [x for x in cart if x["key"] != key]
                else:
                    i["qty"] = qty
                break
    _save_cart(cart)
    return redirect(url_for("customer_select.review"))


@customer_select_bp.route("/submit", methods=["POST"])
def submit():
    cart = _get_cart()
    if not cart:
        flash("Please select at least one product first.", "warning")
        return redirect(url_for("customer_select.index"))

    customer_name = (request.form.get("customer_name") or "").strip() or None
    customer_mobile = (request.form.get("customer_mobile") or "").strip() or None
    notes = (request.form.get("notes") or "").strip() or None

    sel = CustomerSelection(
        reference_no=_generate_ref_no(),
        session_id=_get_session_id(),
        customer_name=customer_name,
        customer_mobile=customer_mobile,
        notes=notes,
        source=session.get("sel_source", "qr"),
        status="new",
    )
    db.session.add(sel)
    db.session.flush()

    for row in cart:
        db.session.add(
            SelectionItem(
                selection_id=sel.id,
                product_id=row["product_id"],
                variant_id=row["variant_id"],
                product_name_snapshot=row["product_name"],
                variant_label_snapshot=row["variant_label"],
                unit_snapshot=row["unit"],
                requested_qty=Decimal(str(row["qty"])),
                notes=row.get("note") or None,
            )
        )
    db.session.commit()
    _save_cart([])
    return redirect(url_for("customer_select.success", ref=sel.reference_no))


@customer_select_bp.route("/success/<ref>")
def success(ref):
    sel = CustomerSelection.query.filter_by(reference_no=ref).first_or_404()
    return render_template("customer/success.html", selection=sel, cart_count=0)


@customer_select_bp.route("/status/<ref>")
def check_status(ref):
    """Public no-price selection status view so customers can see verified/adjusted items."""
    sel = CustomerSelection.query.filter_by(reference_no=ref).first_or_404()
    return render_template("customer/status.html", selection=sel, cart_count=0)
