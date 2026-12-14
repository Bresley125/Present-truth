
from flask import Blueprint, render_template
from flask_login import login_required

main = Blueprint("main", __name__)


@main.route("/")
def home():
    return render_template("index.html")


@main.route("/about")
@login_required
def about():
    return render_template("about.html")


@main.route("/contact")
@login_required
def contact():
    return render_template("contact.html")


@main.route("/programs")
@login_required
def programs():
    return render_template("programs.html")


@main.route("/support")
@login_required
def support():
    return render_template("support.html")

@main.route("/lessons")
@login_required
def lessons():
    return render_template("lessons.html")
