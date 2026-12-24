from decimal import Decimal, InvalidOperation
from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from extensions import db
from models.product import Category, Subcategory, Product, ProductVariant, ProductImage
from models.agarbathi import AgarbathiType, AgarbathiFragrance
from models.billing import BillItem, Bill
from models.supplier import Supplier
from routes.auth import login_required
from services.audit_service import log_action
from services.upload_service import save_optimized_product_image, delete_stored_file

products_bp = Blueprint("products", __name__, url_prefix="/admin/products")


def _parse_decimal(val):
    if val is None or str(val).strip() == "":
        return None
    try:
        return Decimal(str(val).strip())
    except InvalidOperation:
        return None


def _save_product_images(product: Product, files, replace_primary: bool = False) -> tuple[int, list[str]]:
    """Save one or more validated & optimized images for a product."""
    saved = 0
    errors = []
    has_primary = product.images.filter_by(is_primary=True).first() is not None

    for f in files:
        if not f or not f.filename:
            continue
        try:
            fname = save_optimized_product_image(f, current_app.config["PRODUCT_UPLOAD_DIR"])
            if fname:
                if replace_primary and saved == 0:
                    ProductImage.query.filter_by(product_id=product.id).update({"is_primary": False})
                    is_primary = True
                    has_primary = True
                elif not has_primary:
                    is_primary = True
                    has_primary = True
                else:
                    is_primary = False
                db.session.add(
                    ProductImage(
                        product_id=product.id,
                        file_path=f"uploads/products/{fname}",
                        is_primary=is_primary,
                    )
                )
                saved += 1
        except ValueError as e:
            errors.append(f"{f.filename}: {e}")
    return saved, errors


@products_bp.route("/")
@login_required
def list_products():
    q = (request.args.get("q") or "").strip()
    cat_id = request.args.get("category_id", type=int)
    status = request.args.get("status", "active")

    query = Product.query
    if status == "active":
        query = query.filter_by(is_active=True)
    elif status == "inactive":
        query = query.filter_by(is_active=False)
    if cat_id:
        query = query.filter_by(category_id=cat_id)
    if q:
        query = query.filter(Product.name.ilike(f"%{q}%"))

    products = query.order_by(Product.name).all()
    categories = Category.query.filter_by(is_active=True).order_by(Category.display_order, Category.name).all()
    return render_template(
        "admin/products/list.html",
        products=products,
        categories=categories,
        q=q,
        selected_cat_id=cat_id,
        status=status,
    )


@products_bp.route("/add", methods=["GET", "POST"])
@login_required
def add_product():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        category_id = request.form.get("category_id", type=int)
        if not name or not category_id:
            flash("Product name and category are required.", "danger")
        else:
            is_agarbathi = request.form.get("is_agarbathi") == "1"
            p = Product(
                name=name,
                category_id=category_id,
                subcategory_id=request.form.get("subcategory_id", type=int) or None,
                brand=(request.form.get("brand") or "").strip() or None,
                colour=(request.form.get("colour") or "").strip() or None,
                size=(request.form.get("size") or "").strip() or None,
                unit=(request.form.get("unit") or "piece").strip(),
                has_variants=request.form.get("has_variants") == "1",
                is_agarbathi=is_agarbathi,
                agarbathi_type_id=(request.form.get("agarbathi_type_id", type=int) or None) if is_agarbathi else None,
                agarbathi_fragrance_id=(request.form.get("agarbathi_fragrance_id", type=int) or None) if is_agarbathi else None,
                packet_denomination=_parse_decimal(request.form.get("packet_denomination")) if is_agarbathi else None,
                sale_mode=request.form.get("sale_mode") or "both",
                purchase_price=_parse_decimal(request.form.get("purchase_price")),
                reference_selling_price=_parse_decimal(request.form.get("reference_selling_price")),
                min_stock_qty=_parse_decimal(request.form.get("min_stock_qty")) or Decimal("0"),
                primary_supplier_id=request.form.get("primary_supplier_id", type=int) or None,
                description=(request.form.get("description") or "").strip() or None,
                current_stock=None,
                is_opening_stock_set=False,
            )
            db.session.add(p)
            db.session.flush()

            uploaded = request.files.getlist("images") or []
            single = request.files.get("image")
            if single and single.filename:
                uploaded.append(single)
            saved, errors = _save_product_images(p, uploaded)
            for err in errors:
                flash(err, "warning")

            log_action("product_created", "product", p.id, {"name": p.name, "images_added": saved})
            db.session.commit()
            extra = f" with {saved} image(s)" if saved else ""
            flash(f"Product '{p.name}' added{extra} (stock setup pending).", "success")
            return redirect(url_for("products.detail", product_id=p.id))

    return render_template(
        "admin/products/form.html",
        product=None,
        categories=Category.query.filter_by(is_active=True).order_by(Category.display_order, Category.name).all(),
        subcategories=Subcategory.query.filter_by(is_active=True).order_by(Subcategory.name).all(),
        agarbathi_types=AgarbathiType.query.filter_by(is_active=True).all(),
        fragrances=AgarbathiFragrance.query.filter_by(is_active=True).order_by(AgarbathiFragrance.name).all(),
        suppliers=Supplier.query.filter_by(is_active=True).order_by(Supplier.name).all(),
    )


