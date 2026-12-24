from datetime import date
from extensions import db
from models.admin import utcnow


class Payment(db.Model):
    __tablename__ = "payments"

    id = db.Column(db.Integer, primary_key=True)
    bill_id = db.Column(db.Integer, db.ForeignKey("bills.id"), nullable=False, index=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.id"), nullable=True, index=True)
    payment_method = db.Column(db.String(20), nullable=False)  # cash, upi
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    reference_no = db.Column(db.String(80), nullable=True)
    payment_type = db.Column(db.String(30), nullable=False, default="bill_settlement")  # bill_settlement, credit_installment
    notes = db.Column(db.Text, nullable=True)
    paid_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    recorded_by = db.Column(db.Integer, db.ForeignKey("admins.id"), nullable=False)

    recorder = db.relationship("Admin")


class CreditRecord(db.Model):
    __tablename__ = "credit_records"

    id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.id"), nullable=False, index=True)
    bill_id = db.Column(db.Integer, db.ForeignKey("bills.id"), unique=True, nullable=False)
    original_amount = db.Column(db.Numeric(12, 2), nullable=False)
    paid_amount = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    remaining_balance = db.Column(db.Numeric(12, 2), nullable=False)
    bill_date = db.Column(db.Date, nullable=False, default=date.today)
    due_date = db.Column(db.Date, nullable=False, index=True)
    approved_by = db.Column(db.Integer, db.ForeignKey("admins.id"), nullable=False)
    approval_note = db.Column(db.Text, nullable=True)
    # open, partial, settled, cancelled
    status = db.Column(db.String(20), nullable=False, default="open", index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    approver = db.relationship("Admin")

    @property
    def is_overdue(self) -> bool:
        return self.status in ("open", "partial") and date.today() > self.due_date
