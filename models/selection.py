from extensions import db
from models.admin import utcnow


class CustomerSelection(db.Model):
    """In-shop customer product selection request. Never deducts stock."""
    __tablename__ = "customer_selections"

    id = db.Column(db.Integer, primary_key=True)
    reference_no = db.Column(db.String(40), unique=True, nullable=False, index=True)
    session_id = db.Column(db.String(80), nullable=False, index=True)
    customer_name = db.Column(db.String(140), nullable=True)
    customer_mobile = db.Column(db.String(20), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    source = db.Column(db.String(20), nullable=False, default="qr")  # qr or tablet
    # new, under_review, availability_checked, converted_to_bill, cancelled
    status = db.Column(db.String(30), nullable=False, default="new", index=True)
    converted_bill_id = db.Column(
        db.Integer,
        db.ForeignKey("bills.id", use_alter=True, name="fk_selection_converted_bill"),
        nullable=True,
    )
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    items = db.relationship(
        "SelectionItem", backref="selection", lazy="dynamic", cascade="all, delete-orphan"
    )
    converted_bill = db.relationship("Bill", foreign_keys=[converted_bill_id])


class SelectionItem(db.Model):
    __tablename__ = "selection_items"

    id = db.Column(db.Integer, primary_key=True)
    selection_id = db.Column(
        db.Integer, db.ForeignKey("customer_selections.id"), nullable=False, index=True
    )
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False)
    variant_id = db.Column(db.Integer, db.ForeignKey("product_variants.id"), nullable=True)
    product_name_snapshot = db.Column(db.String(180), nullable=False)
    variant_label_snapshot = db.Column(db.String(160), nullable=True)
    unit_snapshot = db.Column(db.String(40), nullable=False, default="piece")
    requested_qty = db.Column(db.Numeric(12, 3), nullable=False)
    notes = db.Column(db.String(255), nullable=True)

    product = db.relationship("Product")
    variant = db.relationship("ProductVariant")
