from extensions import db
from models.admin import utcnow


class OpeningStockEntry(db.Model):
    __tablename__ = "opening_stock_entries"

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False, index=True)
    variant_id = db.Column(db.Integer, db.ForeignKey("product_variants.id"), nullable=True)
    quantity = db.Column(db.Numeric(12, 3), nullable=False)
    notes = db.Column(db.Text, nullable=True)
    entered_by = db.Column(db.Integer, db.ForeignKey("admins.id"), nullable=False)
    entered_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    product = db.relationship("Product")
    variant = db.relationship("ProductVariant")
    admin = db.relationship("Admin")


class StockMovement(db.Model):
    """Immutable audit ledger of every stock change."""
    __tablename__ = "stock_movements"

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False, index=True)
    variant_id = db.Column(db.Integer, db.ForeignKey("product_variants.id"), nullable=True)
    # opening_stock, purchase_in, sale_out, free_item_out, manual_adjustment,
    # damaged_adjustment, bill_cancel_reversal, purchase_cancel_reversal
    movement_type = db.Column(db.String(40), nullable=False, index=True)
    quantity_change = db.Column(db.Numeric(12, 3), nullable=False)
    balance_after = db.Column(db.Numeric(12, 3), nullable=False)
    reference_type = db.Column(db.String(40), nullable=True)  # opening_stock, purchase, bill, manual
    reference_id = db.Column(db.Integer, nullable=True)
    reason = db.Column(db.String(255), nullable=True)
    created_by = db.Column(db.Integer, db.ForeignKey("admins.id"), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)

    product = db.relationship("Product")
    variant = db.relationship("ProductVariant")
    admin = db.relationship("Admin")
