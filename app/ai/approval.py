import json
from datetime import timedelta, timezone
from typing import Any

from flask import current_app

from app import db
from app.ai.models import AIAuditLog, AIPendingAction
from app.models import BloodRequest, User, utcnow
from app.services.request_service import (
    close_blood_request,
    create_blood_request,
    send_contact_request,
)


def log_audit_event(
    user_id: int,
    event_type: str,
    conversation_id: str | None = None,
    action_id: str | None = None,
    action_type: str | None = None,
    details: dict[str, Any] | None = None,
) -> AIAuditLog:
    """Record an immutable audit log entry for AI-triggered operations."""
    entry = AIAuditLog(
        user_id=user_id,
        conversation_id=conversation_id,
        action_id=action_id,
        event_type=event_type,
        action_type=action_type,
        details_json=json.dumps(details) if details else None,
    )
    db.session.add(entry)
    db.session.commit()
    return entry


def _ttl_minutes() -> int:
    if current_app:
        return int(current_app.config.get("AI_APPROVAL_TTL_MINUTES", 15))
    return 15


def create_pending_action(
    user_id: int,
    conversation_id: str,
    action_type: str,
    params: dict[str, Any],
    summary: dict[str, Any],
) -> AIPendingAction:
    """Supersede any older pending action in the conversation and create a new pending action."""
    now = utcnow()
    old_pending = AIPendingAction.query.filter_by(
        conversation_id=conversation_id, user_id=user_id, status="pending"
    ).all()
    for old in old_pending:
        old.status = "cancelled"
        old.resolved_at = now

    action = AIPendingAction(
        conversation_id=conversation_id,
        user_id=user_id,
        action_type=action_type,
        params_json=json.dumps(params),
        summary_json=json.dumps(summary),
        status="pending",
        created_at=now,
        expires_at=now + timedelta(minutes=_ttl_minutes()),
    )
    db.session.add(action)
    db.session.commit()

    log_audit_event(
        user_id=user_id,
        event_type="approval_requested",
        conversation_id=conversation_id,
        action_id=action.id,
        action_type=action_type,
        details={"summary": summary},
    )
    return action


def _ensure_utc(dt):
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def validate_pending_action(
    action_id: str, user_id: int, conversation_id: str | None = None
) -> AIPendingAction:
    """Load and strictly validate ownership, conversation binding, status, and expiration."""
    action = db.session.get(AIPendingAction, action_id)
    if action is None:
        raise ValueError("Pending action not found.")

    if action.user_id != user_id:
        log_audit_event(
            user_id=user_id,
            event_type="security_denied",
            conversation_id=conversation_id,
            action_id=action_id,
            action_type=action.action_type,
            details={"reason": "ownership_mismatch"},
        )
        raise PermissionError("You are not authorized to act on this pending action.")

    if conversation_id and action.conversation_id != conversation_id:
        raise PermissionError("Pending action does not belong to this conversation.")

    if action.status != "pending":
        raise ValueError(f"This action has already been {action.status} and cannot be reused.")

    now = utcnow()
    if _ensure_utc(action.expires_at) <= now:
        action.status = "expired"
        action.resolved_at = now
        db.session.commit()
        raise ValueError("This pending approval has expired. Please ask the assistant to prepare it again.")

    return action


def approve_and_execute_action(
    action_id: str,
    acting_user: User,
    conversation_id: str | None = None,
) -> dict[str, Any]:
    """Validate pending action, mark one-time execution, and run the underlying Flask service."""
    action = validate_pending_action(action_id, acting_user.id, conversation_id=conversation_id)
    params = json.loads(action.params_json)

    # One-time execution lock before running side effects
    action.status = "approved"
    action.resolved_at = utcnow()
    db.session.commit()

    log_audit_event(
        user_id=acting_user.id,
        event_type="action_approved",
        conversation_id=action.conversation_id,
        action_id=action.id,
        action_type=action.action_type,
        details={"params": params},
    )

    try:
        result = _execute_validated_action(action.action_type, params, acting_user)
        action.status = "executed"
        action.result_json = json.dumps(result)
        db.session.commit()

        log_audit_event(
            user_id=acting_user.id,
            event_type="action_executed",
            conversation_id=action.conversation_id,
            action_id=action.id,
            action_type=action.action_type,
            details={"result": result},
        )
        return {
            "action_id": action.id,
            "action_type": action.action_type,
            "status": "executed",
            "result": result,
        }
    except Exception as exc:
        db.session.rollback()
        action.status = "failed"
        err_result = {"error": str(exc)}
        action.result_json = json.dumps(err_result)
        db.session.commit()

        log_audit_event(
            user_id=acting_user.id,
            event_type="action_failed",
            conversation_id=action.conversation_id,
            action_id=action.id,
            action_type=action.action_type,
            details={"error": str(exc)},
        )
        raise


