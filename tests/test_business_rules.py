from datetime import date, timedelta
from decimal import Decimal
import pytest
from extensions import db
from models.agarbathi import AgarbathiOffer, AgarbathiWholesaleRate
from models.billing import Bill
from models.customer import Customer
from models.inventory import StockMovement
from models.product import Product
from models.selection import CustomerSelection
from services.billing_service import create_confirmed_bill, cancel_bill, record_bill_payment
from services.pricing_service import calculate_offer_free_qty, get_reference_price_info
from services.receipt_service import generate_bill_pdf
from services.stock_service import record_opening_stock
from services.whatsapp_service import build_whatsapp_share_url


def test_unknown_stock_distinct_from_zero(app, admin):
    p = Product.query.filter(Product.has_variants.is_(False)).first()
    assert p.current_stock is None
    assert p.is_opening_stock_set is False
    assert p.stock_display == "Setup Pending"

    record_opening_stock(p.id, 0, admin.id, notes="Confirmed empty shelf")
    db.session.commit()
    assert p.current_stock == Decimal("0")
    assert p.is_opening_stock_set is True
    assert p.stock_display != "Setup Pending"


def test_agarbathi_50_offer_12_plus_1_and_isolation(app, admin):
    p50 = Product.query.filter_by(packet_denomination=Decimal("50.00")).first()
    p10 = Product.query.filter_by(packet_denomination=Decimal("10.00")).first()
    record_opening_stock(p50.id, 50, admin.id)
    record_opening_stock(p10.id, 50, admin.id)
    db.session.commit()

    # Offer applies to ₹50 product ONLY
    free_50, offer_id_50 = calculate_offer_free_qty(p50.id, 12)
    assert free_50 == Decimal("1")
    assert offer_id_50 is not None

    # ₹10 product must NOT get the offer
    free_10, offer_id_10 = calculate_offer_free_qty(p10.id, 12)
    assert free_10 == Decimal("0")
    assert offer_id_10 is None

    # Confirm bill with 12 paid + 1 free => stock decreases by 13
    bill = create_confirmed_bill(
        admin_id=admin.id,
        items_data=[{
            "product_id": p50.id,
            "paid_qty": 12,
            "free_qty": 1,
            "unit_price": 45.00,
            "offer_id": offer_id_50,
        }],
        cash_paid=540.00,
    )
    db.session.commit()

    assert bill.total_amount == Decimal("540.00")
    assert p50.current_stock == Decimal("37")  # 50 - 13 = 37
    item = bill.items.first()
    assert item.paid_qty == Decimal("12")
    assert item.free_qty == Decimal("1")
    assert item.total_qty_deducted == Decimal("13")

    # Separate stock movement audit entries exist
    sale_mv = StockMovement.query.filter_by(reference_id=bill.id, movement_type="sale_out").first()
    free_mv = StockMovement.query.filter_by(reference_id=bill.id, movement_type="free_item_out").first()
    assert sale_mv.quantity_change == Decimal("-12")
    assert free_mv.quantity_change == Decimal("-1")

    # Cancelling bill reverses all 13 back to 50 without deleting bill
    cancel_bill(bill.id, admin.id, "Customer returned order")
    db.session.commit()
    assert bill.status == "cancelled"
    assert p50.current_stock == Decimal("50")


def test_wholesale_dozen_rate_manual_not_multiplied(app):
    rate_10 = AgarbathiWholesaleRate.query.filter_by(packet_denomination=Decimal("10.00")).first()
    assert rate_10.wholesale_dozen_rate == Decimal("100.00")
    assert rate_10.wholesale_dozen_rate != Decimal("120.00")


def test_customer_selection_no_prices_no_stock_deduction(app, client, admin):
    p = Product.query.filter(Product.has_variants.is_(False)).first()
    record_opening_stock(p.id, 30, admin.id)
    db.session.commit()

    resp = client.get(f"/select/category/{p.category_id}")
    assert resp.status_code == 200
    assert b"Add to My List" in resp.data
    assert b"Rs." not in resp.data
    assert b"\xe2\x82\xb9" not in resp.data  # no ₹ symbol on customer page

    client.post("/select/cart/add", data={"product_id": p.id, "qty": "5"})
    sub = client.post("/select/submit", data={"customer_name": "Test Visitor"}, follow_redirects=True)
    assert sub.status_code == 200
    assert b"SEL-" in sub.data

    sel = CustomerSelection.query.first()
    assert sel is not None
    assert sel.status == "new"
    # Stock MUST remain unchanged
    assert p.current_stock == Decimal("30")