@products_bp.route("/<int:product_id>")
@login_required
def detail(product_id):
    product = db.session.get(Product, product_id)
    if not product:
        flash("Product not found.", "danger")
        return redirect(url_for("products.list_products"))
    sales_history = (
        BillItem.query.join(Bill)
        .filter(BillItem.product_id == product.id, Bill.status == "confirmed")
        .order_by(Bill.created_at.desc())
        .limit(20)
        .all()
    )
    images = product.images.order_by(ProductImage.is_primary.desc(), ProductImage.id.asc()).all()
    return render_template(
        "admin/products/detail.html",
        product=product,
        images=images,
        sales_history=sales_history,
    )


@products_bp.route("/<int:product_id>/edit", methods=["GET", "POST"])
@login_required
def edit_product(product_id):
    product = db.session.get(Product, product_id)
    if not product:
        flash("Product not found.", "danger")
        return redirect(url_for("products.list_products"))

    if request.method == "POST":
        product.name = (request.form.get("name") or product.name).strip()
        product.category_id = request.form.get("category_id", type=int) or product.category_id
        product.subcategory_id = request.form.get("subcategory_id", type=int) or None
        product.brand = (request.form.get("brand") or "").strip() or None
        product.colour = (request.form.get("colour") or "").strip() or None
        product.size = (request.form.get("size") or "").strip() or None
        product.unit = (request.form.get("unit") or product.unit).strip()
        product.has_variants = request.form.get("has_variants") == "1"
        product.is_agarbathi = request.form.get("is_agarbathi") == "1"
        product.agarbathi_type_id = (request.form.get("agarbathi_type_id", type=int) or None) if product.is_agarbathi else None
        product.agarbathi_fragrance_id = (request.form.get("agarbathi_fragrance_id", type=int) or None) if product.is_agarbathi else None
        product.packet_denomination = _parse_decimal(request.form.get("packet_denomination")) if product.is_agarbathi else None
        product.sale_mode = request.form.get("sale_mode") or "both"
        product.purchase_price = _parse_decimal(request.form.get("purchase_price"))
        product.reference_selling_price = _parse_decimal(request.form.get("reference_selling_price"))
        product.min_stock_qty = _parse_decimal(request.form.get("min_stock_qty")) or Decimal("0")
        product.primary_supplier_id = request.form.get("primary_supplier_id", type=int) or None
        product.description = (request.form.get("description") or "").strip() or None
        product.is_active = request.form.get("is_active", "1") == "1"

        uploaded = request.files.getlist("images") or []
        single = request.files.get("image")
        if single and single.filename:
            uploaded.append(single)
        saved, errors = _save_product_images(
            product,
            uploaded,
            replace_primary=request.form.get("set_as_primary") == "1",
        )
        for err in errors:
            flash(err, "warning")

        log_action("product_updated", "product", product.id, {"name": product.name, "images_added": saved})
        db.session.commit()
        flash("Product updated (historical bills remain unchanged).", "success")
        return redirect(url_for("products.detail", product_id=product.id))

    return render_template(
        "admin/products/form.html",
        product=product,
        categories=Category.query.filter_by(is_active=True).order_by(Category.display_order, Category.name).all(),
        subcategories=Subcategory.query.filter_by(is_active=True).order_by(Subcategory.name).all(),
        agarbathi_types=AgarbathiType.query.filter_by(is_active=True).all(),
        fragrances=AgarbathiFragrance.query.filter_by(is_active=True).order_by(AgarbathiFragrance.name).all(),
        suppliers=Supplier.query.filter_by(is_active=True).order_by(Supplier.name).all(),
    )


# ---- Product Image Gallery Actions ----
@products_bp.route("/<int:product_id>/images/upload", methods=["POST"])
@login_required
def upload_images(product_id):
    product = db.session.get(Product, product_id)
    if not product:
        flash("Product not found.", "danger")
        return redirect(url_for("products.list_products"))

    files = request.files.getlist("images")
    saved, errors = _save_product_images(
        product,
        files,
        replace_primary=request.form.get("set_as_primary") == "1",
    )
    for err in errors:
        flash(err, "warning")
    if saved:
        log_action("product_images_uploaded", "product", product.id, {"count": saved})
        db.session.commit()
        flash(f"Uploaded and optimized {saved} image(s).", "success")
    elif not errors:
        flash("Please choose at least one image file.", "warning")
    return redirect(url_for("products.detail", product_id=product.id))


