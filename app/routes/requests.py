from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from flask_wtf import FlaskForm
from wtforms import IntegerField, SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, Length, NumberRange, Optional

from app import db
from app.models import (
    BLOOD_GROUPS,
    URGENCY_CHOICES,
    BloodRequest,
    RequestResponse,
)
from app.services.request_service import (
    close_blood_request,
    create_blood_request,
    offer_to_be_contacted,
    respond_to_contact_request,
    send_contact_request,
)

requests_bp = Blueprint("requests", __name__)


class BloodRequestForm(FlaskForm):
    patient_alias = StringField(
        "Requester / Patient Display Name",
        validators=[DataRequired(message="Display name or alias is required."), Length(min=2, max=100)],
    )
    required_blood_group = SelectField(
        "Required Blood Group",
        choices=[(bg, bg) for bg in BLOOD_GROUPS],
        validators=[DataRequired()],
    )
    city = StringField(
        "City",
        validators=[DataRequired(message="City is required."), Length(min=2, max=100)],
    )
    hospital_name = StringField(
        "Hospital Name (Optional)",
        validators=[Optional(), Length(max=150)],
    )
    units_requested = IntegerField(
        "Required Units (Optional)",
        validators=[Optional(), NumberRange(min=1, max=20, message="Enter between 1 and 20 units.")],
    )
    urgency = SelectField(
        "Urgency",
        choices=[(u, u) for u in URGENCY_CHOICES],
        validators=[DataRequired()],
    )
    description = TextAreaField(
        "Short Note (Optional)",
        validators=[Optional(), Length(max=500)],
    )


@requests_bp.route("/requests/new", methods=["GET", "POST"])
@login_required
def create():
    form = BloodRequestForm()
    if request.method == "GET":
        form.patient_alias.data = current_user.full_name
        form.city.data = current_user.city

    if form.validate_on_submit():
        blood_req = create_blood_request(
            requester=current_user,
            patient_alias=form.patient_alias.data,
            required_blood_group=form.required_blood_group.data,
            city=form.city.data,
            hospital_name=form.hospital_name.data,
            units_requested=form.units_requested.data,
            urgency=form.urgency.data,
            description=form.description.data,
        )
        flash("Blood request created! You can now search for potential donors.", "success")
        return redirect(url_for("requests.detail", request_id=blood_req.id))

    return render_template("create_request.html", form=form)


@requests_bp.route("/requests", methods=["GET"])
@login_required
def browse():
    """Show all open / in-progress blood requests to all logged-in users."""
    blood_group = request.args.get("blood_group", "").strip()
    city = request.args.get("city", "").strip()
    urgency = request.args.get("urgency", "").strip()

    query = BloodRequest.query.filter(BloodRequest.status != "Closed")
    if blood_group in BLOOD_GROUPS:
        query = query.filter(BloodRequest.required_blood_group == blood_group)
    if city:
        query = query.filter(BloodRequest.city.ilike(f"%{city}%"))
    if urgency in URGENCY_CHOICES:
        query = query.filter(BloodRequest.urgency == urgency)

    open_requests = query.order_by(BloodRequest.created_at.desc()).all()

    my_responses = {
        r.request_id: r
        for r in RequestResponse.query.filter_by(donor_user_id=current_user.id).all()
    }

    return render_template(
        "browse_requests.html",
        open_requests=open_requests,
        my_responses=my_responses,
        blood_groups=BLOOD_GROUPS,
        urgency_choices=URGENCY_CHOICES,
        filters={"blood_group": blood_group, "city": city, "urgency": urgency},
    )


@requests_bp.route("/requests/<int:request_id>", methods=["GET"])
@login_required
def detail(request_id: int):
    blood_req = db.session.get(BloodRequest, request_id)
    if blood_req is None:
        abort(404)

    is_owner = blood_req.requester_id == current_user.id
    my_response = RequestResponse.query.filter_by(
        request_id=blood_req.id, donor_user_id=current_user.id
    ).first()

    # Closed requests remain private to the owner and participating donors
    if blood_req.status == "Closed" and not (is_owner or my_response is not None):
        abort(403)

    responses = []
    if is_owner:
        responses = (
            RequestResponse.query.filter_by(request_id=blood_req.id)
            .order_by(RequestResponse.created_at.desc())
            .all()
        )

    return render_template(
        "requester_dashboard.html",
        blood_req=blood_req,
        responses=responses,
        is_owner=is_owner,
        my_response=my_response,
    )


