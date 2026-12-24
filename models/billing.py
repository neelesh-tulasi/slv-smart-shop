from extensions import db
from models.admin import utcnow


class Bill(db.Model):
    """Confirmed bill with immutable snapshot totals. Never hard-deleted."""
    __tablename__ = "bills"

    id = db.Column(db.Integer, primary_key=True)
    bill_number = db.Column(db.String(40), unique=True, nullable=False, index=True)
    idempotency_token = db.Column(db.String(80), unique=True, nullable=True, index=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.id"), nullable=True, index=True)
    customer_name_snapshot = db.Column(db.String(140), nullable=False, default="Walk-in Customer")
    customer_mobile_snapshot = db.Column(db.String(20), nullable=True)
    selection_id = db.Column(db.Integer, db.ForeignKey("customer_selections.id"), nullable=True)

    subtotal_amount = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    item_discount_total = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    bill_discount_amount = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    total_amount = db.Column(db.Numeric(12, 2), nullable=False, default=0)

    cash_paid = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    upi_paid = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    credit_amount = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    total_paid = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    remaining_balance = db.Column(db.Numeric(12, 2), nullable=False, default=0)

    # paid, partial, credit, unpaid
    payment_status = db.Column(db.String(20), nullable=False, default="paid", index=True)
    # confirmed, cancelled
    status = db.Column(db.String(20), nullable=False, default="confirmed", index=True)
    cancel_reason = db.Column(db.Text, nullable=True)
    cancelled_at = db.Column(db.DateTime, nullable=True)
    notes = db.Column(db.Text, nullable=True)

    created_by = db.Column(db.Integer, db.ForeignKey("admins.id"), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)

    items = db.relationship(
        "BillItem", backref="bill", lazy="dynamic", cascade="all, delete-orphan"
    )
    payments = db.relationship("Payment", backref="bill", lazy="dynamic")
    credit_record = db.relationship("CreditRecord", backref="bill", uselist=False)
    selection = db.relationship("CustomerSelection", foreign_keys=[selection_id])
    creator = db.relationship("Admin")


class BillItem(db.Model):
    """Historical bill line item storing exact snapshots at time of sale."""
    __tablename__ = "bill_items"

    id = db.Column(db.Integer, primary_key=True)
    bill_id = db.Column(db.Integer, db.ForeignKey("bills.id"), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False, index=True)
    variant_id = db.Column(db.Integer, db.ForeignKey("product_variants.id"), nullable=True)

    product_name_snapshot = db.Column(db.String(180), nullable=False)
    variant_label_snapshot = db.Column(db.String(160), nullable=True)
    unit_snapshot = db.Column(db.String(40), nullable=False, default="piece")

    paid_qty = db.Column(db.Numeric(12, 3), nullable=False)
    free_qty = db.Column(db.Numeric(12, 3), nullable=False, default=0)
    total_qty_deducted = db.Column(db.Numeric(12, 3), nullable=False)

    actual_unit_price = db.Column(db.Numeric(12, 2), nullable=False)
    discount_amount = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    line_total = db.Column(db.Numeric(12, 2), nullable=False)

    offer_id = db.Column(db.Integer, db.ForeignKey("agarbathi_offers.id"), nullable=True)
    pricing_note = db.Column(db.String(255), nullable=True)

    product = db.relationship("Product")
    variant = db.relationship("ProductVariant")
    offer = db.relationship("AgarbathiOffer")