@products_bp.route("/images/<int:image_id>/set-primary", methods=["POST"])
@login_required
def set_primary_image(image_id):
    img = db.session.get(ProductImage, image_id)
    if not img:
        flash("Image not found.", "danger")
        return redirect(url_for("products.list_products"))
    ProductImage.query.filter_by(product_id=img.product_id).update({"is_primary": False})
    img.is_primary = True
    db.session.commit()
    flash("Primary product image updated.", "success")
    return redirect(url_for("products.detail", product_id=img.product_id))


@products_bp.route("/images/<int:image_id>/replace", methods=["POST"])
@login_required
def replace_image(image_id):
    img = db.session.get(ProductImage, image_id)
    if not img:
        flash("Image not found.", "danger")
        return redirect(url_for("products.list_products"))
    f = request.files.get("image")
    try:
        fname = save_optimized_product_image(f, current_app.config["PRODUCT_UPLOAD_DIR"])
        if not fname:
            flash("Please choose a replacement image.", "warning")
            return redirect(url_for("products.detail", product_id=img.product_id))
        old_path = img.file_path
        img.file_path = f"uploads/products/{fname}"
        log_action("product_image_replaced", "product_image", img.id, {"product_id": img.product_id})
        db.session.commit()
        delete_stored_file(old_path, current_app.static_folder)
        flash("Image replaced and optimized.", "success")
    except ValueError as e:
        flash(str(e), "danger")
    return redirect(url_for("products.detail", product_id=img.product_id))


@products_bp.route("/images/<int:image_id>/delete", methods=["POST"])
@login_required
def delete_image(image_id):
    img = db.session.get(ProductImage, image_id)
    if not img:
        flash("Image not found.", "danger")
        return redirect(url_for("products.list_products"))
    product_id = img.product_id
    old_path = img.file_path
    was_primary = img.is_primary
    db.session.delete(img)
    db.session.flush()
    if was_primary:
        next_img = ProductImage.query.filter_by(product_id=product_id).order_by(ProductImage.id.asc()).first()
        if next_img:
            next_img.is_primary = True
    log_action("product_image_deleted", "product_image", image_id, {"product_id": product_id})
    db.session.commit()
    delete_stored_file(old_path, current_app.static_folder)
    flash("Image removed.", "info")
    return redirect(url_for("products.detail", product_id=product_id))


@products_bp.route("/<int:product_id>/variants", methods=["POST"])
@login_required
def add_variant(product_id):
    product = db.session.get(Product, product_id)
    if not product:
        flash("Product not found.", "danger")
        return redirect(url_for("products.list_products"))

    label = (request.form.get("variant_label") or "").strip()
    if not label:
        flash("Variant label is required (e.g., Red / Size 3).", "danger")
        return redirect(url_for("products.detail", product_id=product.id))

    product.has_variants = True
    variant = ProductVariant(
        product_id=product.id,
        variant_label=label,
        brand=(request.form.get("brand") or "").strip() or None,
        colour=(request.form.get("colour") or "").strip() or None,
        size=(request.form.get("size") or "").strip() or None,
        unit=(request.form.get("unit") or "").strip() or None,
        purchase_price=_parse_decimal(request.form.get("purchase_price")),
        reference_selling_price=_parse_decimal(request.form.get("reference_selling_price")),
        min_stock_qty=_parse_decimal(request.form.get("min_stock_qty")) or Decimal("0"),
        current_stock=None,
        is_opening_stock_set=False,
    )
    db.session.add(variant)
    db.session.flush()
    log_action("variant_created", "product_variant", variant.id, {"product_id": product.id, "label": label})
    db.session.commit()
    flash(f"Variant '{label}' added.", "success")
    return redirect(url_for("products.detail", product_id=product.id))


@products_bp.route("/variants/<int:variant_id>/toggle", methods=["POST"])
@login_required
def toggle_variant(variant_id):
    variant = db.session.get(ProductVariant, variant_id)
    if variant:
        variant.is_active = not variant.is_active
        db.session.commit()
        flash(f"Variant '{variant.variant_label}' updated.", "info")
        return redirect(url_for("products.detail", product_id=variant.product_id))
    return redirect(url_for("products.list_products"))


@products_bp.route("/<int:product_id>/toggle", methods=["POST"])
@login_required
def toggle_product(product_id):
    product = db.session.get(Product, product_id)
    if product:
        product.is_active = not product.is_active
        log_action("product_status_changed", "product", product.id, {"is_active": product.is_active})
        db.session.commit()
        flash(f"Product '{product.name}' {'activated' if product.is_active else 'deactivated'}.", "info")
    return redirect(url_for("products.list_products"))
