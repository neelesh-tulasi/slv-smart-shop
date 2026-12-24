from datetime import date
from extensions import db
from models.admin import utcnow


class Supplier(db.Model):
    __tablename__ = "suppliers"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False, index=True)
    mobile = db.Column(db.String(20), nullable=True)
    address = db.Column(db.Text, nullable=True)
    notes = db.Column(db.Text, nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    category_links = db.relationship(
        "SupplierCategory", backref="supplier", lazy="dynamic", cascade="all, delete-orphan"
    )
    product_links = db.relationship(
        "SupplierProduct", backref="supplier", lazy="dynamic", cascade="all, delete-orphan"
    )
    purchases = db.relationship("Purchase", backref="supplier", lazy="dynamic")


class SupplierCategory(db.Model):
    __tablename__ = "supplier_categories"
    __table_args__ = (
        db.UniqueConstraint("supplier_id", "category_id", name="uq_supplier_category"),
    )

    id = db.Column(db.Integer, primary_key=True)
    supplier_id = db.Column(db.Integer, db.ForeignKey("suppliers.id"), nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id"), nullable=False)

    category = db.relationship("Category")


class SupplierProduct(db.Model):
    __tablename__ = "supplier_products"
    __table_args__ = (
        db.UniqueConstraint("supplier_id", "product_id", name="uq_supplier_product"),
    )

    id = db.Column(db.Integer, primary_key=True)
    supplier_id = db.Column(db.Integer, db.ForeignKey("suppliers.id"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False)
    last_purchase_price = db.Column(db.Numeric(12, 2), nullable=True)

    product = db.relationship("Product")


class Purchase(db.Model):
    __tablename__ = "purchases"

    id = db.Column(db.Integer, primary_key=True)
    supplier_id = db.Column(db.Integer, db.ForeignKey("suppliers.id"), nullable=False, index=True)
    supplier_bill_no = db.Column(db.String(80), nullable=True)
    purchase_date = db.Column(db.Date, nullable=False, default=date.today, index=True)
    total_amount = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    payment_method = db.Column(db.String(20), nullable=False, default="cash")  # cash, upi, bank_transfer
    payment_status = db.Column(db.String(20), nullable=False, default="paid")  # paid, pending
    attachment_path = db.Column(db.String(255), nullable=True)
    status = db.Column(db.String(20), nullable=False, default="confirmed")  # confirmed, cancelled
    notes = db.Column(db.Text, nullable=True)
    created_by = db.Column(db.Integer, db.ForeignKey("admins.id"), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    items = db.relationship(
        "PurchaseItem", backref="purchase", lazy="dynamic", cascade="all, delete-orphan"
    )
    creator = db.relationship("Admin")


class PurchaseItem(db.Model):
    __tablename__ = "purchase_items"

    id = db.Column(db.Integer, primary_key=True)
    purchase_id = db.Column(db.Integer, db.ForeignKey("purchases.id"), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False)
    variant_id = db.Column(db.Integer, db.ForeignKey("product_variants.id"), nullable=True)
    product_name_snapshot = db.Column(db.String(180), nullable=False)
    variant_label_snapshot = db.Column(db.String(160), nullable=True)
    quantity = db.Column(db.Numeric(12, 3), nullable=False)
    purchase_price = db.Column(db.Numeric(12, 2), nullable=False)
    line_total = db.Column(db.Numeric(12, 2), nullable=False)

    product = db.relationship("Product")
    variant = db.relationship("ProductVariant")
