
from flask import Blueprint, render_template
from flask_login import login_required, current_user
from flask_wtf import FlaskForm
from wtforms import SelectField
from wtforms.validators import DataRequired
from sqlalchemy import func

from app import db
from app.models import RequestResponse
from app.services.ml_service import (
    load_metrics,
    predict_illustrative_response,
)

ml_demo_bp = Blueprint("ml_demo", __name__)


class MLDemoForm(FlaskForm):

    request_urgency = SelectField(
        "Request Urgency",
        choices=[
            ("Normal", "Normal"),
            ("Urgent", "Urgent"),
        ],
        validators=[DataRequired()],
    )

    distance_band = SelectField(
        "Distance Band (Illustrative)",
        choices=[
            ("Near", "Near"),
            ("Medium", "Medium"),
            ("Far", "Far"),
        ],
        validators=[DataRequired()],
    )

    stated_availability = SelectField(
        "Stated Availability",
        choices=[
            ("Available", "Available"),
            ("Unavailable", "Unavailable"),
        ],
        validators=[DataRequired()],
    )

    request_time_band = SelectField(
        "Request Time Band",
        choices=[
            ("Morning", "Morning"),
            ("Afternoon", "Afternoon"),
            ("Evening", "Evening"),
        ],
        validators=[DataRequired()],
    )


@ml_demo_bp.route("/ml-demo", methods=["GET", "POST"])
@login_required
def index():

    form = MLDemoForm()
    prediction = None

    # Get the logged-in user's actual response history.
    accepted_count = (
        db.session.query(func.count(RequestResponse.id))
        .filter(
            RequestResponse.donor_user_id == current_user.id,
            RequestResponse.status == "Accepted",
        )
        .scalar()
        or 0
    )

    declined_count = (
        db.session.query(func.count(RequestResponse.id))
        .filter(
            RequestResponse.donor_user_id == current_user.id,
            RequestResponse.status == "Declined",
        )
        .scalar()
        or 0
    )

    total_responses = accepted_count + declined_count

    # Calculate actual historical percentages for display.
    if total_responses > 0:
        historical_acceptance_rate = round(
            (accepted_count / total_responses) * 100, 2
        )
        historical_decline_rate = round(
            (declined_count / total_responses) * 100, 2
        )
    else:
        historical_acceptance_rate = None
        historical_decline_rate = None

    if form.validate_on_submit():

        prediction = predict_illustrative_response(
            request_urgency=form.request_urgency.data,
            distance_band=form.distance_band.data,
            stated_availability=form.stated_availability.data,
            previous_accepted_count=accepted_count,
            previous_declined_count=declined_count,
            request_time_band=form.request_time_band.data,
        )

    metrics = load_metrics()

    return render_template(
        "ml_demo.html",
        form=form,
        prediction=prediction,
        metrics=metrics,
        accepted_count=accepted_count,
        declined_count=declined_count,
        total_responses=total_responses,
        historical_acceptance_rate=historical_acceptance_rate,
        historical_decline_rate=historical_decline_rate,
    )
