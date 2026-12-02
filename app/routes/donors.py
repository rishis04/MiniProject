from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from flask_wtf import FlaskForm
from wtforms import BooleanField, SelectField, StringField
from wtforms.validators import DataRequired, Length, Optional

from app.models import AVAILABILITY_CHOICES, BLOOD_GROUPS, BloodRequest, DonorProfile
from app.services.donor_service import search_opted_in_donors, upsert_donor_profile

donors_bp = Blueprint("donors", __name__)


class DonorProfileForm(FlaskForm):
    blood_group = SelectField(
        "Blood Group",
        choices=[(bg, bg) for bg in BLOOD_GROUPS],
        validators=[DataRequired(message="Please select a blood group.")],
    )
    city = StringField(
        "City",
        validators=[DataRequired(message="City is required."), Length(min=2, max=100)],
    )
    locality = StringField(
        "Broad Locality (Optional)",
        validators=[Optional(), Length(max=100)],
    )
    availability = SelectField(
        "Stated Availability",
        choices=[
            ("Available", "Available"),
            ("Unavailable", "Unavailable"),
            ("Unspecified", "Not specified"),
        ],
        validators=[DataRequired()],
    )
    is_searchable = BooleanField(
        "I opt in to appear in donor directory searches (my email and private details will remain hidden)."
    )


@donors_bp.route("/donor/profile", methods=["GET", "POST"])
@login_required
def profile():
    existing = DonorProfile.query.filter_by(user_id=current_user.id).first()
    form = DonorProfileForm(obj=existing)

    if request.method == "GET" and existing is None:
        form.city.data = current_user.city

    if form.validate_on_submit():
        _, created_new = upsert_donor_profile(
            user=current_user,
            blood_group=form.blood_group.data,
            city=form.city.data,
            locality=form.locality.data,
            availability=form.availability.data,
            is_searchable=form.is_searchable.data,
        )
        msg = "Donor profile created!" if created_new else "Donor profile updated!"
        flash(msg, "success")
        return redirect(url_for("donors.profile"))

    return render_template("donor_profile.html", form=form, profile=existing)


@donors_bp.route("/donors/search", methods=["GET"])
@login_required
def search():
    blood_group = request.args.get("blood_group", "").strip()
    city = request.args.get("city", "").strip()
    availability = request.args.get("availability", "").strip()
    request_id = request.args.get("request_id", type=int)

    selected_request = None
    if request_id:
        selected_request = BloodRequest.query.filter_by(
            id=request_id, requester_id=current_user.id
        ).first()

    open_requests = (
        BloodRequest.query.filter_by(requester_id=current_user.id)
        .filter(BloodRequest.status != "Closed")
        .order_by(BloodRequest.created_at.desc())
        .all()
    )

    donors = search_opted_in_donors(
        blood_group=blood_group or None,
        city=city or None,
        availability=availability or None,
        exclude_user_id=current_user.id,
    )

    return render_template(
        "donor_search.html",
        donors=donors,
        blood_groups=BLOOD_GROUPS,
        availability_choices=AVAILABILITY_CHOICES,
        filters={"blood_group": blood_group, "city": city, "availability": availability},
        open_requests=open_requests,
        selected_request=selected_request,
    )
