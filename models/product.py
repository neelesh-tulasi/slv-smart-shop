from extensions import db
from models.admin import utcnow


class Category(db.Model):
    __tablename__ = "categories"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    slug = db.Column(db.String(140), unique=True, nullable=False, index=True)
    description = db.Column(db.Text, nullable=True)
    image_path = db.Column(db.String(255), nullable=True)
    display_order = db.Column(db.Integer, nullable=False, default=0)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    subcategories = db.relationship(
        "Subcategory", backref="category", lazy="dynamic", cascade="all, delete-orphan"
    )
    products = db.relationship("Product", backref="category", lazy="dynamic")


class Subcategory(db.Model):
    __tablename__ = "subcategories"
    __table_args__ = (
        db.UniqueConstraint("category_id", "name", name="uq_subcategory_cat_name"),
    )

    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id"), nullable=False)
    name = db.Column(db.String(120), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    products = db.relationship("Product", backref="subcategory", lazy="dynamic")


class Product(db.Model):
    __tablename__ = "products"

    id = db.Column(db.Integer, primary_key=True)
    sku_code = db.Column(db.String(64), unique=True, nullable=True, index=True)
    name = db.Column(db.String(180), nullable=False, index=True)
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id"), nullable=False, index=True)
    subcategory_id = db.Column(db.Integer, db.ForeignKey("subcategories.id"), nullable=True)
    brand = db.Column(db.String(120), nullable=True)
    colour = db.Column(db.String(80), nullable=True)
    size = db.Column(db.String(80), nullable=True)
    unit = db.Column(db.String(40), nullable=False, default="piece")
    has_variants = db.Column(db.Boolean, nullable=False, default=False)

    # Agarbathi-specific metadata
    is_agarbathi = db.Column(db.Boolean, nullable=False, default=False)
    agarbathi_type_id = db.Column(db.Integer, db.ForeignKey("agarbathi_types.id"), nullable=True)
    agarbathi_fragrance_id = db.Column(
        db.Integer, db.ForeignKey("agarbathi_fragrances.id"), nullable=True
    )
    packet_denomination = db.Column(db.Numeric(10, 2), nullable=True)
    sale_mode = db.Column(db.String(20), nullable=False, default="both")  # both, retail_only, wholesale_only

    # Pricing (reference only; never forced during billing)
    purchase_price = db.Column(db.Numeric(12, 2), nullable=True)
    reference_selling_price = db.Column(db.Numeric(12, 2), nullable=True)

    # Stock: NULL means opening stock has NOT been entered yet (unknown != 0)
    current_stock = db.Column(db.Numeric(12, 3), nullable=True)
    min_stock_qty = db.Column(db.Numeric(12, 3), nullable=False, default=0)
    is_opening_stock_set = db.Column(db.Boolean, nullable=False, default=False)

    primary_supplier_id = db.Column(db.Integer, db.ForeignKey("suppliers.id"), nullable=True)
    description = db.Column(db.Text, nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    variants = db.relationship(
        "ProductVariant", backref="product", lazy="dynamic", cascade="all, delete-orphan"
    )
    images = db.relationship(
        "ProductImage", backref="product", lazy="dynamic", cascade="all, delete-orphan"
    )
    agarbathi_type = db.relationship("AgarbathiType", backref="products")
    agarbathi_fragrance = db.relationship("AgarbathiFragrance", backref="products")
    primary_supplier = db.relationship("Supplier", backref="primary_products")

    @property
    def primary_image_path(self) -> str | None:
        img = self.images.filter_by(is_primary=True).first()
        if not img:
            img = self.images.first()
        return img.file_path if img else None

    @property
    def active_variants(self):
        return self.variants.filter_by(is_active=True).order_by(ProductVariant.variant_label).all()

    @property
    def stock_display(self) -> str:
        if not self.is_opening_stock_set or self.current_stock is None:
            return "Setup Pending"
        val = float(self.current_stock)
        if val.is_integer():
            return f"{int(val)} {self.unit}"
        return f"{val:.3g} {self.unit}"


class ProductVariant(db.Model):
    __tablename__ = "product_variants"

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False, index=True)
    variant_label = db.Column(db.String(160), nullable=False)
    brand = db.Column(db.String(120), nullable=True)
    colour = db.Column(db.String(80), nullable=True)
    size = db.Column(db.String(80), nullable=True)
    unit = db.Column(db.String(40), nullable=True)
    purchase_price = db.Column(db.Numeric(12, 2), nullable=True)
    reference_selling_price = db.Column(db.Numeric(12, 2), nullable=True)

    # Stock: NULL means opening stock has NOT been entered yet (unknown != 0)
    current_stock = db.Column(db.Numeric(12, 3), nullable=True)
    min_stock_qty = db.Column(db.Numeric(12, 3), nullable=False, default=0)
    is_opening_stock_set = db.Column(db.Boolean, nullable=False, default=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    @property
    def effective_unit(self) -> str:
        return self.unit or self.product.unit

    @property
    def stock_display(self) -> str:
        if not self.is_opening_stock_set or self.current_stock is None:
            return "Setup Pending"
        val = float(self.current_stock)
        u = self.effective_unit
        if val.is_integer():
            return f"{int(val)} {u}"
        return f"{val:.3g} {u}"


class ProductImage(db.Model):
    __tablename__ = "product_images"

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False, index=True)
    variant_id = db.Column(db.Integer, db.ForeignKey("product_variants.id"), nullable=True)
    file_path = db.Column(db.String(255), nullable=False)
    is_primary = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
