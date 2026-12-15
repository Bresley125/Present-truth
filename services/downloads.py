
import os

from flask import Blueprint, send_from_directory, abort, render_template
from flask_login import login_required, current_user

from models.purchase import Purchase


downloads = Blueprint("downloads", __name__)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PDF_FOLDER = os.path.join(BASE_DIR, "private_pdfs")


@downloads.route("/my-lessons")
@login_required
def my_lessons():

    purchases = Purchase.query.filter_by(
        user_id=current_user.id,
        status="success"
    ).order_by(Purchase.created_at.desc()).all()

    return render_template(
        "my_lessons.html",
        purchases=purchases
    )


@downloads.route("/download-lesson/<int:purchase_id>")
@login_required
def download_lesson(purchase_id):

    purchase = Purchase.query.filter_by(
        id=purchase_id,
        user_id=current_user.id,
        status="success"
    ).first()

    if not purchase:
        abort(403)

    if not purchase.lesson_filename.lower().endswith(".pdf"):
        abort(404)

    if not os.path.isfile(os.path.join(PDF_FOLDER, purchase.lesson_filename)):
        abort(404)

    return send_from_directory(
        PDF_FOLDER,
        purchase.lesson_filename,
        as_attachment=True
    )
