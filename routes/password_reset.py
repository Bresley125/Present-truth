
from datetime import datetime, timedelta
import secrets
import logging

from flask import (
    Blueprint, render_template, request,
    redirect, url_for, flash, session
)
from werkzeug.security import (
    generate_password_hash, check_password_hash
)

from extensions import db
from models.user import User
from models.password_reset import PasswordReset
from services.email import send_email


password_reset = Blueprint("password_reset", __name__)
logger = logging.getLogger(__name__)


def create_and_send_reset_code(user):
    now = datetime.utcnow()

    latest = PasswordReset.query.filter_by(
        user_id=user.id
    ).order_by(PasswordReset.created_at.desc()).first()

    # Allow only one code request every 40 seconds.
    if latest and now < latest.created_at + timedelta(seconds=40):
        return latest, False

    code = f"{secrets.randbelow(1000000):06d}"

    reset = PasswordReset(
        user_id=user.id,
        code_hash=generate_password_hash(code),
        expires_at=now + timedelta(seconds=40)
    )

    # Send the email before saving the new active code.
    send_email(
        user.email,
        "Present-Truth Password Reset",
        f"Your password reset code is: {code}\n\n"
        "This code expires in 40 seconds."
    )

    # Invalidate all previous codes.
    PasswordReset.query.filter_by(
        user_id=user.id,
        used=False
    ).update({"used": True})

    db.session.add(reset)
    db.session.commit()

    return reset, True


@password_reset.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()

        session.pop("reset_user_id", None)
        session.pop("reset_id", None)
        session.pop("reset_verified", None)

        user = User.query.filter_by(email=email).first()

        if user:
            try:
                reset, sent = create_and_send_reset_code(user)
                session["reset_user_id"] = user.id
                session["reset_id"] = reset.id
            except Exception:
                db.session.rollback()
                logger.exception("Password reset email failed.")

        flash(
            "If an account exists with that email, "
            "a verification code will be sent."
        )

        return redirect(url_for("password_reset.verify_code"))

    return render_template("auth/forgot_password.html")


@password_reset.route("/resend-code", methods=["POST"])
def resend_code():
    user_id = session.get("reset_user_id")

    if not user_id:
        return redirect(url_for("password_reset.forgot_password"))

    user = db.session.get(User, user_id)

    if not user:
        session.clear()
        return redirect(url_for("password_reset.forgot_password"))

    try:
        reset, sent = create_and_send_reset_code(user)
        session["reset_id"] = reset.id
        session.pop("reset_verified", None)
        session.pop("reset_verified_until", None)

        if sent:
            flash("A new verification code has been sent.")
        else:
            flash("Please wait before requesting another code.")

    except Exception:
        db.session.rollback()
        logger.exception("Could not resend password reset code.")
        flash("Could not send the email. Please try again.")

    return redirect(url_for("password_reset.verify_code"))



@password_reset.route("/verify-code", methods=["GET", "POST"])
def verify_code():
    user_id = session.get("reset_user_id")
    reset_id = session.get("reset_id")

    if not user_id or not reset_id:
        return redirect(url_for("password_reset.forgot_password"))

    reset = PasswordReset.query.filter_by(
        id=reset_id,
        user_id=user_id,
        used=False
    ).first()

    if not reset:
        flash("Invalid or expired code.")
        return redirect(url_for("password_reset.forgot_password"))

    if datetime.utcnow() >= reset.expires_at:
        reset.used = True
        db.session.commit()
        session.pop("reset_id", None)
        flash("Your code has expired. Request another one.")
        return redirect(url_for("password_reset.forgot_password"))

    if request.method == "POST":
        code = request.form.get("code", "").strip()

        if reset.attempts >= 5:
            reset.used = True
            db.session.commit()
            session.pop("reset_id", None)
            flash("Too many attempts. Request another code.")
            return redirect(url_for("password_reset.forgot_password"))

        reset.attempts += 1

        if not check_password_hash(reset.code_hash, code):
            if reset.attempts >= 5:
                reset.used = True

            db.session.commit()
            flash("Incorrect verification code.")
            return redirect(url_for("password_reset.verify_code"))

        db.session.commit()
        session["reset_verified"] = True
        session["reset_verified_until"] = (
            int(datetime.utcnow().timestamp()) + 300
        )

        return redirect(url_for("password_reset.reset_password"))

    return render_template(
        "auth/verify_code.html",
        expires_at=reset.expires_at.timestamp()
    )




@password_reset.route("/reset-password", methods=["GET", "POST"])
def reset_password():
    user_id = session.get("reset_user_id")
    reset_id = session.get("reset_id")

    if not user_id or not reset_id or not session.get("reset_verified"):
        return redirect(url_for("password_reset.forgot_password"))

    reset = PasswordReset.query.filter_by(
        id=reset_id,
        user_id=user_id,
        used=False
    ).first()

    verified_until = session.get("reset_verified_until")

    if (
        not reset
        or not verified_until
        or int(datetime.utcnow().timestamp()) >= verified_until
    ):
        session.clear()
        flash("Your verification session has expired. Start again.")
        return redirect(url_for("password_reset.forgot_password"))

    user = db.session.get(User, user_id)

    if not user:
        session.clear()
        return redirect(url_for("auth.login"))

    if request.method == "POST":
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if len(password) < 8:
            flash("Password must be at least 8 characters.")
            return redirect(url_for("password_reset.reset_password"))

        if password != confirm_password:
            flash("Passwords do not match.")
            return redirect(url_for("password_reset.reset_password"))

        user.set_password(password)
        reset.used = True
        db.session.commit()

        session.pop("reset_user_id", None)
        session.pop("reset_id", None)
        session.pop("reset_verified", None)
        session.pop("reset_verified_until", None)

        flash("Password changed successfully. Please sign in.")
        return redirect(url_for("auth.login"))

    return render_template("auth/reset_password.html")
