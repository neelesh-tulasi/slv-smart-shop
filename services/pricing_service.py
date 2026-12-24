from datetime import date
from decimal import Decimal
from extensions import db
from models.product import Product, ProductVariant
from models.customer import CustomerProductPrice
from models.agarbathi import AgarbathiOffer, AgarbathiWholesaleRate


def get_reference_price_info(
    product_id: int,
    variant_id: int | None = None,
    customer_id: int | None = None,
) -> dict:
    """
    Return reference pricing hints ONLY (never forced during billing).
    Includes:
      - customer_last_price (if customer has bought this before)
      - reference_selling_price (from variant or product)
      - wholesale_dozen_rate (if agarbathi with a configured denomination rate)
      - active_offer (ONLY if specifically configured for this exact product_id)
    """
    product = db.session.get(Product, product_id)
    if not product:
        return {}

    variant = db.session.get(ProductVariant, variant_id) if variant_id else None

    ref_price = None
    if variant and variant.reference_selling_price is not None:
        ref_price = float(variant.reference_selling_price)
    elif product.reference_selling_price is not None:
        ref_price = float(product.reference_selling_price)

    cust_last_price = None
    cust_custom_price = None
    if customer_id:
        cpp = CustomerProductPrice.query.filter_by(
            customer_id=customer_id,
            product_id=product_id,
            variant_id=variant_id,
        ).first()
        if cpp:
            cust_last_price = float(cpp.last_price)
            if cpp.custom_reference_price is not None:
                cust_custom_price = float(cpp.custom_reference_price)

    wholesale_dozen_rate = None
    if product.is_agarbathi and product.packet_denomination is not None:
        rate = None
        if product.agarbathi_type_id:
            rate = AgarbathiWholesaleRate.query.filter_by(
                agarbathi_type_id=product.agarbathi_type_id,
                packet_denomination=product.packet_denomination,
                is_active=True,
            ).first()
        if not rate:
            rate = AgarbathiWholesaleRate.query.filter_by(
                agarbathi_type_id=None,
                packet_denomination=product.packet_denomination,
                is_active=True,
            ).first()
        if rate:
            wholesale_dozen_rate = float(rate.wholesale_dozen_rate)

    offer = get_active_offer_for_product(product_id)
    offer_info = None
    if offer:
        offer_info = {
            "id": offer.id,
            "name": offer.name,
            "buy_qty": float(offer.buy_qty),
            "free_qty": float(offer.free_qty),
        }

    return {
        "reference_selling_price": ref_price,
        "customer_last_price": cust_last_price,
        "customer_custom_price": cust_custom_price,
        "wholesale_dozen_rate": wholesale_dozen_rate,
        "active_offer": offer_info,
    }


def get_active_offer_for_product(product_id: int) -> AgarbathiOffer | None:
    """Return active offer scoped STRICTLY to the exact product_id (never leaks to others)."""
    today = date.today()
    offers = AgarbathiOffer.query.filter_by(product_id=product_id, is_active=True).all()
    for o in offers:
        if o.valid_from and today < o.valid_from:
            continue
        if o.valid_to and today > o.valid_to:
            continue
        return o
    return None


def calculate_offer_free_qty(product_id: int, paid_qty) -> tuple[Decimal, int | None]:
    """
    Calculate free quantity strictly for the configured offer product.
    Example: ₹50 Agarbathi Buy 12 Get 1 Free -> paid_qty=12 => (free_qty=1, offer_id).
    For paid_qty=24 => (free_qty=2, offer_id).
    For paid_qty=11 => (free_qty=0, None).
    For any other product without an offer => (free_qty=0, None).
    """
    paid = Decimal(str(paid_qty))
    offer = get_active_offer_for_product(product_id)
    if not offer or paid <= 0:
        return Decimal("0"), None

    buy_qty = Decimal(str(offer.buy_qty))
    free_per_bundle = Decimal(str(offer.free_qty))
    if buy_qty <= 0 or free_per_bundle <= 0:
        return Decimal("0"), None

    bundles = int(paid // buy_qty)
    if bundles <= 0:
        return Decimal("0"), None

    return free_per_bundle * bundles, offer.id
