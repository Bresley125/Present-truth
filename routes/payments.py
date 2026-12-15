
import os

from flask import Blueprint, request, jsonify, redirect, url_for, flash
from flask_login import login_required, current_user

from extensions import db
from models.purchase import Purchase
from services.mpesa import initiate_stk_push, query_stk_status, normalize_phone


payments = Blueprint("payments", __name__)


# Only these six lessons can be purchased.
ALLOWED_LESSONS = {
    "PROPHECY SEMINAR 2026 Syllabus.pdf",
    "Questions-on-the-Sealing-Message.pdf",
    "How The Trinity Got Into The Seventh Day Adventist Church.pdf",
    "third person of the Godhead Booklet.pdf",
    "DEFENDING 2520 BY JOELRUM-1.pdf",
    "1905,loughborough,the Great Second Advent Movement.pdf"
}


@payments.route("/buy-lesson", methods=["POST"])
@login_required
def buy_lesson():

    lesson_filename = request.form.get(
        "lesson_filename", ""
    ).strip()

    phone = request.form.get("phone", "").strip()

    if lesson_filename not in ALLOWED_LESSONS:
        flash("Invalid lesson selected.")
        return redirect(url_for("main.lessons"))

    try:
        phone = normalize_phone(phone)
    except ValueError:
        flash("Please enter a valid Kenyan M-Pesa number.")
        return redirect(url_for("main.lessons"))

    purchase = Purchase(
        user_id=current_user.id,
        lesson_filename=lesson_filename,
        phone=phone,
        amount=500,
        status="pending"
    )

    db.session.add(purchase)
    db.session.commit()

    try:

        response = initiate_stk_push(
            phone=phone,
            amount=500,
            account_reference=f"LESSON{purchase.id}"
        )

        checkout_id = response.get("CheckoutRequestID")

        if str(response.get("ResponseCode")) != "0" or not checkout_id:
            purchase.status = "failed"
            purchase.result_description = response.get(
                "ResponseDescription", "STK Push was not accepted."
            )
            db.session.commit()

            flash("M-Pesa could not start the payment. Please try again.")
            return redirect(url_for("main.lessons"))

        purchase.checkout_request_id = checkout_id
        purchase.merchant_request_id = response.get("MerchantRequestID")

        db.session.commit()

        flash("Check your phone for the M-Pesa payment prompt.")

    except Exception:
        db.session.rollback()

        purchase = db.session.get(Purchase, purchase.id)

        if purchase:
            purchase.status = "failed"
            purchase.result_description = "Payment request could not be started."
            db.session.commit()

        flash("We couldn't start the payment. Please try again later.")

    return redirect(url_for("main.lessons"))


@payments.route("/mpesa/callback", methods=["POST"])
def mpesa_callback():

    data = request.get_json(silent=True) or {}

    callback = data.get("Body", {}).get("stkCallback", {})

    checkout_id = callback.get("CheckoutRequestID")
    callback_code = callback.get("ResultCode")

    if not checkout_id:
        return jsonify({
            "ResultCode": 0,
            "ResultDesc": "Callback received"
        })

    purchase = Purchase.query.filter_by(
        checkout_request_id=checkout_id
    ).first()

    if not purchase:
        return jsonify({
            "ResultCode": 0,
            "ResultDesc": "Unknown payment"
        })

    if purchase.status == "success":
        return jsonify({
            "ResultCode": 0,
            "ResultDesc": "Already processed"
        })

    if str(callback_code) != "0":

        purchase.status = "failed"
        purchase.result_code = str(callback_code)
        purchase.result_description = callback.get("ResultDesc", "")

        db.session.commit()

        return jsonify({
            "ResultCode": 0,
            "ResultDesc": "Payment was not successful"
        })

    # Ask Safaricom to verify the transaction.
    try:

        verification = query_stk_status(checkout_id)

    except Exception:

        # Leave it pending if Safaricom cannot be reached.
        return jsonify({
            "ResultCode": 0,
            "ResultDesc": "Payment verification is pending"
        })

    # Verify the actual STK Query result.
    if str(verification.get("ResultCode")) != "0":
        return jsonify({
            "ResultCode": 0,
            "ResultDesc": "Payment has not been confirmed"
        })

    if verification.get("CheckoutRequestID") != checkout_id:
        return jsonify({
            "ResultCode": 0,
            "ResultDesc": "Checkout ID mismatch"
        })

    if (
        purchase.merchant_request_id
        and verification.get("MerchantRequestID")
        != purchase.merchant_request_id
    ):
        return jsonify({
            "ResultCode": 0,
            "ResultDesc": "Merchant ID mismatch"
        })

    # Read payment details from the callback.
    items = callback.get(
        "CallbackMetadata", {}
    ).get("Item", [])

    metadata = {
        item.get("Name"): item.get("Value")
        for item in items
    }

    try:
        paid_amount = float(metadata.get("Amount", 0))
        paid_phone = normalize_phone(metadata.get("PhoneNumber", ""))
        receipt = metadata.get("MpesaReceiptNumber")

    except (TypeError, ValueError):
        return jsonify({
            "ResultCode": 0,
            "ResultDesc": "Invalid payment details"
        })

    if (
        paid_amount != purchase.amount
        or paid_phone != purchase.phone
        or not receipt
    ):
        return jsonify({
            "ResultCode": 0,
            "ResultDesc": "Payment details do not match"
        })

    # Payment has passed the checks.
    purchase.status = "success"
    purchase.mpesa_receipt = str(receipt)
    purchase.result_code = "0"
    purchase.result_description = verification.get("ResultDesc", "")

    db.session.commit()

    return jsonify({
        "ResultCode": 0,
        "ResultDesc": "Payment successfully verified"
    })