def test_flexible_pricing_and_historical_accuracy(app, admin):
    p = Product.query.filter(Product.has_variants.is_(False), Product.name.like("%Camphor%")).first()
    c1 = Customer.query.first()
    c2 = Customer(name="Second Customer [Test]")
    db.session.add(c2)
    db.session.flush()

    b1 = create_confirmed_bill(
        admin_id=admin.id,
        customer_id=c1.id,
        items_data=[{"product_id": p.id, "paid_qty": 2, "unit_price": 20.00}],
        cash_paid=40.00,
    )
    b2 = create_confirmed_bill(
        admin_id=admin.id,
        customer_id=c2.id,
        items_data=[{"product_id": p.id, "paid_qty": 2, "unit_price": 24.00}],
        upi_paid=48.00,
    )
    db.session.commit()

    # Reference price differs per customer
    assert get_reference_price_info(p.id, None, c1.id)["customer_last_price"] == 20.0
    assert get_reference_price_info(p.id, None, c2.id)["customer_last_price"] == 24.0

    # Edit product name & reference price later — old bills MUST NOT change
    original_name = p.name
    p.name = "Renamed Camphor Product"
    p.reference_selling_price = Decimal("99.00")
    db.session.commit()

    old_item = b1.items.first()
    assert old_item.product_name_snapshot == original_name
    assert old_item.actual_unit_price == Decimal("20.00")


def test_split_payment_credit_approval_pdf_and_whatsapp(app, admin):
    p = Product.query.filter(Product.has_variants.is_(False), Product.name.like("%Kumkum%")).first()
    c = Customer.query.first()

    # Credit WITHOUT manual approval must fail
    with pytest.raises(ValueError, match="manually approve credit"):
        create_confirmed_bill(
            admin_id=admin.id,
            customer_id=c.id,
            items_data=[{"product_id": p.id, "paid_qty": 10, "unit_price": 15.00}],
            cash_paid=50.00,
            credit_amount=100.00,
            credit_approved=False,
        )

    # Credit > 25 days must fail
    with pytest.raises(ValueError, match="between 1 and 25 days"):
        create_confirmed_bill(
            admin_id=admin.id,
            customer_id=c.id,
            items_data=[{"product_id": p.id, "paid_qty": 10, "unit_price": 15.00}],
            cash_paid=50.00,
            credit_amount=100.00,
            credit_approved=True,
            credit_due_days=30,
        )

    # Split Cash + UPI + manually approved Credit (25 days)
    bill = create_confirmed_bill(
        admin_id=admin.id,
        customer_id=c.id,
        items_data=[{"product_id": p.id, "paid_qty": 10, "unit_price": 15.00}],
        cash_paid=40.00,
        upi_paid=30.00,
        credit_amount=80.00,
        credit_approved=True,
        credit_due_days=25,
    )
    db.session.commit()

    assert bill.total_amount == Decimal("150.00")
    assert bill.cash_paid == Decimal("40.00")
    assert bill.upi_paid == Decimal("30.00")
    assert bill.credit_amount == Decimal("80.00")
    assert bill.remaining_balance == Decimal("80.00")
    assert bill.payments.count() == 2
    assert bill.credit_record.due_date == date.today() + timedelta(days=25)

    # PDF receipt bytes valid
    pdf_bytes = generate_bill_pdf(bill)
    assert pdf_bytes.startswith(b"%PDF")

    # WhatsApp share link contains bill number
    wa_url = build_whatsapp_share_url(bill)
    assert "wa.me" in wa_url
    assert bill.bill_number in wa_url


def test_unpaid_bill_marked_as_paid(app, admin):
    p = Product.query.filter(Product.has_variants.is_(False), Product.name.like("%Kumkum%")).first()
    bill = create_confirmed_bill(
        admin_id=admin.id,
        items_data=[{"product_id": p.id, "paid_qty": 2, "unit_price": 50.00}],
        cash_paid=0.00,
    )
    db.session.commit()
    assert bill.payment_status == "unpaid"
    assert bill.remaining_balance == Decimal("100.00")

    # Partial payment first
    record_bill_payment(bill.id, admin.id, amount=40.00, payment_method="cash")
    db.session.commit()
    assert bill.payment_status == "partial"
    assert bill.remaining_balance == Decimal("60.00")

    # Remaining via UPI -> becomes PAID
    record_bill_payment(bill.id, admin.id, amount=60.00, payment_method="upi", reference_no="UPI123")
    db.session.commit()
    assert bill.payment_status == "paid"
    assert bill.remaining_balance == Decimal("0.00")
    assert bill.cash_paid == Decimal("40.00")
    assert bill.upi_paid == Decimal("60.00")


