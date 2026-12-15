import json
from typing import Any, Optional

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from app import db
from app.ai.approval import create_pending_action, log_audit_event
from app.models import (
    AVAILABILITY_CHOICES,
    BLOOD_GROUPS,
    URGENCY_CHOICES,
    BloodRequest,
    DonorProfile,
    RequestResponse,
    User,
)
from app.services.donor_service import search_opted_in_donors


# --- Pydantic argument schemas ---


class SearchDonorsInput(BaseModel):
    blood_group: Optional[str] = Field(
        default=None, description="Blood group filter: one of A+, A-, B+, B-, AB+, AB-, O+, O-"
    )
    city: Optional[str] = Field(default=None, description="City name to filter donors")
    availability: Optional[str] = Field(
        default=None, description="Optional availability: Available, Unavailable, or Unspecified"
    )


class CreateBloodRequestInput(BaseModel):
    patient_alias: str = Field(description="Patient or requester display name / alias")
    required_blood_group: str = Field(description="Required blood group (A+, A-, B+, B-, AB+, AB-, O+, O-)")
    city: str = Field(description="City where blood is needed")
    hospital_name: Optional[str] = Field(default=None, description="Optional hospital name")
    units_requested: Optional[int] = Field(default=None, description="Optional number of units (1-20)")
    urgency: str = Field(default="Normal", description="Urgency level: Normal or Urgent")
    description: Optional[str] = Field(default=None, description="Optional short note")


class SendContactRequestInput(BaseModel):
    request_id: int = Field(description="ID of the logged-in user's open blood request")
    donor_user_ids: list[int] = Field(description="List of opted-in donor user IDs to contact")


class GetRequestStatusInput(BaseModel):
    request_id: Optional[int] = Field(default=None, description="Optional specific blood request ID")


class GetOpenRequestsInput(BaseModel):
    blood_group: Optional[str] = Field(default=None, description="Optional blood group filter")
    city: Optional[str] = Field(default=None, description="Optional city filter")
    urgency: Optional[str] = Field(default=None, description="Optional urgency filter: Normal or Urgent")


class GetDonorResponsesInput(BaseModel):
    request_id: Optional[int] = Field(default=None, description="Optional specific blood request ID")


class CloseBloodRequestInput(BaseModel):
    request_id: int = Field(description="ID of the blood request to close")


class GetPlatformGuidelinesInput(BaseModel):
    topic: Optional[str] = Field(
        default=None,
        description="Optional topic: registration, requests, contact, privacy, points, badges, ml_demo",
    )


# --- Tool factory bound to authenticated user & conversation ---


