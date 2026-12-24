from extensions import db
from models.admin import utcnow


class CustomerBusinessType(db.Model):
    __tablename__ = "customer_business_types"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)


class CustomerPricingCategory(db.Model):
    __tablename__ = "customer_pricing_categories"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)


class Customer(db.Model):
    __tablename__ = "customers"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(140), nullable=False, index=True)
    mobile = db.Column(db.String(20), nullable=True, index=True)
    business_type_id = db.Column(
        db.Integer, db.ForeignKey("customer_business_types.id"), nullable=True
    )
    pricing_category_id = db.Column(
        db.Integer, db.ForeignKey("customer_pricing_categories.id"), nullable=True
    )
    address = db.Column(db.Text, nullable=True)
    notes = db.Column(db.Text, nullable=True)
    is_credit_eligible = db.Column(db.Boolean, nullable=False, default=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    registered_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    business_type = db.relationship("CustomerBusinessType", backref="customers")
    pricing_category = db.relationship("CustomerPricingCategory", backref="customers")
    bills = db.relationship("Bill", backref="customer", lazy="dynamic")
    payments = db.relationship("Payment", backref="customer", lazy="dynamic")
    credit_records = db.relationship("CreditRecord", backref="customer", lazy="dynamic")

    @property
    def outstanding_balance(self) -> float:
        from models.payment import CreditRecord
        records = self.credit_records.filter(
            CreditRecord.status.in_(["open", "partial"])
        ).all()
        return round(sum(float(r.remaining_balance) for r in records), 2)


class CustomerProductPrice(db.Model):
    """Reference-only price history for a specific customer and product/variant."""
    __tablename__ = "customer_product_prices"
    __table_args__ = (
        db.UniqueConstraint(
            "customer_id", "product_id", "variant_id", name="uq_cust_prod_var_price"
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.id"), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False, index=True)
    variant_id = db.Column(db.Integer, db.ForeignKey("product_variants.id"), nullable=True)
    last_price = db.Column(db.Numeric(12, 2), nullable=False)
    custom_reference_price = db.Column(db.Numeric(12, 2), nullable=True)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    customer = db.relationship("Customer", backref="product_prices")
    product = db.relationship("Product")
    variant = db.relationship("ProductVariant")