def test_product_image_upload_optimize_replace_delete_and_security(app, client, admin, tmp_path):
    import io
    from PIL import Image
    from models.product import ProductImage
    from services.upload_service import save_optimized_product_image
    from werkzeug.datastructures import FileStorage

    # 1. Optimization & resize (1600x1200 PNG -> <=1000px WebP)
    buf = io.BytesIO()
    Image.new("RGB", (1600, 1200), color=(91, 35, 51)).save(buf, format="PNG")
    buf.seek(0)
    fs = FileStorage(stream=buf, filename="big_photo.png", content_type="image/png")
    saved_name = save_optimized_product_image(fs, str(tmp_path))
    assert saved_name.endswith(".webp")
    out_img = Image.open(tmp_path / saved_name)
    assert max(out_img.size) <= 1000

    # 2. Reject fake disguised image (text file renamed to .jpg)
    fake_buf = io.BytesIO(b"this is not really an image")
    fake_fs = FileStorage(stream=fake_buf, filename="hack.jpg", content_type="image/jpeg")
    with pytest.raises(ValueError, match="Invalid or corrupted"):
        save_optimized_product_image(fake_fs, str(tmp_path))

    # 3. Reject unsupported extension
    bad_ext = FileStorage(stream=io.BytesIO(b"abc"), filename="notes.txt", content_type="text/plain")
    with pytest.raises(ValueError, match="Unsupported image type"):
        save_optimized_product_image(bad_ext, str(tmp_path))

    # 4. Upload via admin route & verify display on both admin and customer pages
    app.config["PRODUCT_UPLOAD_DIR"] = str(tmp_path)
    p = Product.query.filter(Product.has_variants.is_(False)).first()
    client.post("/admin/login", data={"username": "owner", "password": "slv12345"})

    img1 = io.BytesIO()
    Image.new("RGB", (400, 400), color=(200, 155, 60)).save(img1, format="JPEG")
    img1.seek(0)
    resp = client.post(
        f"/admin/products/{p.id}/images/upload",
        data={"images": (img1, "thread_sample.jpg")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert ProductImage.query.filter_by(product_id=p.id).count() == 1
    pi = ProductImage.query.filter_by(product_id=p.id).first()
    assert pi.is_primary is True
    assert pi.file_path.startswith("uploads/products/")
    assert pi.file_path.endswith(".webp")

    # Verify customer page & admin list show the image path
    cust_page = client.get(f"/select/category/{p.category_id}")
    assert pi.file_path.encode() in cust_page.data
    admin_list = client.get("/admin/products/")
    assert pi.file_path.encode() in admin_list.data

    # Verify placeholder appears when no image exists
    other_p = Product.query.filter(Product.id != p.id).first()
    if other_p and not other_p.primary_image_path:
        cust_other = client.get(f"/select/category/{other_p.category_id}")
        assert b"product-placeholder.svg" in cust_other.data

    # 5. Delete image cleanly
    del_resp = client.post(f"/admin/products/images/{pi.id}/delete", follow_redirects=True)
    assert del_resp.status_code == 200
    assert ProductImage.query.filter_by(product_id=p.id).count() == 0


def test_hybrid_pwa_owner_vs_customer_website_separation(app, client):
    # Customer website: normal mobile web, NO manifest, NO service worker, NO admin links
    for url in ["/select/", "/select/category/1", "/select/review"]:
        r = client.get(url)
        assert r.status_code == 200
        assert b"manifest.json" not in r.data
        assert b"serviceWorker" not in r.data
        assert b"/admin/billing" not in r.data

    # Unauthenticated access to pending-count API is blocked
    unauth = client.get("/admin/selections/api/pending-count")
    assert unauth.status_code == 302

    # Owner PWA: manifest + scoped service worker with no-store cache policy
    sw = client.get("/admin/sw.js")
    assert sw.status_code == 200
    assert sw.headers.get("Service-Worker-Allowed") == "/admin/"
    assert "no-store" in sw.headers.get("Cache-Control", "")

    manifest = client.get("/static/manifest.json")
    assert manifest.status_code == 200
    mjson = manifest.get_json()
    assert mjson["scope"] == "/admin/"
    assert mjson["start_url"] == "/admin/dashboard"
    assert mjson["display"] == "standalone"
    for icon in mjson["icons"]:
        assert client.get(icon["src"]).status_code == 200

    # Login page also registers SW & manifest for Android install
    login_page = client.get("/admin/login")
    assert login_page.status_code == 200
    assert b"manifest.json" in login_page.data
    assert b"/admin/sw.js" in login_page.data


def test_verified_selection_to_billing_workflow_and_duplicate_guard(app, client, admin):
    from services.stock_service import record_opening_stock
    prods = Product.query.filter(Product.has_variants.is_(False)).limit(2).all()
    p1, p2 = prods[0], prods[1]
    record_opening_stock(p1.id, 20, admin.id)
    record_opening_stock(p2.id, 20, admin.id)
    db.session.commit()

    # 1. Customer submits selection -> New, stock unchanged
    client.post("/select/cart/add", data={"product_id": p1.id, "qty": "5"})
    client.post("/select/cart/add", data={"product_id": p2.id, "qty": "2"})
    client.post("/select/submit", data={"customer_name": "Ramesh [Test]", "customer_mobile": "9876543210"})
    sel = CustomerSelection.query.order_by(CustomerSelection.id.desc()).first()
    assert sel.status == "new"
    assert p1.current_stock == Decimal("20")

    client.post("/admin/login", data={"username": "owner", "password": "slv12345"})

    # 2. Cannot create bill before verification
    unverified_get = client.get(f"/admin/billing/new?selection_id={sel.id}")
    assert unverified_get.status_code == 302
    with pytest.raises(ValueError, match="must be verified"):
        create_confirmed_bill(
            admin_id=admin.id,
            items_data=[{"product_id": p1.id, "paid_qty": 5, "unit_price": 10}],
            selection_id=sel.id,
            cash_paid=50,
        )

    # 3. Owner reviews: modifies p1 qty 5->3, marks p2 unavailable, saves Under Review
    items = sel.items.all()
    i1 = next(i for i in items if i.product_id == p1.id)
    i2 = next(i for i in items if i.product_id == p2.id)
    client.post(
        f"/admin/selections/{sel.id}/verify",
        data={
            "action": "save_review",
            f"approved_qty_{i1.id}": "3",
            f"available_{i1.id}": "1",
            f"approved_qty_{i2.id}": "0",
        },
    )
    db.session.refresh(sel)
    assert sel.status == "under_review"
    detail_review = client.get(f"/admin/selections/{sel.id}")
    assert b"Create Bill" not in detail_review.data
    assert p1.current_stock == Decimal("20")

    # 4. Owner marks Verified - Ready for Billing -> Create Bill appears, stock still 20
    client.post(
        f"/admin/selections/{sel.id}/verify",
        data={
            "action": "verify_ready",
            f"approved_qty_{i1.id}": "3",
            f"available_{i1.id}": "1",
            f"approved_qty_{i2.id}": "0",
        },
    )
    db.session.refresh(sel)
    assert sel.status == "verified"
    detail_verified = client.get(f"/admin/selections/{sel.id}")
    assert b"Create Bill" in detail_verified.data
    assert p1.current_stock == Decimal("20")

    # 5. Billing page loads ONLY available item with approved qty 3
    bill_page = client.get(f"/admin/billing/new?selection_id={sel.id}")
    assert bill_page.status_code == 200
    assert p1.name.encode() in bill_page.data
    assert p2.name.encode() not in bill_page.data

    # 6. Confirm final bill -> stock deducts ONLY now, status becomes bill_created
    bill = create_confirmed_bill(
        admin_id=admin.id,
        items_data=[{"product_id": p1.id, "paid_qty": 3, "unit_price": 25.00}],
        selection_id=sel.id,
        walkin_name=sel.customer_name,
        cash_paid=75.00,
    )
    db.session.commit()
    db.session.refresh(sel)
    assert sel.status == "bill_created"
    assert sel.converted_bill_id == bill.id
    assert p1.current_stock == Decimal("17")  # 20 - 3
    assert p2.current_stock == Decimal("20")  # untouched

    # 7. Duplicate bill for same selection is prevented
    dup_get = client.get(f"/admin/billing/new?selection_id={sel.id}")
    assert dup_get.status_code == 302
    with pytest.raises(ValueError, match="already been created"):
        create_confirmed_bill(
            admin_id=admin.id,
            items_data=[{"product_id": p1.id, "paid_qty": 3, "unit_price": 25.00}],
            selection_id=sel.id,
            cash_paid=75.00,
        )

    # 8. Public customer status page shows approved qty without prices
    status_page = client.get(f"/select/status/{sel.reference_no}")
    assert status_page.status_code == 200
    assert b"Bill Created" in status_page.data
    assert b"\xe2\x82\xb9" not in status_page.data


def test_purchase_draft_confirm_negative_stock_and_damage(app, client, admin):
    from services.stock_service import record_opening_stock, adjust_stock
    from models.supplier import Supplier, Purchase

    p = Product.query.filter(Product.has_variants.is_(False)).first()
    sup = Supplier.query.first()
    record_opening_stock(p.id, 10, admin.id)
    db.session.commit()

    # Negative stock blocked on confirmed counted item without explicit override
    with pytest.raises(ValueError, match="Insufficient stock"):
        adjust_stock(p.id, -15, "sale_out", admin.id, reason="Test over-sell")
    db.session.rollback()

    # Damaged stock deduction reduces stock
    adjust_stock(p.id, -2, "damaged_adjustment", admin.id, reason="Torn packet")
    db.session.commit()
    assert p.current_stock == Decimal("8")

    # Purchase saved as DRAFT does NOT increase stock; confirming DOES
    client.post("/admin/login", data={"username": "owner", "password": "slv12345"})
    import json
    client.post(
        "/admin/purchases/new",
        data={
            "supplier_id": sup.id,
            "save_mode": "draft",
            "payment_method": "cash",
            "items_json": json.dumps([{"product_id": p.id, "quantity": 12, "purchase_price": 20}]),
        },
        follow_redirects=True,
    )
    purchase = Purchase.query.order_by(Purchase.id.desc()).first()
    assert purchase.status == "draft"
    assert p.current_stock == Decimal("8")  # unchanged!

    client.post(f"/admin/purchases/{purchase.id}/confirm", follow_redirects=True)
    db.session.refresh(purchase)
    db.session.refresh(p)
    assert purchase.status == "confirmed"
    assert p.current_stock == Decimal("20")  # 8 + 12


def test_reports_csv_pdf_offline_pwa_and_csrf(app, client, admin):
    p = Product.query.filter(Product.has_variants.is_(False)).first()
    create_confirmed_bill(
        admin_id=admin.id,
        items_data=[{"product_id": p.id, "paid_qty": 2, "unit_price": 30.00}],
        cash_paid=60.00,
    )
    db.session.commit()

    client.post("/admin/login", data={"username": "owner", "password": "slv12345"})

    # Dashboard, Reports CSV & PDF, Offline PWA fallback
    assert client.get("/admin/dashboard").status_code == 200
    assert client.get("/admin/offline").status_code == 200
    csv_resp = client.get("/admin/reports/export/csv?period=today")
    assert csv_resp.status_code == 200
    assert b"Bill Number" in csv_resp.data
    pdf_resp = client.get("/admin/reports/export/pdf?period=today")
    assert pdf_resp.status_code == 200
    assert pdf_resp.data.startswith(b"%PDF")

    # Logout blocks admin routes
    client.post("/admin/logout")
    assert client.get("/admin/dashboard").status_code == 302

    # CSRF check when WTF_CSRF_ENABLED=True
    app.config["WTF_CSRF_ENABLED"] = True
    bad = client.post("/admin/login", data={"username": "owner", "password": "slv12345"})
    assert bad.status_code == 400
    app.config["WTF_CSRF_ENABLED"] = False



    # Log in as owner & verify PWA tags + live selection appearance
    client.post("/admin/login", data={"username": "owner", "password": "slv12345"})
    dash = client.get("/admin/dashboard")
    assert dash.status_code == 200
    assert b"manifest.json" in dash.data
    assert b"/admin/sw.js" in dash.data

    # Customer submits a selection -> immediately visible in owner pending-count API
    p = Product.query.first()
    client.post("/select/cart/add", data={"product_id": p.id, "qty": "2"})
    client.post("/select/submit", data={"customer_name": "Phone Visitor"})
    api = client.get("/admin/selections/api/pending-count")
    assert api.status_code == 200
    assert api.get_json()["new_count"] >= 1
    assert api.get_json()["latest_customer"] == "Phone Visitor"