def build_tools_for_user(user: User, conversation_id: str) -> list[StructuredTool]:
    """Build the 8 controlled backend tools bound to the authenticated Flask-Login user."""

    def search_donors(
        blood_group: str | None = None,
        city: str | None = None,
        availability: str | None = None,
    ) -> str:
        bg = blood_group.strip().upper() if blood_group and blood_group.strip() else None
        if bg and bg not in BLOOD_GROUPS:
            return json.dumps({"error": f"Invalid blood group '{blood_group}'. Must be one of {BLOOD_GROUPS}."})

        avail = availability.strip().capitalize() if availability and availability.strip() else None
        if avail and avail not in AVAILABILITY_CHOICES:
            return json.dumps(
                {"error": f"Invalid availability '{availability}'. Must be one of {AVAILABILITY_CHOICES}."}
            )

        donors = search_opted_in_donors(
            blood_group=bg,
            city=city,
            availability=avail,
            exclude_user_id=user.id,
        )
        results = [
            {
                "donor_user_id": d.user_id,
                "display_name": d.user.full_name,
                "blood_group": d.blood_group,
                "city": d.city,
                "locality": d.locality or "Not specified",
                "availability": d.availability,
            }
            for d in donors
        ]
        log_audit_event(
            user_id=user.id,
            event_type="tool_call",
            conversation_id=conversation_id,
            action_type="search_donors",
            details={"blood_group": bg, "city": city, "availability": avail, "count": len(results)},
        )
        return json.dumps({"count": len(results), "donors": results})

    def create_blood_request_tool(
        patient_alias: str,
        required_blood_group: str,
        city: str,
        hospital_name: str | None = None,
        units_requested: int | None = None,
        urgency: str = "Normal",
        description: str | None = None,
    ) -> str:
        bg = required_blood_group.strip().upper()
        if bg not in BLOOD_GROUPS:
            return json.dumps({"error": f"Invalid blood group '{required_blood_group}'. Must be one of {BLOOD_GROUPS}."})

        urg = urgency.strip().capitalize() if urgency else "Normal"
        if urg not in URGENCY_CHOICES:
            return json.dumps({"error": f"Invalid urgency '{urgency}'. Must be one of {URGENCY_CHOICES}."})

        clean_city = city.strip() if city else ""
        if len(clean_city) < 2:
            return json.dumps({"error": "City is required and must be at least 2 characters."})

        clean_alias = (patient_alias or "").strip() or user.full_name
        if units_requested is not None and (units_requested < 1 or units_requested > 20):
            return json.dumps({"error": "units_requested must be between 1 and 20."})

        params = {
            "patient_alias": clean_alias,
            "required_blood_group": bg,
            "city": clean_city,
            "hospital_name": hospital_name.strip() if hospital_name and hospital_name.strip() else None,
            "units_requested": units_requested,
            "urgency": urg,
            "description": description.strip() if description and description.strip() else None,
        }
        summary = {
            "title": "CONFIRM BLOOD REQUEST CREATION",
            "action_label": "Approve and Create Request",
            "fields": [
                {"label": "Patient / Alias", "value": params["patient_alias"]},
                {"label": "Blood Group", "value": params["required_blood_group"]},
                {"label": "City", "value": params["city"]},
                {"label": "Hospital", "value": params["hospital_name"] or "Not specified"},
                {"label": "Units", "value": str(params["units_requested"] or "Not specified")},
                {"label": "Urgency", "value": params["urgency"]},
            ],
        }
        pending = create_pending_action(
            user_id=user.id,
            conversation_id=conversation_id,
            action_type="create_blood_request",
            params=params,
            summary=summary,
        )
        return json.dumps(
            {
                "approval_required": True,
                "action_id": pending.id,
                "action_type": "create_blood_request",
                "summary": summary,
                "message": "Blood request prepared. Waiting for explicit user approval via the Approve button.",
            }
        )

    def send_contact_request_tool(request_id: int, donor_user_ids: list[int]) -> str:
        blood_req = db.session.get(BloodRequest, int(request_id))
        if blood_req is None:
            return json.dumps({"error": f"Blood request #{request_id} was not found."})

        if blood_req.requester_id != user.id:
            log_audit_event(
                user_id=user.id,
                event_type="security_denied",
                conversation_id=conversation_id,
                action_type="send_contact_request",
                details={"request_id": request_id, "reason": "not_owner"},
            )
            return json.dumps({"error": "You can only send contact requests for your own blood requests."})

        if blood_req.status == "Closed":
            return json.dumps({"error": f"Blood request #{request_id} is closed and cannot send contact requests."})

        unique_ids = []
        seen = set()
        for did in donor_user_ids:
            try:
                int_id = int(did)
            except (TypeError, ValueError):
                continue
            if int_id not in seen:
                seen.add(int_id)
                unique_ids.append(int_id)

        eligible_ids: list[int] = []
        eligible_donors: list[dict[str, Any]] = []
        skipped: list[dict[str, Any]] = []

        for did in unique_ids:
            if did == user.id:
                skipped.append({"donor_user_id": did, "reason": "Cannot contact yourself."})
                continue
            profile = DonorProfile.query.filter_by(user_id=did, is_searchable=True).first()
            if profile is None:
                skipped.append({"donor_user_id": did, "reason": "Donor is not opted in to the directory."})
                continue
            existing = RequestResponse.query.filter_by(
                request_id=blood_req.id, donor_user_id=did
            ).first()
            if existing is not None:
                skipped.append(
                    {"donor_user_id": did, "reason": f"Already contacted (status: {existing.status})."}
                )
                continue
            eligible_ids.append(did)
            eligible_donors.append(
                {
                    "donor_user_id": did,
                    "display_name": profile.user.full_name,
                    "blood_group": profile.blood_group,
                    "city": profile.city,
                    "availability": profile.availability,
                }
            )

        if not eligible_ids:
            return json.dumps(
                {
                    "error": "No eligible opted-in donors to contact.",
                    "skipped": skipped,
                }
            )

        params = {
            "request_id": blood_req.id,
            "donor_user_ids": eligible_ids,
        }
        summary = {
            "title": "REQUEST CONFIRMATION",
            "action_label": "Approve and Send Requests",
            "fields": [
                {"label": "Blood Request", "value": f"#{blood_req.id} ({blood_req.required_blood_group})"},
                {"label": "City", "value": blood_req.city},
                {"label": "Urgency", "value": blood_req.urgency},
                {"label": "Units", "value": str(blood_req.units_requested or "Not specified")},
                {"label": "Potential Donors Selected", "value": str(len(eligible_ids))},
            ],
            "donors": eligible_donors,
            "skipped": skipped,
        }
        pending = create_pending_action(
            user_id=user.id,
            conversation_id=conversation_id,
            action_type="send_contact_request",
            params=params,
            summary=summary,
        )
        return json.dumps(
            {
                "approval_required": True,
                "action_id": pending.id,
                "action_type": "send_contact_request",
                "summary": summary,
                "message": "Contact requests prepared. Waiting for explicit user approval via the Approve button.",
            }
        )

    def get_request_status(request_id: int | None = None) -> str:
        if request_id is not None:
            req = db.session.get(BloodRequest, int(request_id))
            if req is None:
                return json.dumps({"error": f"Blood request #{request_id} not found."})
            if req.requester_id != user.id:
                log_audit_event(
                    user_id=user.id,
                    event_type="security_denied",
                    conversation_id=conversation_id,
                    action_type="get_request_status",
                    details={"request_id": request_id, "reason": "not_owner"},
                )
                return json.dumps({"error": "You can only check the status of your own blood requests."})
            requests_list = [req]
        else:
            requests_list = (
                BloodRequest.query.filter_by(requester_id=user.id)
                .order_by(BloodRequest.created_at.desc())
                .all()
            )

        out = []
        for r in requests_list:
            pending_c = sum(1 for resp in r.responses if resp.status == "Pending")
            accepted_c = sum(1 for resp in r.responses if resp.status == "Accepted")
            declined_c = sum(1 for resp in r.responses if resp.status == "Declined")
            out.append(
                {
                    "request_id": r.id,
                    "patient_alias": r.patient_alias,
                    "blood_group": r.required_blood_group,
                    "city": r.city,
                    "urgency": r.urgency,
                    "status": r.status,
                    "pending_responses": pending_c,
                    "accepted_responses": accepted_c,
                    "declined_responses": declined_c,
                }
            )
        return json.dumps({"count": len(out), "requests": out})

    def get_open_requests(
        blood_group: str | None = None,
        city: str | None = None,
        urgency: str | None = None,
    ) -> str:
        query = BloodRequest.query.filter(BloodRequest.status != "Closed")
        if blood_group and blood_group.strip():
            bg = blood_group.strip().upper()
            if bg not in BLOOD_GROUPS:
                return json.dumps({"error": f"Invalid blood group '{blood_group}'."})
            query = query.filter(BloodRequest.required_blood_group == bg)
        if city and city.strip():
            query = query.filter(BloodRequest.city.ilike(f"%{city.strip()}%"))
        if urgency and urgency.strip():
            urg = urgency.strip().capitalize()
            if urg not in URGENCY_CHOICES:
                return json.dumps({"error": f"Invalid urgency '{urgency}'."})
            query = query.filter(BloodRequest.urgency == urg)

        reqs = query.order_by(BloodRequest.created_at.desc()).limit(25).all()
        out = [
            {
                "request_id": r.id,
                "patient_alias": r.patient_alias,
                "required_blood_group": r.required_blood_group,
                "city": r.city,
                "hospital_name": r.hospital_name or "Not specified",
                "units_requested": r.units_requested,
                "urgency": r.urgency,
                "status": r.status,
                "is_mine": r.requester_id == user.id,
            }
            for r in reqs
        ]
        return json.dumps({"count": len(out), "open_requests": out})

    def get_donor_responses(request_id: int | None = None) -> str:
        query = BloodRequest.query.filter_by(requester_id=user.id)
        if request_id is not None:
            req = db.session.get(BloodRequest, int(request_id))
            if req is None:
                return json.dumps({"error": f"Blood request #{request_id} not found."})
            if req.requester_id != user.id:
                log_audit_event(
                    user_id=user.id,
                    event_type="security_denied",
                    conversation_id=conversation_id,
                    action_type="get_donor_responses",
                    details={"request_id": request_id, "reason": "not_owner"},
                )
                return json.dumps({"error": "You can only view donor responses for your own requests."})
            reqs = [req]
        else:
            reqs = query.order_by(BloodRequest.created_at.desc()).all()

        total_accepted = 0
        total_pending = 0
        total_declined = 0
        request_summaries = []

        for r in reqs:
            acc = [resp for resp in r.responses if resp.status == "Accepted"]
            pend = [resp for resp in r.responses if resp.status == "Pending"]
            dec = [resp for resp in r.responses if resp.status == "Declined"]
            total_accepted += len(acc)
            total_pending += len(pend)
            total_declined += len(dec)

            details = []
            for resp in r.responses:
                item: dict[str, Any] = {
                    "donor_name": resp.donor_user.full_name,
                    "status": resp.status,
                    "response_note": resp.response_note,
                }
                # Match existing platform rule: only reveal note/willingness, never email unless accepted
                if resp.status == "Accepted":
                    item["donor_email"] = resp.donor_user.email
                details.append(item)

            request_summaries.append(
                {
                    "request_id": r.id,
                    "blood_group": r.required_blood_group,
                    "city": r.city,
                    "status": r.status,
                    "accepted_count": len(acc),
                    "pending_count": len(pend),
                    "declined_count": len(dec),
                    "responses": details,
                }
            )

        return json.dumps(
            {
                "accepted_count": total_accepted,
                "pending_count": total_pending,
                "declined_count": total_declined,
                "requests": request_summaries,
            }
        )

    def close_blood_request_tool(request_id: int) -> str:
        blood_req = db.session.get(BloodRequest, int(request_id))
        if blood_req is None:
            return json.dumps({"error": f"Blood request #{request_id} was not found."})

        if blood_req.requester_id != user.id:
            log_audit_event(
                user_id=user.id,
                event_type="security_denied",
                conversation_id=conversation_id,
                action_type="close_blood_request",
                details={"request_id": request_id, "reason": "not_owner"},
            )
            return json.dumps({"error": "Permission denied: you can only close your own blood requests."})

        if blood_req.status == "Closed":
            return json.dumps({"error": f"Blood request #{request_id} is already closed."})

        pending_count = sum(1 for r in blood_req.responses if r.status == "Pending")
        params = {"request_id": blood_req.id}
        summary = {
            "title": "CONFIRM CLOSING BLOOD REQUEST",
            "action_label": "Approve and Close Request",
            "fields": [
                {"label": "Request ID", "value": f"#{blood_req.id}"},
                {"label": "Patient / Alias", "value": blood_req.patient_alias},
                {"label": "Blood Group", "value": blood_req.required_blood_group},
                {"label": "City", "value": blood_req.city},
                {"label": "Current Status", "value": blood_req.status},
                {
                    "label": "Pending Responses to Cancel",
                    "value": f"{pending_count} pending response(s) will be cancelled",
                },
            ],
            "warning": "Closing this request will mark it as Closed and cancel all pending donor contact requests.",
        }
        pending = create_pending_action(
            user_id=user.id,
            conversation_id=conversation_id,
            action_type="close_blood_request",
            params=params,
            summary=summary,
        )
        return json.dumps(
            {
                "approval_required": True,
                "action_id": pending.id,
                "action_type": "close_blood_request",
                "summary": summary,
                "message": "Close request prepared. Waiting for explicit user approval via the Approve button.",
            }
        )

    def get_platform_guidelines(topic: str | None = None) -> str:
        guidelines = {
            "overview": (
                "BloodConnect is a non-commercial, consent-based voluntary blood-donor contact directory. "
                "It is not an emergency medical service and does not verify medical eligibility, blood compatibility, or guarantee donations."
            ),
            "registration": (
                "Users register at /register with consent timestamping and can create an optional donor profile at /donor/profile "
                "with blood group (A+, A-, B+, B-, AB+, AB-, O+, O-), city, optional locality, stated availability (Available, Unavailable, Unspecified), "
                "and an explicit is_searchable opt-in checkbox."
            ),
            "privacy": (
                "Only opted-in donors (is_searchable=True) appear in donor searches. Private email addresses and street addresses are never exposed in search results. "
                "A requester's email is revealed to a donor only after the donor accepts a contact request or offers to be contacted."
            ),
            "requests": (
                "Logged-in users can create blood requests (/requests/new), browse open/in-progress requests (/requests), "
                "send contact requests to opted-in donors, and close their own requests (/requests/<id>/close), which cancels any pending contact requests."
            ),
            "contact": (
                "Requesters send contact requests to opted-in donors (duplicates are prevented). Donors review incoming requests at /donor/responses "
                "and can Accept or Decline. Accepting marks the request as In Progress and indicates willingness to be contacted, not a confirmed medical donation."
            ),
            "points": (
                "Non-monetary community participation points: +10 points once for completing a voluntary donor profile, "
                "+15 points for accepting a contact request or offering to be contacted, and +5 points for declining a request."
            ),
            "badges": (
                "Badges earned at /community and /dashboard: 'Volunteer Profile Registered' (has donor profile), "
                "'Community Responder' (responded to at least 1 contact request), and 'Active Helper' (30+ community points)."
            ),
            "ml_demo": (
                "The Decision Tree Classifier at /ml-demo is an academic demonstration using synthetic training data. "
                "It does not affect donor search results or medical decisions."
            ),
        }
        if topic and topic.strip().lower() in guidelines:
            key = topic.strip().lower()
            return json.dumps({"topic": key, "guideline": guidelines[key]})
        return json.dumps({"guidelines": guidelines})

    return [
        StructuredTool.from_function(
            func=search_donors,
            name="search_donors",
            description="Search opted-in voluntary donors by blood_group, city, and optional availability. Excludes current user and hides private emails.",
            args_schema=SearchDonorsInput,
        ),
        StructuredTool.from_function(
            func=create_blood_request_tool,
            name="create_blood_request",
            description="Prepare a new blood request for explicit human approval before saving to the database.",
            args_schema=CreateBloodRequestInput,
        ),
        StructuredTool.from_function(
            func=send_contact_request_tool,
            name="send_contact_request",
            description="Prepare contact requests from the user's open blood request to opted-in donors for explicit human approval.",
            args_schema=SendContactRequestInput,
        ),
        StructuredTool.from_function(
            func=get_request_status,
            name="get_request_status",
            description="Check the logged-in user's blood request status and pending/accepted/declined response counts.",
            args_schema=GetRequestStatusInput,
        ),
        StructuredTool.from_function(
            func=get_open_requests,
            name="get_open_requests",
            description="Find open or in-progress blood requests on the platform, optionally filtered by blood_group, city, or urgency.",
            args_schema=GetOpenRequestsInput,
        ),
        StructuredTool.from_function(
            func=get_donor_responses,
            name="get_donor_responses",
            description="Show donor response statistics (accepted, pending, declined) for the logged-in user's blood requests.",
            args_schema=GetDonorResponsesInput,
        ),
        StructuredTool.from_function(
            func=close_blood_request_tool,
            name="close_blood_request",
            description="Prepare closing one of the logged-in user's blood requests (cancels pending responses) for explicit human approval.",
            args_schema=CloseBloodRequestInput,
        ),
        StructuredTool.from_function(
            func=get_platform_guidelines,
            name="get_platform_guidelines",
            description="Answer questions about BloodConnect registration, privacy/consent, blood requests, contact process, community points, badges, and ML demo.",
            args_schema=GetPlatformGuidelinesInput,
        ),
    ]
