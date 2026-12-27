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
    # new, under_review, verified, bill_created, rejected, cancelled
    status = db.Column(db.String(30), nullable=False, default="new", index=True)
    verified_by = db.Column(db.Integer, db.ForeignKey("admins.id"), nullable=True)
    verified_at = db.Column(db.DateTime, nullable=True)
    rejection_reason = db.Column(db.Text, nullable=True)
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
    verifier = db.relationship("Admin", foreign_keys=[verified_by])

    @property
    def status_label(self) -> str:
        labels = {
            "new": "New",
            "under_review": "Under Review",
            "verified": "Verified – Ready for Billing",
            "availability_checked": "Verified – Ready for Billing",
            "bill_created": "Bill Created",
            "converted_to_bill": "Bill Created",
            "rejected": "Rejected",
            "cancelled": "Cancelled",
        }
        return labels.get(self.status, self.status.replace("_", " ").title())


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
    approved_qty = db.Column(db.Numeric(12, 3), nullable=True)
    is_available = db.Column(db.Boolean, nullable=False, default=True)
    verification_note = db.Column(db.String(255), nullable=True)
    notes = db.Column(db.String(255), nullable=True)

    product = db.relationship("Product")
    variant = db.relationship("ProductVariant")

    @property
    def effective_qty(self):
        return self.approved_qty if self.approved_qty is not None else self.requested_qty
