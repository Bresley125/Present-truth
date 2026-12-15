
import logging

from flask import Blueprint, request, jsonify, redirect, url_for, flash
from flask_login import login_required, current_user

from extensions import db
from models.purchase import Purchase
from services.mpesa import initiate_stk_push, normalize_phone


payments = Blueprint("payments", __name__)
logger = logging.getLogger(__name__)


ALLOWED_LESSONS = {
    "PROPHECY SEMINAR 2026 Syllabus.pdf",
    "Questions-on-the-Sealing-Message.pdf",
    "How The Trinity Got Into The Seventh Day Adventist Church.pdf",
    "third person of the Godhead Booklet.pdf",
    "DEFENDING 2520 BY JOELRUM-1.pdf",
    "1905,loughborough,the Great Second Advent Movement.pdf",
}


@payments.route("/buy-lesson", methods=["POST"])
@login_required
def buy_lesson():

    lesson_filename = request.form.get("lesson_filename", "")
    phone = request.form.get("phone", "")

    if lesson_filename not in ALLOWED_LESSONS:
        flash("Invalid lesson selected.", "error")
        return redirect(url_for("main.lessons"))

    try:
        phone = normalize_phone(phone)
    except ValueError:
        flash("Please enter a valid Kenyan phone number.", "error")
        return redirect(url_for("main.lessons"))

    purchase = Purchase(
        user_id=current_user.id,
        lesson_filename=lesson_filename,
        phone=phone,
        amount=500,
        status="pending"
    )

    try:
        db.session.add(purchase)
        db.session.commit()

        response = initiate_stk_push(
            phone=phone,
            amount=purchase.amount,
            account_reference=f"LESSON{purchase.id}"
        )

        if str(response.get("ResponseCode")) != "0":
            purchase.status = "failed"
            purchase.result_description = response.get(
                "ResponseDescription",
                "M-Pesa rejected the payment request."
            )
            db.session.commit()

            flash("Could not start the M-Pesa payment. Please try again.", "error")
            return redirect(url_for("main.lessons"))

        checkout_id = response.get("CheckoutRequestID")

        if not checkout_id:
            purchase.status = "failed"
            purchase.result_description = "Missing CheckoutRequestID."
            db.session.commit()

            flash("Payment could not be started. Please try again.", "error")
            return redirect(url_for("main.lessons"))

        purchase.checkout_request_id = checkout_id
        purchase.merchant_request_id = response.get("MerchantRequestID")
        db.session.commit()

        flash(
            "Check your phone and follow the M-Pesa payment prompt.",
            "success"
        )

    except Exception:
        db.session.rollback()
        logger.exception("Could not initiate lesson payment.")

        flash("Something went wrong while starting payment.", "error")

    return redirect(url_for("main.lessons"))


@payments.route("/mpesa/callback", methods=["POST"])
def mpesa_callback():

    try:
        data = request.get_json(silent=True) or {}

        callback = (
            data.get("Body", {})
            .get("stkCallback", {})
        )

        checkout_id = callback.get("CheckoutRequestID")
        merchant_id = callback.get("MerchantRequestID")
        result_code = callback.get("ResultCode")
        result_description = callback.get("ResultDesc", "")

        if not checkout_id or result_code is None:
            return jsonify({"Result": "Accepted"}), 200

        purchase = Purchase.query.filter_by(
            checkout_request_id=checkout_id
        ).first()

        if not purchase:
            return jsonify({"Result": "Accepted"}), 200

        # Ignore callbacks for purchases already processed.
        if purchase.status != "pending":
            return jsonify({"Result": "Accepted"}), 200

        # Check that the merchant request belongs to this purchase.
        if (
            not purchase.merchant_request_id
            or str(merchant_id) != str(purchase.merchant_request_id)
        ):
            logger.warning("Merchant request ID mismatch.")
            return jsonify({"Result": "Accepted"}), 200

        purchase.result_code = str(result_code)
        purchase.result_description = result_description

        # A nonzero result means the payment was unsuccessful.
        if str(result_code) != "0":
            purchase.status = "failed"
            db.session.commit()
            return jsonify({"Result": "Accepted"}), 200

        # Read the successful payment metadata.
        metadata = (
            callback.get("CallbackMetadata", {})
            .get("Item", [])
        )

        details = {
            item.get("Name"): item.get("Value")
            for item in metadata
            if isinstance(item, dict) and item.get("Name")
        }

        receipt = details.get("MpesaReceiptNumber")
        amount = details.get("Amount")
        callback_phone = details.get("PhoneNumber")

        if not receipt or amount is None or callback_phone is None:
            logger.warning("Payment callback is missing required metadata.")
            return jsonify({"Result": "Accepted"}), 200

        try:
            callback_phone = normalize_phone(callback_phone)
            amount = float(amount)
        except (ValueError, TypeError):
            logger.warning("Invalid payment metadata.")
            return jsonify({"Result": "Accepted"}), 200

        # Confirm amount and phone match the original purchase.
        if amount != purchase.amount or callback_phone != purchase.phone:
            logger.warning("Payment amount or phone mismatch.")
            return jsonify({"Result": "Accepted"}), 200

        # Prevent a receipt from being reused for another purchase.
        existing_receipt = Purchase.query.filter(
            Purchase.mpesa_receipt == receipt,
            Purchase.id != purchase.id
        ).first()

        if existing_receipt:
            logger.warning("Duplicate M-Pesa receipt detected.")
            return jsonify({"Result": "Accepted"}), 200

        purchase.mpesa_receipt = receipt
        purchase.status = "success"

        db.session.commit()

        return jsonify({"Result": "Accepted"}), 200

    except Exception:
        db.session.rollback()
        logger.exception("M-Pesa callback processing failed.")

        return jsonify({"Result": "Accepted"}), 200
