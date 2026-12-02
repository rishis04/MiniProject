from datetime import datetime, timezone

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app import db, login_manager

# Use BIGINT on PostgreSQL and INTEGER on SQLite so autoincrement works in both.
PKType = db.BigInteger().with_variant(db.Integer, "sqlite")

BLOOD_GROUPS = ("A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-")
AVAILABILITY_CHOICES = ("Available", "Unavailable", "Unspecified")
URGENCY_CHOICES = ("Normal", "Urgent")
REQUEST_STATUS_CHOICES = ("Open", "In Progress", "Closed")
RESPONSE_STATUS_CHOICES = ("Pending", "Accepted", "Declined", "Cancelled")


def utcnow():
    return datetime.now(timezone.utc)


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(PKType, primary_key=True, autoincrement=True)
    full_name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    city = db.Column(db.String(100), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="user")
    consent_at = db.Column(db.DateTime(timezone=True), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    donor_profile = db.relationship(
        "DonorProfile",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    blood_requests = db.relationship(
        "BloodRequest",
        back_populates="requester",
        cascade="all, delete-orphan",
    )
    incoming_responses = db.relationship(
        "RequestResponse",
        back_populates="donor_user",
        cascade="all, delete-orphan",
    )
    community_activities = db.relationship(
        "CommunityActivity",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)


@login_manager.user_loader
def load_user(user_id: str):
    try:
        return db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None


class DonorProfile(db.Model):
    __tablename__ = "donor_profiles"
    __table_args__ = (
        db.Index("ix_donor_search", "blood_group", "city", "is_searchable"),
    )

    id = db.Column(PKType, primary_key=True, autoincrement=True)
    user_id = db.Column(PKType, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    blood_group = db.Column(db.String(3), nullable=False)
    city = db.Column(db.String(100), nullable=False)
    locality = db.Column(db.String(100), nullable=True)
    availability = db.Column(db.String(20), nullable=False, default="Unspecified")
    is_searchable = db.Column(db.Boolean, nullable=False, default=False)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    user = db.relationship("User", back_populates="donor_profile")


class BloodRequest(db.Model):
    __tablename__ = "blood_requests"
    __table_args__ = (
        db.Index("ix_request_status_city", "status", "city"),
    )

    id = db.Column(PKType, primary_key=True, autoincrement=True)
    requester_id = db.Column(PKType, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    patient_alias = db.Column(db.String(100), nullable=False, default="Requester")
    required_blood_group = db.Column(db.String(3), nullable=False)
    city = db.Column(db.String(100), nullable=False)
    hospital_name = db.Column(db.String(150), nullable=True)
    units_requested = db.Column(db.Integer, nullable=True)
    urgency = db.Column(db.String(20), nullable=False, default="Normal")
    description = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(20), nullable=False, default="Open")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    closed_at = db.Column(db.DateTime(timezone=True), nullable=True)

    requester = db.relationship("User", back_populates="blood_requests")
    responses = db.relationship(
        "RequestResponse",
        back_populates="blood_request",
        cascade="all, delete-orphan",
    )


class RequestResponse(db.Model):
    __tablename__ = "request_responses"
    __table_args__ = (
        db.UniqueConstraint("request_id", "donor_user_id", name="uq_request_donor"),
        db.Index("ix_response_donor_status", "donor_user_id", "status"),
    )

    id = db.Column(PKType, primary_key=True, autoincrement=True)
    request_id = db.Column(PKType, db.ForeignKey("blood_requests.id", ondelete="CASCADE"), nullable=False)
    donor_user_id = db.Column(PKType, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="Pending")
    response_note = db.Column(db.String(300), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    responded_at = db.Column(db.DateTime(timezone=True), nullable=True)

    blood_request = db.relationship("BloodRequest", back_populates="responses")
    donor_user = db.relationship("User", back_populates="incoming_responses")


class CommunityActivity(db.Model):
    __tablename__ = "community_activities"

    id = db.Column(PKType, primary_key=True, autoincrement=True)
    user_id = db.Column(PKType, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    activity_type = db.Column(db.String(50), nullable=False)
    description = db.Column(db.String(200), nullable=True)
    points = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    user = db.relationship("User", back_populates="community_activities")
