"""
Initial master data and clearly-marked SAMPLE data seeder.
Safe to run multiple times (idempotent).
"""
from decimal import Decimal
from extensions import db
from models.admin import Admin, Setting
from models.product import Category, Subcategory, Product, ProductVariant
from models.agarbathi import (
    AgarbathiType,
    AgarbathiFragrance,
    AgarbathiWholesaleRate,
    AgarbathiOffer,
)
from models.customer import CustomerBusinessType, CustomerPricingCategory, Customer
from models.supplier import Supplier, SupplierCategory


def seed_defaults(include_sample_data: bool = True):
    # 1. Default Owner Admin (change password after first login!)
    if not Admin.query.filter_by(username="owner").first():
        owner = Admin(
            username="owner",
            full_name="Shop Owner",
            role="owner",
            is_active=True,
        )
        owner.set_password("slv12345")
        db.session.add(owner)

    # 2. Default Shop Settings
    defaults = {
        "shop_name": ("SRI LAKSHMI VENKATESHWARA TAILORING MATERIALS AND AGARBATHIS", "Full shop name"),
        "shop_address": ("", "Shop address for receipts"),
        "shop_phone": ("", "Shop phone number for receipts"),
        "bill_prefix": ("SLV", "Prefix for bill numbers"),
        "max_credit_days": ("25", "Maximum allowed credit period in days"),
        "qr_base_url": ("", "Public URL base for QR code (auto-detected if blank)"),
    }
    for k, (v, desc) in defaults.items():
        if not Setting.query.filter_by(key=k).first():
            db.session.add(Setting(key=k, value=v, description=desc))

    # 3. Master 5 Categories (always required)
    cat_defs = [
        ("Tailoring Materials", "tailoring-materials", "Threads (Dharalu), needles, zippers, buttons, canvas & tailoring items", 1),
        ("Flower-Making Materials", "flower-making-materials", "Special threads, flower-stitching threads, needles & garland materials", 2),
        ("Hotel & Restaurant Packing Materials", "hotel-packing-materials", "Threads, packing materials & related accessories", 3),
        ("Agarbathis", "agarbathis", "Normal & Sandal agarbathis (wholesale & retail)", 4),
        ("Pooja Samagri", "pooja-samagri", "Kumkum, pasupu, camphor, cotton wicks, pooja oils & sambrani", 5),
    ]
    cat_map = {}
    for name, slug, desc, order in cat_defs:
        cat = Category.query.filter_by(slug=slug).first()
        if not cat:
            cat = Category(name=name, slug=slug, description=desc, display_order=order)
            db.session.add(cat)
            db.session.flush()
        cat_map[slug] = cat

    # 4. Customer Business Types (separate from pricing category!)
    for bt in ["Tailoring Shop", "Flower Shop", "Garland Maker", "General Customer", "Small Restaurant", "Hotel", "Other"]:
        if not CustomerBusinessType.query.filter_by(name=bt).first():
            db.session.add(CustomerBusinessType(name=bt))

    # 5. Customer Pricing Categories
    for pc in ["Regular/Daily Customer", "Retail Customer", "Wholesale Customer"]:
        if not CustomerPricingCategory.query.filter_by(name=pc).first():
            db.session.add(CustomerPricingCategory(name=pc))

    # 6. Agarbathi Types (Normal & Sandal)
    type_map = {}
    for tname, tdesc in [
        ("Normal", "Regular agarbathi varieties"),
        ("Sandal", "Sandalwood-based agarbathi varieties"),
    ]:
        at = AgarbathiType.query.filter_by(name=tname).first()
        if not at:
            at = AgarbathiType(name=tname, description=tdesc)
            db.session.add(at)
            db.session.flush()
        type_map[tname] = at

    db.session.commit()

    if not include_sample_data or Product.query.first():
        return

    # ==========================================================
    # CLEARLY MARKED SAMPLE DATA (for initial testing & preview)
    # The owner can edit, deactivate, or replace all sample rows.
    # ==========================================================

    # Sample Subcategories
    for slug, sub_names in [
        ("tailoring-materials", ["Threads (Dharalu)", "Needles", "Zippers", "Buttons", "Canvas"]),
        ("flower-making-materials", ["Special Threads", "Garland Materials"]),
        ("pooja-samagri", ["Kumkum & Pasupu", "Camphor", "Wicks & Oils", "Sambrani"]),
    ]:
        for sname in sub_names:
            if not Subcategory.query.filter_by(category_id=cat_map[slug].id, name=sname).first():
                db.session.add(Subcategory(category_id=cat_map[slug].id, name=sname))

    # Sample Agarbathi Fragrances (dynamically stored, editable by owner)
    normal_type = type_map["Normal"]
    sandal_type = type_map["Sandal"]
    sample_frags = [
        (normal_type.id, "Jasmine [Sample]"),
        (normal_type.id, "Rose [Sample]"),
        (normal_type.id, "Lavender [Sample]"),
        (sandal_type.id, "Mysore Sandal [Sample]"),
        (sandal_type.id, "Pure Chandan [Sample]"),
    ]
    frag_map = {}
    for tid, fname in sample_frags:
        f = AgarbathiFragrance(agarbathi_type_id=tid, name=fname)
        db.session.add(f)
        db.session.flush()
        frag_map[fname] = f

    # Sample Agarbathi Wholesale Dozen Rates (manually configured, NOT denom * 12)
    sample_rates = [
        (1, "10.00"),
        (5, "50.00"),
        (10, "100.00"),
        (20, "200.00"),
        (25, "250.00"),
        (50, "500.00"),
        (100, "1000.00"),
    ]
    for denom, rate in sample_rates:
        db.session.add(
            AgarbathiWholesaleRate(
                agarbathi_type_id=None,
                packet_denomination=Decimal(denom),
                wholesale_dozen_rate=Decimal(rate),
            )
        )

    # Sample Supplier
    sup = Supplier(
        name="Sri Balaji Wholesale Traders [Sample]",
        mobile="9000000001",
        address="Begum Bazar, Hyderabad",
    )
    db.session.add(sup)
    db.session.flush()
    db.session.add(SupplierCategory(supplier_id=sup.id, category_id=cat_map["tailoring-materials"].id))
    db.session.add(SupplierCategory(supplier_id=sup.id, category_id=cat_map["agarbathis"].id))

    # Sample Products (stock = NULL => Opening Stock Setup Pending!)
    thread = Product(
        name="Polyester Thread (Dharam) [Sample]",
        category_id=cat_map["tailoring-materials"].id,
        brand="Vardhman",
        unit="reel",
        has_variants=True,
        purchase_price=Decimal("8.00"),
        reference_selling_price=Decimal("12.00"),
        min_stock_qty=Decimal("20"),
        primary_supplier_id=sup.id,
        current_stock=None,
        is_opening_stock_set=False,
    )
    db.session.add(thread)
    db.session.flush()
    for lbl, col in [("White / Regular", "White"), ("Black / Regular", "Black"), ("Red / Regular", "Red")]:
        db.session.add(
            ProductVariant(
                product_id=thread.id,
                variant_label=lbl,
                colour=col,
                reference_selling_price=Decimal("12.00"),
                min_stock_qty=Decimal("10"),
                current_stock=None,
                is_opening_stock_set=False,
            )
        )

    sample_products = [
        Product(
            name="Machine Needles #14 [Sample]",
            category_id=cat_map["tailoring-materials"].id,
            brand="Organ",
            size="14",
            unit="packet",
            purchase_price=Decimal("30.00"),
            reference_selling_price=Decimal("45.00"),
            min_stock_qty=Decimal("5"),
            primary_supplier_id=sup.id,
        ),
        Product(
            name="Flower Stitching Thread [Sample]",
            category_id=cat_map["flower-making-materials"].id,
            brand="Kaveri",
            unit="bundle",
            purchase_price=Decimal("18.00"),
            reference_selling_price=Decimal("25.00"),
            min_stock_qty=Decimal("10"),
        ),
        Product(
            name="Hotel Packing Twine Thread [Sample]",
            category_id=cat_map["hotel-packing-materials"].id,
            unit="roll",
            purchase_price=Decimal("22.00"),
            reference_selling_price=Decimal("30.00"),
            min_stock_qty=Decimal("10"),
        ),
        Product(
            name="Agarbathi ₹10 Packet [Sample]",
            category_id=cat_map["agarbathis"].id,
            brand="SLV Special",
            unit="packet",
            is_agarbathi=True,
            agarbathi_type_id=normal_type.id,
            agarbathi_fragrance_id=frag_map["Jasmine [Sample]"].id,
            packet_denomination=Decimal("10.00"),
            sale_mode="both",
            purchase_price=Decimal("7.50"),
            reference_selling_price=Decimal("10.00"),
            min_stock_qty=Decimal("24"),
        ),
        Product(
            name="Agarbathi ₹50 Special Packet [Sample]",
            category_id=cat_map["agarbathis"].id,
            brand="SLV Gold",
            unit="packet",
            is_agarbathi=True,
            agarbathi_type_id=sandal_type.id,
            agarbathi_fragrance_id=frag_map["Mysore Sandal [Sample]"].id,
            packet_denomination=Decimal("50.00"),
            sale_mode="both",
            purchase_price=Decimal("38.00"),
            reference_selling_price=Decimal("50.00"),
            min_stock_qty=Decimal("13"),
        ),
        Product(
            name="Premium Sandal Retail Agarbathi [Sample]",
            category_id=cat_map["agarbathis"].id,
            brand="SLV Royal",
            unit="box",
            is_agarbathi=True,
            agarbathi_type_id=sandal_type.id,
            agarbathi_fragrance_id=frag_map["Pure Chandan [Sample]"].id,
            packet_denomination=Decimal("100.00"),
            sale_mode="retail_only",
            purchase_price=Decimal("70.00"),
            reference_selling_price=Decimal("120.00"),
            min_stock_qty=Decimal("5"),
        ),
        Product(
            name="Pure Camphor (Karpooram) [Sample]",
            category_id=cat_map["pooja-samagri"].id,
            unit="packet",
            purchase_price=Decimal("15.00"),
            reference_selling_price=Decimal("25.00"),
            min_stock_qty=Decimal("10"),
        ),
        Product(
            name="Kumkum Pack [Sample]",
            category_id=cat_map["pooja-samagri"].id,
            unit="packet",
            purchase_price=Decimal("10.00"),
            reference_selling_price=Decimal("15.00"),
            min_stock_qty=Decimal("10"),
        ),
    ]
    for sp in sample_products:
        db.session.add(sp)
    db.session.flush()

    # Exact ₹50 Agarbathi 12+1 Offer scoped strictly to "Agarbathi ₹50 Special Packet [Sample]"
    agarbathi_50 = next(p for p in sample_products if p.packet_denomination == Decimal("50.00"))
    db.session.add(
        AgarbathiOffer(
            name="₹50 Agarbathi Buy 12 Get 1 Free",
            product_id=agarbathi_50.id,
            buy_qty=Decimal("12"),
            free_qty=Decimal("1"),
            is_active=True,
            notes="Paid 12 + Free 1 = 13 stock deducted. Applies ONLY to this ₹50 product.",
        )
    )

    # Sample Customer
    bt_tailor = CustomerBusinessType.query.filter_by(name="Tailoring Shop").first()
    pc_regular = CustomerPricingCategory.query.filter_by(name="Regular/Daily Customer").first()
    db.session.add(
        Customer(
            name="Lakshmi Tailors [Sample]",
            mobile="9000000002",
            business_type_id=bt_tailor.id if bt_tailor else None,
            pricing_category_id=pc_regular.id if pc_regular else None,
            is_credit_eligible=True,
            notes="Sample regular customer",
        )
    )

    db.session.commit()


if __name__ == "__main__":
    from app import create_app
    application = create_app()
    with application.app_context():
        seed_defaults(include_sample_data=True)
        print("Database seeded successfully.")
