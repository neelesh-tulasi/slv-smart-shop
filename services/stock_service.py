from decimal import Decimal
from extensions import db
from models.product import Category, Product, ProductVariant
from models.inventory import OpeningStockEntry, StockMovement


def _to_dec(value) -> Decimal:
    return Decimal(str(value))


def get_target(product_id: int, variant_id: int | None = None):
    """Return the stock-bearing record (ProductVariant if variant_id given, else Product)."""
    if variant_id:
        variant = db.session.get(ProductVariant, variant_id)
        if not variant or variant.product_id != product_id:
            raise ValueError("Invalid product variant.")
        return variant
    product = db.session.get(Product, product_id)
    if not product:
        raise ValueError("Invalid product.")
    return product


def record_opening_stock(
    product_id: int,
    quantity,
    admin_id: int,
    variant_id: int | None = None,
    notes: str | None = None,
) -> StockMovement:
    """Set opening stock for a product or variant (distinguishing NULL unknown from 0)."""
    qty = _to_dec(quantity)
    if qty < 0:
        raise ValueError("Opening stock cannot be negative.")

    target = get_target(product_id, variant_id)
    entry = OpeningStockEntry(
        product_id=product_id,
        variant_id=variant_id,
        quantity=qty,
        notes=notes,
        entered_by=admin_id,
    )
    db.session.add(entry)
    db.session.flush()

    target.current_stock = qty
    target.is_opening_stock_set = True

    movement = StockMovement(
        product_id=product_id,
        variant_id=variant_id,
        movement_type="opening_stock",
        quantity_change=qty,
        balance_after=qty,
        reference_type="opening_stock",
        reference_id=entry.id,
        reason=notes or "Opening stock setup",
        created_by=admin_id,
    )
    db.session.add(movement)
    return movement


def adjust_stock(
    product_id: int,
    quantity_change,
    movement_type: str,
    admin_id: int,
    variant_id: int | None = None,
    reference_type: str | None = None,
    reference_id: int | None = None,
    reason: str | None = None,
    allow_negative: bool = False,
) -> StockMovement:
    """
    Apply a signed stock change inside the current DB transaction.
    - If opening stock IS set and resulting stock would go negative, blocks unless allow_negative=True.
    - If stock was unknown (NULL), records movement without falsely treating opening stock as 0.
    """
    delta = _to_dec(quantity_change)
    target = get_target(product_id, variant_id)

    if target.current_stock is None:
        new_balance = delta
    else:
        new_balance = _to_dec(target.current_stock) + delta
        if (
            target.is_opening_stock_set
            and new_balance < Decimal("0")
            and not allow_negative
            and delta < Decimal("0")
        ):
            name = target.variant_label if hasattr(target, "variant_label") else target.name
            raise ValueError(
                f"Insufficient stock for {name}. Available: {target.current_stock}, requested deduction: {abs(delta)}."
            )

    target.current_stock = new_balance
    if movement_type == "opening_stock":
        target.is_opening_stock_set = True

    movement = StockMovement(
        product_id=product_id,
        variant_id=variant_id,
        movement_type=movement_type,
        quantity_change=delta,
        balance_after=new_balance,
        reference_type=reference_type,
        reference_id=reference_id,
        reason=reason,
        created_by=admin_id,
    )
    db.session.add(movement)
    return movement


def get_category_stock_setup_summary():
    """Return category-wise opening stock completion stats (never treating NULL as 0)."""
    categories = Category.query.filter_by(is_active=True).order_by(Category.display_order, Category.name).all()
    results = []
    for cat in categories:
        products = Product.query.filter_by(category_id=cat.id, is_active=True).all()
        total_units = 0
        completed_units = 0
        pending_items = []
        for p in products:
            if p.has_variants:
                variants = p.active_variants
                if not variants:
                    total_units += 1
                    if p.is_opening_stock_set:
                        completed_units += 1
                    else:
                        pending_items.append({"product": p, "variant": None})
                else:
                    for v in variants:
                        total_units += 1
                        if v.is_opening_stock_set:
                            completed_units += 1
                        else:
                            pending_items.append({"product": p, "variant": v})
            else:
                total_units += 1
                if p.is_opening_stock_set:
                    completed_units += 1
                else:
                    pending_items.append({"product": p, "variant": None})

        if total_units == 0 or completed_units == 0:
            status = "pending"
            status_label = "Stock Setup Pending"
        elif completed_units < total_units:
            status = "partially_completed"
            status_label = "Partially Completed"
        else:
            status = "completed"
            status_label = "Completed"

        pct = round((completed_units / total_units) * 100) if total_units > 0 else 0
        results.append(
            {
                "category": cat,
                "total": total_units,
                "completed": completed_units,
                "pending_count": total_units - completed_units,
                "percentage": pct,
                "status": status,
                "status_label": status_label,
                "pending_items": pending_items,
            }
        )
    return results


def get_low_stock_items():
    """Return products/variants whose opening stock IS set and current_stock <= min_stock_qty."""
    items = []
    products = Product.query.filter_by(is_active=True).all()
    for p in products:
        if p.has_variants:
            for v in p.active_variants:
                if v.is_opening_stock_set and v.current_stock is not None:
                    if _to_dec(v.current_stock) <= _to_dec(v.min_stock_qty):
                        items.append({"product": p, "variant": v, "stock": v.current_stock, "min": v.min_stock_qty})
        else:
            if p.is_opening_stock_set and p.current_stock is not None:
                if _to_dec(p.current_stock) <= _to_dec(p.min_stock_qty):
                    items.append({"product": p, "variant": None, "stock": p.current_stock, "min": p.min_stock_qty})
    return items