@requests_bp.route("/requests/<int:request_id>/offer", methods=["POST"])
@login_required
def offer(request_id: int):
    blood_req = db.session.get(BloodRequest, request_id)
    if blood_req is None:
        abort(404)
    note = request.form.get("response_note")
    try:
        offer_to_be_contacted(blood_req, current_user, response_note=note)
        flash(
            "You offered to be contacted for this request. The requester can now see your willingness to be contacted.",
            "success",
        )
    except ValueError as exc:
        flash(str(exc), "warning")
    return redirect(url_for("requests.detail", request_id=blood_req.id))


@requests_bp.route("/requests/<int:request_id>/close", methods=["POST"])
@login_required
def close(request_id: int):
    blood_req = db.session.get(BloodRequest, request_id)
    if blood_req is None:
        abort(404)
    try:
        close_blood_request(blood_req, current_user)
        flash("Blood request closed.", "info")
    except PermissionError as exc:
        flash(str(exc), "danger")
        abort(403)
    return redirect(url_for("requests.detail", request_id=blood_req.id))


@requests_bp.route("/requests/<int:request_id>/contact", methods=["POST"])
@login_required
def send_contact_request_route(request_id: int):
    # Support selecting a different open request from the donor search dropdown
    override_id = request.form.get("selected_request_id", type=int)
    target_request_id = override_id or request_id

    blood_req = db.session.get(BloodRequest, target_request_id)
    if blood_req is None:
        abort(404)

    donor_user_id = request.form.get("donor_user_id", type=int)
    if not donor_user_id:
        flash("Missing donor selection.", "danger")
        return redirect(url_for("donors.search"))

    try:
        send_contact_request(blood_req, donor_user_id, current_user)
        flash("Contact request sent to donor.", "success")
    except PermissionError:
        abort(403)
    except ValueError as exc:
        flash(str(exc), "warning")

    return redirect(url_for("requests.detail", request_id=blood_req.id))


# Keep endpoint alias expected by donor_search.html
requests_bp.add_url_rule(
    "/requests/<int:request_id>/contact",
    endpoint="send_contact_request",
    view_func=send_contact_request_route,
    methods=["POST"],
)


@requests_bp.route("/donor/responses", methods=["GET"])
@login_required
def donor_responses():
    incoming = (
        RequestResponse.query.filter_by(donor_user_id=current_user.id)
        .order_by(RequestResponse.created_at.desc())
        .all()
    )
    return render_template("donor_dashboard.html", incoming=incoming)


@requests_bp.route("/responses/<int:response_id>/accept", methods=["POST"])
@login_required
def accept_response(response_id: int):
    resp_record = db.session.get(RequestResponse, response_id)
    if resp_record is None:
        abort(404)
    note = request.form.get("response_note")
    try:
        respond_to_contact_request(resp_record, current_user, accept=True, response_note=note)
        flash("You accepted the contact request. The requester can now see your willingness to be contacted.", "success")
    except PermissionError:
        abort(403)
    except ValueError as exc:
        flash(str(exc), "warning")
    return redirect(url_for("requests.donor_responses"))


@requests_bp.route("/responses/<int:response_id>/decline", methods=["POST"])
@login_required
def decline_response(response_id: int):
    resp_record = db.session.get(RequestResponse, response_id)
    if resp_record is None:
        abort(404)
    note = request.form.get("response_note")
    try:
        respond_to_contact_request(resp_record, current_user, accept=False, response_note=note)
        flash("You declined the contact request.", "info")
    except PermissionError:
        abort(403)
    except ValueError as exc:
        flash(str(exc), "warning")
    return redirect(url_for("requests.donor_responses"))
