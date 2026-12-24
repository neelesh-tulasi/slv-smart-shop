from extensions import db
from models.admin import utcnow


class AgarbathiType(db.Model):
    __tablename__ = "agarbathi_types"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False)
    description = db.Column(db.Text, nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    fragrances = db.relationship(
        "AgarbathiFragrance", backref="agarbathi_type", lazy="dynamic", cascade="all, delete-orphan"
    )
    wholesale_rates = db.relationship(
        "AgarbathiWholesaleRate", backref="agarbathi_type", lazy="dynamic"
    )


class AgarbathiFragrance(db.Model):
    __tablename__ = "agarbathi_fragrances"
    __table_args__ = (
        db.UniqueConstraint("agarbathi_type_id", "name", name="uq_agarbathi_type_fragrance"),
    )

    id = db.Column(db.Integer, primary_key=True)
    agarbathi_type_id = db.Column(db.Integer, db.ForeignKey("agarbathi_types.id"), nullable=False)
    name = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)


class AgarbathiWholesaleRate(db.Model):
    """Manually configured wholesale dozen rate per denomination (never auto-multiplied)."""
    __tablename__ = "agarbathi_wholesale_rates"
    __table_args__ = (
        db.UniqueConstraint(
            "agarbathi_type_id", "packet_denomination", name="uq_agarbathi_type_denom"
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    agarbathi_type_id = db.Column(db.Integer, db.ForeignKey("agarbathi_types.id"), nullable=True)
    packet_denomination = db.Column(db.Numeric(10, 2), nullable=False)
    wholesale_dozen_rate = db.Column(db.Numeric(12, 2), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class AgarbathiOffer(db.Model):
    """Configurable offer scoped strictly to a specific product (e.g., ₹50 Agarbathi 12+1)."""
    __tablename__ = "agarbathi_offers"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(140), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False, index=True)
    buy_qty = db.Column(db.Numeric(12, 3), nullable=False, default=12)
    free_qty = db.Column(db.Numeric(12, 3), nullable=False, default=1)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    valid_from = db.Column(db.Date, nullable=True)
    valid_to = db.Column(db.Date, nullable=True)
    notes = db.Column(db.Text, nullable=True)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    product = db.relationship("Product", backref=db.backref("agarbathi_offers", lazy="dynamic"))
