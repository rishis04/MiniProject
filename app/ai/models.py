import uuid

from app import db
from app.models import PKType, utcnow


class AIConversation(db.Model):
    """Persisted AI chat conversation scoped to a single authenticated user."""

    __tablename__ = "ai_conversations"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(PKType, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = db.Column(db.String(120), nullable=False, default="New Conversation")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    messages = db.relationship(
        "AIMessage",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="AIMessage.id.asc()",
    )


class AIMessage(db.Model):
    """Individual message in an AI conversation."""

    __tablename__ = "ai_messages"

    id = db.Column(PKType, primary_key=True, autoincrement=True)
    conversation_id = db.Column(
        db.String(36), db.ForeignKey("ai_conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role = db.Column(db.String(20), nullable=False)  # user | assistant
    content = db.Column(db.Text, nullable=False)
    metadata_json = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    conversation = db.relationship("AIConversation", back_populates="messages")


class AIPendingAction(db.Model):
    """Server-enforced pending action awaiting explicit human approval."""

    __tablename__ = "ai_pending_actions"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    conversation_id = db.Column(
        db.String(36), db.ForeignKey("ai_conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id = db.Column(PKType, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    action_type = db.Column(db.String(50), nullable=False)
    params_json = db.Column(db.Text, nullable=False)
    summary_json = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), nullable=False, default="pending")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False)
    resolved_at = db.Column(db.DateTime(timezone=True), nullable=True)
    result_json = db.Column(db.Text, nullable=True)


class AIAuditLog(db.Model):
    """Audit trail for AI tool calls, approval requests, approvals, cancellations, and executions."""

    __tablename__ = "ai_audit_logs"

    id = db.Column(PKType, primary_key=True, autoincrement=True)
    user_id = db.Column(PKType, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    conversation_id = db.Column(db.String(36), nullable=True, index=True)
    action_id = db.Column(db.String(36), nullable=True, index=True)
    event_type = db.Column(db.String(50), nullable=False)
    action_type = db.Column(db.String(50), nullable=True)
    details_json = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
