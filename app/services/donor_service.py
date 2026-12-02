from datetime import datetime, timezone

from app import db
from app.models import (
    AVAILABILITY_CHOICES,
    BLOOD_GROUPS,
    CommunityActivity,
    DonorProfile,
    User,
)


def upsert_donor_profile(
    user: User,
    blood_group: str,
    city: str,
    locality: str | None,
    availability: str,
    is_searchable: bool,
) -> tuple[DonorProfile, bool]:
    """Create or update a user's donor profile. Returns (profile, created_new)."""
    if blood_group not in BLOOD_GROUPS:
        raise ValueError("Invalid blood group.")
    if availability not in AVAILABILITY_CHOICES:
        raise ValueError("Invalid availability option.")

    profile = DonorProfile.query.filter_by(user_id=user.id).first()
    created_new = profile is None

    if created_new:
        profile = DonorProfile(user_id=user.id)
        db.session.add(profile)

    profile.blood_group = blood_group
    profile.city = city.strip()
    profile.locality = locality.strip() if locality and locality.strip() else None
    profile.availability = availability
    profile.is_searchable = bool(is_searchable)
    profile.updated_at = datetime.now(timezone.utc)

    # Award non-monetary community activity once for completing a donor profile
    if created_new:
        existing_award = CommunityActivity.query.filter_by(
            user_id=user.id, activity_type="Profile completed"
        ).first()
        if not existing_award:
            db.session.add(
                CommunityActivity(
                    user_id=user.id,
                    activity_type="Profile completed",
                    description="Completed voluntary donor profile",
                    points=10,
                )
            )

    db.session.commit()
    return profile, created_new


def search_opted_in_donors(
    blood_group: str | None = None,
    city: str | None = None,
    availability: str | None = None,
    exclude_user_id: int | None = None,
) -> list[DonorProfile]:
    """Return opted-in donor profiles matching the given directory filters."""
    query = DonorProfile.query.join(User).filter(DonorProfile.is_searchable.is_(True))

    if blood_group and blood_group in BLOOD_GROUPS:
        query = query.filter(DonorProfile.blood_group == blood_group)

    if city and city.strip():
        query = query.filter(DonorProfile.city.ilike(f"%{city.strip()}%"))

    if availability and availability in AVAILABILITY_CHOICES:
        query = query.filter(DonorProfile.availability == availability)

    if exclude_user_id is not None:
        query = query.filter(DonorProfile.user_id != exclude_user_id)

    return query.order_by(DonorProfile.updated_at.desc()).all()
