import json
from datetime import date
from decimal import Decimal
from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from extensions import db
from models.product import Product, ProductVariant
from models.supplier import Supplier, SupplierProduct, Purchase, PurchaseItem
from routes.auth import login_required
from services.stock_service import adjust_stock
from services.upload_service import save_uploaded_file
from services.audit_service import log_action

purchases_bp = Blueprint("purchases", __name__, url_prefix="/admin/purchases")


def _apply_purchase_stock(purchase: Purchase, admin_id: int):
    for item in purchase.items.all():
        adjust_stock(
            product_id=item.product_id,
            variant_id=item.variant_id,
            quantity_change=item.quantity,
            movement_type="purchase_in",
            admin_id=admin_id,
            reference_type="purchase",
            reference_id=purchase.id,
            reason=f"Purchase #{purchase.id} ({purchase.supplier_bill_no or 'No Bill No'})",
        )
        sp = SupplierProduct.query.filter_by(
            supplier_id=purchase.supplier_id, product_id=item.product_id
        ).first()
        if sp:
            sp.last_purchase_price = item.purchase_price
        else:
            db.session.add(
                SupplierProduct(
                    supplier_id=purchase.supplier_id,
                    product_id=item.product_id,
                    last_purchase_price=item.purchase_price,
                )
            )


@purchases_bp.route("/")
@login_required
def list_purchases():
    purchases = Purchase.query.order_by(Purchase.purchase_date.desc(), Purchase.id.desc()).limit(100).all()
    return render_template("admin/purchases/list.html", purchases=purchases)


@purchases_bp.route("/new", methods=["GET", "POST"])
@login_required
def new_purchase():
    if request.method == "POST":
        supplier_id = request.form.get("supplier_id", type=int)
        raw_items = request.form.get("items_json") or "[]"
        try:
            items_data = json.loads(raw_items)
        except json.JSONDecodeError:
            items_data = []

        if not supplier_id or not items_data:
            flash("Please select a supplier and add at least one purchased item.", "danger")
            return redirect(url_for("purchases.new_purchase"))

        p_date_str = request.form.get("purchase_date")
        try:
            p_date = date.fromisoformat(p_date_str) if p_date_str else date.today()
        except ValueError:
            p_date = date.today()

        save_mode = request.form.get("save_mode") or "confirmed"
        purchase_status = "draft" if save_mode == "draft" else "confirmed"

        attachment_path = None
        att_file = request.files.get("attachment")
        if att_file and att_file.filename:
            try:
                fname = save_uploaded_file(
                    att_file,
                    current_app.config["PURCHASE_UPLOAD_DIR"],
                    current_app.config["ALLOWED_DOC_EXTENSIONS"],
                )
                if fname:
                    attachment_path = f"uploads/purchase_bills/{fname}"
            except ValueError as e:
                flash(str(e), "warning")

        try:
            purchase = Purchase(
                supplier_id=supplier_id,
                supplier_bill_no=(request.form.get("supplier_bill_no") or "").strip() or None,
                purchase_date=p_date,
                payment_method=request.form.get("payment_method") or "cash",
                payment_status=request.form.get("payment_status") or ("pending" if purchase_status == "draft" else "paid"),
                attachment_path=attachment_path,
                notes=(request.form.get("notes") or "").strip() or None,
                status=purchase_status,
                created_by=session["admin_id"],
            )
            db.session.add(purchase)
            db.session.flush()

            total = Decimal("0.00")
            for row in items_data:
                product = db.session.get(Product, int(row["product_id"]))
                if not product:
                    raise ValueError("One of the selected products does not exist.")
                variant_id = int(row["variant_id"]) if row.get("variant_id") else None
                variant = db.session.get(ProductVariant, variant_id) if variant_id else None

                qty = Decimal(str(row["quantity"]))
                price = Decimal(str(row["purchase_price"]))
                if qty <= 0 or price < 0:
                    raise ValueError("Invalid quantity or purchase price.")
                line_total = (qty * price).quantize(Decimal("0.01"))
                total += line_total

                db.session.add(
                    PurchaseItem(
                        purchase_id=purchase.id,
                        product_id=product.id,
                        variant_id=variant.id if variant else None,
                        product_name_snapshot=product.name,
                        variant_label_snapshot=variant.variant_label if variant else None,
                        quantity=qty,
                        purchase_price=price,
                        line_total=line_total,
                    )
                )

            purchase.total_amount = total
            db.session.flush()

            if purchase_status == "confirmed":
                _apply_purchase_stock(purchase, session["admin_id"])
                log_action("purchase_confirmed", "purchase", purchase.id, {"total": str(total)})
                flash(f"Purchase #{purchase.id} confirmed and stock updated!", "success")
            else:
                log_action("purchase_draft_saved", "purchase", purchase.id, {"total": str(total)})
                flash(f"Purchase #{purchase.id} saved as draft (stock NOT updated yet).", "info")

            db.session.commit()
            return redirect(url_for("purchases.detail", purchase_id=purchase.id))
        except (ValueError, Exception) as e:
            db.session.rollback()
            flash(f"Could not save purchase: {e}", "danger")
            return redirect(url_for("purchases.new_purchase"))

    suppliers = Supplier.query.filter_by(is_active=True).order_by(Supplier.name).all()
    products = Product.query.filter_by(is_active=True).order_by(Product.name).all()
    return render_template(
        "admin/purchases/new.html",
        suppliers=suppliers,
        products=products,
        today=date.today().isoformat(),
    )


@purchases_bp.route("/<int:purchase_id>")
@login_required
def detail(purchase_id):
    p = db.session.get(Purchase, purchase_id)
    if not p:
        flash("Purchase not found.", "danger")
        return redirect(url_for("purchases.list_purchases"))
    return render_template("admin/purchases/detail.html", purchase=p)


@purchases_bp.route("/<int:purchase_id>/confirm", methods=["POST"])
@login_required
def confirm_draft(purchase_id):
    p = db.session.get(Purchase, purchase_id)
    if not p:
        flash("Purchase not found.", "danger")
        return redirect(url_for("purchases.list_purchases"))
    if p.status != "draft":
        flash("Only draft purchases can be confirmed.", "warning")
        return redirect(url_for("purchases.detail", purchase_id=p.id))

    p.status = "confirmed"
    p.payment_status = "paid"
    _apply_purchase_stock(p, session["admin_id"])
    log_action("purchase_confirmed", "purchase", p.id, {"total": str(p.total_amount)})
    db.session.commit()
    flash(f"Purchase #{p.id} confirmed and stock updated!", "success")
    return redirect(url_for("purchases.detail", purchase_id=p.id))
