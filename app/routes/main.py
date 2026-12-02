from flask import Blueprint, render_template

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def index():
    """Render the public landing page with safety notice and workflow overview."""
    return render_template("index.html")