def _execute_validated_action(
    action_type: str, params: dict[str, Any], acting_user: User
) -> dict[str, Any]:
    """Dispatch approved action to existing backend services using Flask-Login's acting_user."""
    if action_type == "create_blood_request":
        req = create_blood_request(
            requester=acting_user,
            patient_alias=params["patient_alias"],
            required_blood_group=params["required_blood_group"],
            city=params["city"],
            hospital_name=params.get("hospital_name"),
            units_requested=params.get("units_requested"),
            urgency=params.get("urgency", "Normal"),
            description=params.get("description"),
        )
        return {
            "title": "BLOOD REQUEST CREATED",
            "request_id": req.id,
            "patient_alias": req.patient_alias,
            "required_blood_group": req.required_blood_group,
            "city": req.city,
            "hospital_name": req.hospital_name,
            "units_requested": req.units_requested,
            "urgency": req.urgency,
            "status": req.status,
            "message": f"Blood request #{req.id} created successfully.",
        }

    if action_type == "send_contact_request":
        blood_req = db.session.get(BloodRequest, int(params["request_id"]))
        if blood_req is None:
            raise ValueError("Blood request no longer exists.")
        if blood_req.requester_id != acting_user.id:
            raise PermissionError("You do not own this blood request.")

        donor_ids: list[int] = [int(d) for d in params.get("donor_user_ids", [])]
        succeeded: list[int] = []
        failed: list[dict[str, Any]] = []

        for donor_id in donor_ids:
            try:
                send_contact_request(blood_req, donor_id, acting_user)
                succeeded.append(donor_id)
            except (ValueError, PermissionError) as exc:
                failed.append({"donor_user_id": donor_id, "reason": str(exc)})

        return {
            "title": "CONTACT REQUEST RESULTS",
            "request_id": blood_req.id,
            "successfully_submitted": len(succeeded),
            "failed_count": len(failed),
            "succeeded_donor_ids": succeeded,
            "failures": failed,
            "message": (
                f"Submitted {len(succeeded)} contact request(s)."
                if succeeded
                else "No contact requests were submitted."
            ),
        }

    if action_type == "close_blood_request":
        blood_req = db.session.get(BloodRequest, int(params["request_id"]))
        if blood_req is None:
            raise ValueError("Blood request no longer exists.")
        closed = close_blood_request(blood_req, acting_user)
        cancelled_count = sum(1 for r in closed.responses if r.status == "Cancelled")
        return {
            "title": "BLOOD REQUEST CLOSED",
            "request_id": closed.id,
            "status": closed.status,
            "cancelled_pending_responses": cancelled_count,
            "message": f"Blood request #{closed.id} has been closed.",
        }

    raise ValueError(f"Unsupported action type: {action_type}")


def cancel_pending_action(
    action_id: str,
    acting_user: User,
    conversation_id: str | None = None,
) -> dict[str, Any]:
    """Cancel a pending action without executing any backend side effect."""
    action = validate_pending_action(action_id, acting_user.id, conversation_id=conversation_id)
    action.status = "cancelled"
    action.resolved_at = utcnow()
    db.session.commit()

    log_audit_event(
        user_id=acting_user.id,
        event_type="action_cancelled",
        conversation_id=action.conversation_id,
        action_id=action.id,
        action_type=action.action_type,
        details={"cancelled_by_user": True},
    )
    return {
        "action_id": action.id,
        "action_type": action.action_type,
        "status": "cancelled",
        "message": "Action cancelled. No changes were made.",
    }
