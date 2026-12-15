import json
from typing import Any

from langchain_core.messages import AIMessage as LCAIMessage
from langchain_core.messages import HumanMessage

from app import db
from app.ai.models import AIConversation, AIMessage, AIPendingAction
from app.models import utcnow


def get_or_create_conversation(user_id: int, conversation_id: str | None = None) -> AIConversation:
    """Fetch a user-owned conversation or create a new one.

    Raises PermissionError if conversation_id exists but belongs to a different user.
    """
    if conversation_id:
        conv = db.session.get(AIConversation, conversation_id)
        if conv is not None:
            if conv.user_id != user_id:
                raise PermissionError("You do not have access to this conversation.")
            return conv

    conv = AIConversation(user_id=user_id, title="BloodConnect AI Chat")
    db.session.add(conv)
    db.session.commit()
    return conv


def get_user_conversation(user_id: int, conversation_id: str) -> AIConversation | None:
    """Return a conversation only if it belongs to user_id."""
    conv = db.session.get(AIConversation, conversation_id)
    if conv is None:
        return None
    if conv.user_id != user_id:
        raise PermissionError("You do not have access to this conversation.")
    return conv


def list_user_conversations(user_id: int, limit: int = 20) -> list[AIConversation]:
    """List recent conversations owned by user_id."""
    return (
        AIConversation.query.filter_by(user_id=user_id)
        .order_by(AIConversation.updated_at.desc())
        .limit(limit)
        .all()
    )


def save_message(
    conversation: AIConversation,
    role: str,
    content: str,
    metadata: dict[str, Any] | None = None,
) -> AIMessage:
    """Persist a message in the conversation and update conversation timestamp."""
    msg = AIMessage(
        conversation_id=conversation.id,
        role=role,
        content=content,
        metadata_json=json.dumps(metadata) if metadata else None,
    )
    conversation.updated_at = utcnow()
    if role == "user" and conversation.title == "BloodConnect AI Chat" and content.strip():
        conversation.title = content.strip()[:80]
    db.session.add(msg)
    db.session.commit()
    return msg


def load_langchain_history(conversation_id: str, limit: int = 30) -> list[Any]:
    """Load persisted conversation messages as LangChain HumanMessage / AIMessage objects."""
    rows = (
        AIMessage.query.filter_by(conversation_id=conversation_id)
        .order_by(AIMessage.id.desc())
        .limit(limit)
        .all()
    )
    rows.reverse()
    history: list[Any] = []
    for row in rows:
        if row.role == "user":
            history.append(HumanMessage(content=row.content))
        elif row.role == "assistant":
            history.append(LCAIMessage(content=row.content))
    return history


def get_active_pending_action(conversation_id: str, user_id: int) -> AIPendingAction | None:
    """Return the latest non-expired pending action in this conversation for user_id."""
    now = utcnow()
    pending = (
        AIPendingAction.query.filter_by(
            conversation_id=conversation_id, user_id=user_id, status="pending"
        )
        .order_by(AIPendingAction.created_at.desc())
        .first()
    )
    if pending is None:
        return None
    expires_at = pending.expires_at
    if expires_at.tzinfo is None:
        from datetime import timezone
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        pending.status = "expired"
        pending.resolved_at = now
        db.session.commit()
        return None
    return pending


def serialize_conversation_messages(conversation: AIConversation) -> list[dict[str, Any]]:
    """Serialize messages for JSON API responses."""
    out = []
    for msg in conversation.messages:
        meta = None
        if msg.metadata_json:
            try:
                meta = json.loads(msg.metadata_json)
            except json.JSONDecodeError:
                meta = None
        out.append(
            {
                "id": msg.id,
                "role": msg.role,
                "content": msg.content,
                "metadata": meta,
                "created_at": msg.created_at.isoformat() if msg.created_at else None,
            }
        )
    return out
