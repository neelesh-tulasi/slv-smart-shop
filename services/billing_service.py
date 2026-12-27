from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from extensions import db
from models.admin import Setting, utcnow
from models.billing import Bill, BillItem
from models.customer import Customer, CustomerProductPrice
from models.payment import Payment, CreditRecord
from models.product import Product, ProductVariant
from models.selection import CustomerSelection
from services.stock_service import adjust_stock
from services.pricing_service import get_active_offer_for_product
from services.audit_service import log_action


def _money(val) -> Decimal:
    return Decimal(str(val or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _qty(val) -> Decimal:
    return Decimal(str(val or 0)).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


def generate_bill_number() -> str:
    prefix = Setting.get("bill_prefix", "SLV")
    year = date.today().year
    pattern = f"{prefix}-{year}-%"
    last_bill = (
        Bill.query.filter(Bill.bill_number.like(pattern))
        .order_by(Bill.id.desc())
        .first()
    )
    seq = 1
    if last_bill:
        try:
            seq = int(last_bill.bill_number.rsplit("-", 1)[-1]) + 1
        except (ValueError, IndexError):
            seq = Bill.query.count() + 1
    return f"{prefix}-{year}-{seq:04d}"


def create_confirmed_bill(
    admin_id: int,
    items_data: list[dict],
    cash_paid=0,
    upi_paid=0,
    credit_amount=0,
    customer_id: int | None = None,
    walkin_name: str | None = None,
    walkin_mobile: str | None = None,
    selection_id: int | None = None,
    bill_discount_amount=0,
    notes: str | None = None,
    credit_approved: bool = False,
    credit_due_days: int = 25,
    credit_approval_note: str | None = None,
    upi_reference: str | None = None,
    idempotency_token: str | None = None,
) -> Bill:
    """
    Atomically create a confirmed bill, snapshot all items, record split payments,
    optionally record manually-approved credit (max 25 days), update customer reference
    prices, and deduct stock (paid + free quantities separately in stock_movements).
    """
    if idempotency_token:
        existing = Bill.query.filter_by(idempotency_token=idempotency_token).first()
        if existing:
            return existing

    if not items_data:
        raise ValueError("Please add at least one product to the bill.")

    if selection_id:
        sel_check = db.session.get(CustomerSelection, selection_id)
        if not sel_check:
            raise ValueError("Customer selection not found.")
        if sel_check.converted_bill_id or sel_check.status in ("bill_created", "converted_to_bill"):
            raise ValueError("A bill has already been created for this customer selection.")
        if sel_check.status != "verified":
            raise ValueError("Customer selection must be verified ('Verified – Ready for Billing') before creating a bill.")

    customer = db.session.get(Customer, customer_id) if customer_id else None
    if customer_id and not customer:
        raise ValueError("Selected customer not found.")

    cust_name = customer.name if customer else (walkin_name.strip() if walkin_name and walkin_name.strip() else "Walk-in Customer")
    cust_mobile = customer.mobile if customer else (walkin_mobile.strip() if walkin_mobile and walkin_mobile.strip() else None)

    cash = _money(cash_paid)
    upi = _money(upi_paid)
    credit = _money(credit_amount)
    bill_disc = _money(bill_discount_amount)

    if cash < 0 or upi < 0 or credit < 0 or bill_disc < 0:
        raise ValueError("Payment and discount amounts cannot be negative.")

    # Credit validation rules
    max_credit_days = int(Setting.get("max_credit_days", "25"))
    if credit > 0:
        if not customer:
            raise ValueError("Credit is only available for registered customers.")
        if not credit_approved:
            raise ValueError("Owner must manually approve credit before confirming the bill.")
        if credit_due_days < 1 or credit_due_days > max_credit_days:
            raise ValueError(f"Credit period must be between 1 and {max_credit_days} days.")

    subtotal = Decimal("0.00")
    item_disc_total = Decimal("0.00")
    prepared_items = []

    for row in items_data:
        product_id = int(row["product_id"])
        variant_id = int(row["variant_id"]) if row.get("variant_id") else None
        product = db.session.get(Product, product_id)
        if not product:
            raise ValueError(f"Product ID {product_id} not found.")

        variant = None
        if variant_id:
            variant = db.session.get(ProductVariant, variant_id)
            if not variant or variant.product_id != product.id:
                raise ValueError(f"Invalid variant for {product.name}.")

        paid_qty = _qty(row.get("paid_qty", 0))
        free_qty = _qty(row.get("free_qty", 0))
        unit_price = _money(row.get("unit_price", 0))
        discount = _money(row.get("discount", 0))

        if paid_qty <= 0:
            raise ValueError(f"Paid quantity for {product.name} must be greater than zero.")
        if free_qty < 0 or unit_price < 0 or discount < 0:
            raise ValueError(f"Invalid negative values for {product.name}.")

        gross = _money(paid_qty * unit_price)
        if discount > gross:
            raise ValueError(f"Discount exceeds line amount for {product.name}.")
        line_total = _money(gross - discount)

        offer_id = None
        if row.get("offer_id"):
            offer = get_active_offer_for_product(product.id)
            if offer and offer.id == int(row["offer_id"]):
                offer_id = offer.id

        subtotal += gross
        item_disc_total += discount

        prepared_items.append(
            {
                "product": product,
                "variant": variant,
                "paid_qty": paid_qty,
                "free_qty": free_qty,
                "total_qty": paid_qty + free_qty,
                "unit_price": unit_price,
                "discount": discount,
                "line_total": line_total,
                "offer_id": offer_id,
                "pricing_note": row.get("pricing_note"),
            }
        )

    total_amount = _money(subtotal - item_disc_total - bill_disc)
    if total_amount < 0:
        raise ValueError("Bill discount cannot exceed subtotal.")

    total_paid = _money(cash + upi)
    if _money(total_paid + credit) > total_amount:
        raise ValueError("Total payment + credit cannot exceed the bill total.")

    remaining_balance = _money(total_amount - total_paid)

    # Determine payment status
    if remaining_balance <= Decimal("0.00"):
        payment_status = "paid"
    elif credit > Decimal("0.00") and total_paid == Decimal("0.00"):
        payment_status = "credit"
    elif total_paid > Decimal("0.00"):
        payment_status = "partial"
    else:
        payment_status = "unpaid"

    bill = Bill(
        bill_number=generate_bill_number(),
        idempotency_token=idempotency_token,
        customer_id=customer.id if customer else None,
        customer_name_snapshot=cust_name,
        customer_mobile_snapshot=cust_mobile,
        selection_id=selection_id,
        subtotal_amount=subtotal,
        item_discount_total=item_disc_total,
        bill_discount_amount=bill_disc,
        total_amount=total_amount,
        cash_paid=cash,
        upi_paid=upi,
        credit_amount=credit if credit > 0 else remaining_balance if (customer and credit_approved) else Decimal("0.00"),
        total_paid=total_paid,
        remaining_balance=remaining_balance,
        payment_status=payment_status,
        status="confirmed",
        notes=notes,
        created_by=admin_id,
    )
    db.session.add(bill)
    db.session.flush()

    for pi in prepared_items:
        p = pi["product"]
        v = pi["variant"]
        item = BillItem(
            bill_id=bill.id,
            product_id=p.id,
            variant_id=v.id if v else None,
            product_name_snapshot=p.name,
            variant_label_snapshot=v.variant_label if v else None,
            unit_snapshot=v.effective_unit if v else p.unit,
            paid_qty=pi["paid_qty"],
            free_qty=pi["free_qty"],
            total_qty_deducted=pi["total_qty"],
            actual_unit_price=pi["unit_price"],
            discount_amount=pi["discount"],
            line_total=pi["line_total"],
            offer_id=pi["offer_id"],
            pricing_note=pi["pricing_note"],
        )
        db.session.add(item)

        # Deduct paid qty
        adjust_stock(
            product_id=p.id,
            variant_id=v.id if v else None,
            quantity_change=-pi["paid_qty"],
            movement_type="sale_out",
            admin_id=admin_id,
            reference_type="bill",
            reference_id=bill.id,
            reason=f"Sold on bill {bill.bill_number}",
        )
        # Deduct free qty separately for full audit clarity (e.g., ₹50 Agarbathi 12+1 = 13)
        if pi["free_qty"] > 0:
            adjust_stock(
                product_id=p.id,
                variant_id=v.id if v else None,
                quantity_change=-pi["free_qty"],
                movement_type="free_item_out",
                admin_id=admin_id,
                reference_type="bill",
                reference_id=bill.id,
                reason=f"Free item on bill {bill.bill_number}",
            )

        # Save last price as reference ONLY for registered customers
        if customer:
            cpp = CustomerProductPrice.query.filter_by(
                customer_id=customer.id,
                product_id=p.id,
                variant_id=v.id if v else None,
            ).first()
            if cpp:
                cpp.last_price = pi["unit_price"]
            else:
                db.session.add(
                    CustomerProductPrice(
                        customer_id=customer.id,
                        product_id=p.id,
                        variant_id=v.id if v else None,
                        last_price=pi["unit_price"],
                    )
                )

    # Record split payment rows separately
    if cash > 0:
        db.session.add(
            Payment(
                bill_id=bill.id,
                customer_id=customer.id if customer else None,
                payment_method="cash",
                amount=cash,
                payment_type="bill_settlement",
                notes=f"Cash payment for {bill.bill_number}",
                recorded_by=admin_id,
            )
        )
    if upi > 0:
        db.session.add(
            Payment(
                bill_id=bill.id,
                customer_id=customer.id if customer else None,
                payment_method="upi",
                amount=upi,
                reference_no=upi_reference,
                payment_type="bill_settlement",
                notes=f"UPI payment for {bill.bill_number}",
                recorded_by=admin_id,
            )
        )

    # Record manually-approved credit (max 25 days)
    if credit > 0 and customer and credit_approved:
        today = date.today()
        db.session.add(
            CreditRecord(
                customer_id=customer.id,
                bill_id=bill.id,
                original_amount=credit,
                paid_amount=Decimal("0.00"),
                remaining_balance=credit,
                bill_date=today,
                due_date=today + timedelta(days=credit_due_days),
                approved_by=admin_id,
                approval_note=credit_approval_note,
                status="open",
            )
        )

    # Mark linked customer selection as bill_created
    if selection_id:
        sel = db.session.get(CustomerSelection, selection_id)
        if sel:
            sel.status = "bill_created"
            sel.converted_bill_id = bill.id

    log_action(
        action="bill_confirmed",
        entity_type="bill",
        entity_id=bill.id,
        details={
            "bill_number": bill.bill_number,
            "total_amount": str(bill.total_amount),
            "payment_status": bill.payment_status,
        },
        admin_id=admin_id,
    )
    return bill


def cancel_bill(bill_id: int, admin_id: int, reason: str) -> Bill:
    """
    Cancel a confirmed bill WITHOUT deleting it, reversing stock (paid + free)
    and cancelling any associated open credit record.
    """
    bill = db.session.get(Bill, bill_id)
    if not bill:
        raise ValueError("Bill not found.")
    if bill.status == "cancelled":
        raise ValueError("Bill is already cancelled.")
    if not reason or not reason.strip():
        raise ValueError("Cancellation reason is required.")

    bill.status = "cancelled"
    bill.cancel_reason = reason.strip()
    bill.cancelled_at = utcnow()

    for item in bill.items.all():
        adjust_stock(
            product_id=item.product_id,
            variant_id=item.variant_id,
            quantity_change=item.total_qty_deducted,
            movement_type="bill_cancel_reversal",
            admin_id=admin_id,
            reference_type="bill",
            reference_id=bill.id,
            reason=f"Cancelled bill {bill.bill_number}: {reason.strip()}",
        )

    if bill.credit_record and bill.credit_record.status != "cancelled":
        bill.credit_record.status = "cancelled"
        bill.credit_record.remaining_balance = Decimal("0.00")

    log_action(
        action="bill_cancelled",
        entity_type="bill",
        entity_id=bill.id,
        details={"bill_number": bill.bill_number, "reason": reason.strip()},
        admin_id=admin_id,
    )
    return bill


def record_bill_payment(
    bill_id: int,
    admin_id: int,
    amount,
    payment_method: str = "cash",
    reference_no: str | None = None,
    notes: str | None = None,
) -> Bill:
    """
    Record a cash or UPI payment against any confirmed bill with remaining balance > 0
    (unpaid, partial, or credit). Automatically updates linked CreditRecord if present.
    """
    bill = db.session.get(Bill, bill_id)
    if not bill:
        raise ValueError("Bill not found.")
    if bill.status != "confirmed":
        raise ValueError("Cannot record payment for a cancelled bill.")

    pay_amt = _money(amount)
    if pay_amt <= Decimal("0.00"):
        raise ValueError("Payment amount must be greater than zero.")
    if pay_amt > _money(bill.remaining_balance):
        raise ValueError("Payment amount cannot exceed the remaining balance.")

    method = (payment_method or "cash").lower()
    if method not in ("cash", "upi"):
        raise ValueError("Payment method must be Cash or UPI.")

    is_credit = bill.credit_record is not None and bill.credit_record.status in ("open", "partial")
    payment_type = "credit_installment" if is_credit else "bill_settlement"

    db.session.add(
        Payment(
            bill_id=bill.id,
            customer_id=bill.customer_id,
            payment_method=method,
            amount=pay_amt,
            reference_no=reference_no.strip() if reference_no and reference_no.strip() else None,
            payment_type=payment_type,
            notes=notes.strip() if notes and notes.strip() else f"Payment for {bill.bill_number}",
            recorded_by=admin_id,
        )
    )

    if method == "cash":
        bill.cash_paid = _money(bill.cash_paid) + pay_amt
    else:
        bill.upi_paid = _money(bill.upi_paid) + pay_amt

    bill.total_paid = _money(bill.total_paid) + pay_amt
    bill.remaining_balance = _money(bill.remaining_balance) - pay_amt
    if bill.remaining_balance <= Decimal("0.00"):
        bill.remaining_balance = Decimal("0.00")
        bill.payment_status = "paid"
    else:
        bill.payment_status = "partial"

    if is_credit:
        cr = bill.credit_record
        cr.paid_amount = _money(cr.paid_amount) + pay_amt
        cr.remaining_balance = _money(cr.remaining_balance) - pay_amt
        if cr.remaining_balance <= Decimal("0.00"):
            cr.remaining_balance = Decimal("0.00")
            cr.status = "settled"
        else:
            cr.status = "partial"

    log_action(
        action="bill_payment_recorded",
        entity_type="bill",
        entity_id=bill.id,
        details={
            "bill_number": bill.bill_number,
            "amount": str(pay_amt),
            "method": method,
            "payment_status": bill.payment_status,
        },
        admin_id=admin_id,
    )
    return bill

