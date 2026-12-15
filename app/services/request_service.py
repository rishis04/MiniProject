from datetime import datetime, timezone

from app import db
from app.models import (
    BLOOD_GROUPS,
    URGENCY_CHOICES,
    BloodRequest,
    CommunityActivity,
    DonorProfile,
    RequestResponse,
    User,
)


def create_blood_request(
    requester: User,
    patient_alias: str,
    required_blood_group: str,
    city: str,
    hospital_name: str | None = None,
    units_requested: int | None = None,
    urgency: str = "Normal",
    description: str | None = None,
) -> BloodRequest:
    """Create and persist a new blood request."""
    if required_blood_group not in BLOOD_GROUPS:
        raise ValueError("Invalid blood group.")
    if urgency not in URGENCY_CHOICES:
        raise ValueError("Invalid urgency level.")

    req = BloodRequest(
        requester_id=requester.id,
        patient_alias=patient_alias.strip() or requester.full_name,
        required_blood_group=required_blood_group,
        city=city.strip(),
        hospital_name=hospital_name.strip() if hospital_name and hospital_name.strip() else None,
        units_requested=units_requested if units_requested and units_requested > 0 else None,
        urgency=urgency,
        description=description.strip() if description and description.strip() else None,
        status="Open",
    )
    db.session.add(req)
    db.session.commit()
    return req


def close_blood_request(blood_request: BloodRequest, acting_user: User) -> BloodRequest:
    """Close a blood request. Only the request owner may close it."""
    if blood_request.requester_id != acting_user.id:
        raise PermissionError("You do not have permission to close this request.")
    if blood_request.status == "Closed":
        return blood_request

    blood_request.status = "Closed"
    blood_request.closed_at = datetime.now(timezone.utc)

    # Cancel any still-pending contact requests
    for resp in blood_request.responses:
        if resp.status == "Pending":
            resp.status = "Cancelled"

    db.session.commit()
    return blood_request


def send_contact_request(
    blood_request: BloodRequest,
    donor_user_id: int,
    acting_user: User,
) -> RequestResponse:
    """Create a pending contact request from a requester to an opted-in donor."""
    if blood_request.requester_id != acting_user.id:
        raise PermissionError("You can only send contact requests for your own blood request.")
    if blood_request.status == "Closed":
        raise ValueError("Cannot send contact requests for a closed blood request.")
    if donor_user_id == acting_user.id:
        raise ValueError("You cannot send a contact request to yourself.")

    donor_profile = DonorProfile.query.filter_by(
        user_id=donor_user_id, is_searchable=True
    ).first()
    if donor_profile is None:
        raise ValueError("Selected donor is not opted in to the directory.")

    existing = RequestResponse.query.filter_by(
        request_id=blood_request.id, donor_user_id=donor_user_id
    ).first()
    if existing is not None:
        raise ValueError("A contact request has already been sent to this donor for this request.")

    contact_req = RequestResponse(
        request_id=blood_request.id,
        donor_user_id=donor_user_id,
        status="Pending",
    )
    db.session.add(contact_req)
    db.session.commit()
    return contact_req


def respond_to_contact_request(
    response_record: RequestResponse,
    acting_user: User,
    accept: bool,
    response_note: str | None = None,
) -> RequestResponse:
    """Record a donor's Accept or Decline decision on an incoming contact request."""
    if response_record.donor_user_id != acting_user.id:
        raise PermissionError("Only the intended donor can respond to this contact request.")
    if response_record.blood_request.status == "Closed":
        raise ValueError("This blood request has already been closed.")
    if response_record.status in ("Accepted", "Declined", "Cancelled"):
        raise ValueError("This contact request has already been finalized.")

    response_record.status = "Accepted" if accept else "Declined"
    response_record.responded_at = datetime.now(timezone.utc)
    if response_note and response_note.strip():
        response_record.response_note = response_note.strip()[:300]

    if accept and response_record.blood_request.status == "Open":
        response_record.blood_request.status = "In Progress"

    # Award non-monetary community participation points for responding
    db.session.add(
        CommunityActivity(
            user_id=acting_user.id,
            activity_type="Responded to request",
            description=f"Responded ({response_record.status}) to request #{response_record.request_id}",
            points=15 if accept else 5,
        )
    )

    db.session.commit()
    return response_record


def offer_to_be_contacted(
    blood_request: BloodRequest,
    acting_user: User,
    response_note: str | None = None,
) -> RequestResponse:
    """Allow a logged-in user to voluntarily offer to be contacted for an open request."""
    if blood_request.requester_id == acting_user.id:
        raise ValueError("You cannot offer to donate on your own blood request.")
    if blood_request.status == "Closed":
        raise ValueError("This blood request has already been closed.")

    existing = RequestResponse.query.filter_by(
        request_id=blood_request.id, donor_user_id=acting_user.id
    ).first()
    if existing is not None:
        if existing.status == "Pending":
            return respond_to_contact_request(
                existing, acting_user, accept=True, response_note=response_note
            )
        raise ValueError(f"You have already responded to this request ({existing.status}).")

    now = datetime.now(timezone.utc)
    offer = RequestResponse(
        request_id=blood_request.id,
        donor_user_id=acting_user.id,
        status="Accepted",
        response_note=response_note.strip()[:300] if response_note and response_note.strip() else None,
        created_at=now,
        responded_at=now,
    )
    db.session.add(offer)

    if blood_request.status == "Open":
        blood_request.status = "In Progress"

    db.session.add(
        CommunityActivity(
            user_id=acting_user.id,
            activity_type="Responded to request",
            description=f"Offered to be contacted for request #{blood_request.id}",
            points=15,
        )
    )

    db.session.commit()
    return offer
