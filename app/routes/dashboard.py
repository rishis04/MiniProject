from flask import Blueprint, render_template
from flask_login import current_user, login_required

from app.models import BloodRequest, CommunityActivity, RequestResponse

dashboard_bp = Blueprint("dashboard", __name__)


def compute_badges(total_points: int, has_profile: bool, responded_count: int) -> list[dict]:
    """Compute non-monetary community participation badges."""
    badges = []
    if has_profile:
        badges.append(
            {
                "name": "Volunteer Profile Registered",
                "desc": "Completed a voluntary donor profile.",
                "tone": "info",
            }
        )
    if responded_count >= 1:
        badges.append(
            {
                "name": "Community Responder",
                "desc": "Responded to at least one contact request.",
                "tone": "success",
            }
        )
    if total_points >= 30:
        badges.append(
            {
                "name": "Active Helper",
                "desc": "Reached 30+ non-monetary community participation points.",
                "tone": "warning",
            }
        )
    return badges


@dashboard_bp.route("/dashboard")
@login_required
def index():
    """Main user dashboard showing requester tracking and donor activity."""
    my_requests = (
        BloodRequest.query.filter_by(requester_id=current_user.id)
        .order_by(BloodRequest.created_at.desc())
        .all()
    )
    open_requests = [r for r in my_requests if r.status != "Closed"]
    closed_requests = [r for r in my_requests if r.status == "Closed"]

    incoming_requests = (
        RequestResponse.query.filter_by(donor_user_id=current_user.id)
        .order_by(RequestResponse.created_at.desc())
        .all()
    )
    pending_incoming = [r for r in incoming_requests if r.status == "Pending"]

    activities = (
        CommunityActivity.query.filter_by(user_id=current_user.id)
        .order_by(CommunityActivity.created_at.desc())
        .all()
    )
    total_points = sum(a.points for a in activities)
    responded_count = sum(1 for r in incoming_requests if r.status in ("Accepted", "Declined"))
    badges = compute_badges(
        total_points=total_points,
        has_profile=current_user.donor_profile is not None,
        responded_count=responded_count,
    )

    return render_template(
        "dashboard.html",
        open_requests=open_requests,
        closed_requests=closed_requests,
        incoming_requests=incoming_requests,
        pending_incoming_count=len(pending_incoming),
        total_points=total_points,
        badges=badges,
    )


@dashboard_bp.route("/community")
@login_required
def community():
    """Non-monetary community recognition and activity history."""
    activities = (
        CommunityActivity.query.filter_by(user_id=current_user.id)
        .order_by(CommunityActivity.created_at.desc())
        .all()
    )
    total_points = sum(a.points for a in activities)
    responded_count = RequestResponse.query.filter(
        RequestResponse.donor_user_id == current_user.id,
        RequestResponse.status.in_(("Accepted", "Declined")),
    ).count()
    badges = compute_badges(
        total_points=total_points,
        has_profile=current_user.donor_profile is not None,
        responded_count=responded_count,
    )
    return render_template(
        "community.html",
        activities=activities,
        total_points=total_points,
        badges=badges,
    )
