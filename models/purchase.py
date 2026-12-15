
from datetime import datetime

from extensions import db


class Purchase(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False
    )

    lesson_filename = db.Column(db.String(255), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    amount = db.Column(db.Integer, nullable=False, default=500)

    status = db.Column(
        db.String(20),
        nullable=False,
        default="pending"
    )

    checkout_request_id = db.Column(
        db.String(100),
        unique=True,
        nullable=True
    )

    merchant_request_id = db.Column(db.String(100))

    mpesa_receipt = db.Column(
        db.String(50),
        unique=True,
        nullable=True
    )

    result_code = db.Column(db.String(20))
    result_description = db.Column(db.Text)

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )
