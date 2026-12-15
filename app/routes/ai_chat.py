import json

from flask import Blueprint, current_app, jsonify, request
from flask_login import current_user, login_required
from sqlalchemy.exc import SQLAlchemyError

from app import db
from app.ai.agent import resume_graph_after_decision, run_chat_turn
from app.ai.approval import approve_and_execute_action, cancel_pending_action
from app.ai.llm import is_ai_configured
from app.ai.memory import (
    get_active_pending_action,
    get_or_create_conversation,
    get_user_conversation,
    list_user_conversations,
    save_message,
    serialize_conversation_messages,
)
from app.ai.models import AIConversation

ai_chat_bp = Blueprint("ai_chat", __name__)


@ai_chat_bp.route("/ai/chat", methods=["POST"])
@login_required
def chat():
    payload = request.get_json(silent=True) or {}
    message = payload.get("message")
    conversation_id = payload.get("conversation_id")

    if not isinstance(message, str) or not message.strip():
        return jsonify({"error": "Message cannot be empty."}), 400
    if len(message) > 2000:
        return jsonify({"error": "Message is too long (maximum 2000 characters)."}), 400
    if conversation_id is not None and not isinstance(conversation_id, str):
        return jsonify({"error": "Invalid conversation_id."}), 400

    try:
        conversation = get_or_create_conversation(current_user.id, conversation_id)
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Database error in /ai/chat while loading conversation.")
        return jsonify({"error": "A database error occurred while loading your conversation."}), 500

    try:
        turn = run_chat_turn(current_user, conversation, message)
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Database error in /ai/chat while saving chat turn.")
        return jsonify({"error": "A database error occurred while saving your message."}), 500

    turn["ai_ready"] = is_ai_configured()
    return jsonify(turn), 200


@ai_chat_bp.route("/ai/approve", methods=["POST"])
@login_required
def approve():
    payload = request.get_json(silent=True) or {}
    action_id = payload.get("action_id")
    conversation_id = payload.get("conversation_id")

    if not isinstance(action_id, str) or not action_id.strip():
        return jsonify({"error": "Missing action_id."}), 400

    try:
        outcome = approve_and_execute_action(
            action_id=action_id.strip(),
            acting_user=current_user,
            conversation_id=conversation_id,
        )
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Database error in /ai/cancel.")
        return jsonify({"error": "A database error occurred while cancelling the action."}), 500
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Database error in /ai/approve.")
        return jsonify({"error": "A database error occurred while executing the approved action."}), 500
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Unexpected error in /ai/approve.")
        return jsonify({"error": "Failed to execute the approved action."}), 500

    conv_id = conversation_id
    if not conv_id:
        # Look up from DB if not sent
        from app.ai.models import AIPendingAction

        act = db.session.get(AIPendingAction, action_id.strip())
        conv_id = act.conversation_id if act else None

    if conv_id:
        conv = db.session.get(AIConversation, conv_id)
        if conv and conv.user_id == current_user.id:
            msg_text = outcome["result"].get("message", "Approved action executed.")
            save_message(
                conv,
                "assistant",
                msg_text,
                metadata={"action_result": outcome["result"]},
            )
            resume_graph_after_decision(current_user.id, conv.id, True, msg_text)

    return jsonify(outcome), 200


@ai_chat_bp.route("/ai/cancel", methods=["POST"])
@login_required
def cancel():
    payload = request.get_json(silent=True) or {}
    action_id = payload.get("action_id")
    conversation_id = payload.get("conversation_id")

    if not isinstance(action_id, str) or not action_id.strip():
        return jsonify({"error": "Missing action_id."}), 400

    try:
        outcome = cancel_pending_action(
            action_id=action_id.strip(),
            acting_user=current_user,
            conversation_id=conversation_id,
        )
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 403
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Database error in /ai/cancel.")
        return jsonify({"error": "A database error occurred while cancelling the action."}), 500

    from app.ai.models import AIPendingAction

    act = db.session.get(AIPendingAction, action_id.strip())
    conv_id = conversation_id or (act.conversation_id if act else None)
    if conv_id:
        conv = db.session.get(AIConversation, conv_id)
        if conv and conv.user_id == current_user.id:
            msg_text = outcome["message"]
            save_message(conv, "assistant", msg_text, metadata={"cancelled": True})
            resume_graph_after_decision(current_user.id, conv.id, False, msg_text)

    return jsonify(outcome), 200


@ai_chat_bp.route("/ai/history", methods=["GET"])
@login_required
def history():
    conversation_id = request.args.get("conversation_id", "").strip() or None
    try:
        conversations = list_user_conversations(current_user.id)

        active_conv = None
        if conversation_id:
            try:
                active_conv = get_user_conversation(current_user.id, conversation_id)
            except PermissionError as exc:
                return jsonify({"error": str(exc)}), 403
            if active_conv is None:
                return jsonify({"error": "Conversation not found."}), 404
        elif conversations:
            active_conv = conversations[0]

        pending_payload = None
        messages = []
        if active_conv is not None:
            messages = serialize_conversation_messages(active_conv)
            pending = get_active_pending_action(active_conv.id, current_user.id)
            if pending is not None:
                pending_payload = {
                    "action_id": pending.id,
                    "action_type": pending.action_type,
                    "summary": json.loads(pending.summary_json),
                }

        return jsonify(
            {
                "ai_ready": is_ai_configured(),
                "conversation_id": active_conv.id if active_conv else None,
                "messages": messages,
                "pending_action": pending_payload,
                "conversations": [
                    {
                        "id": c.id,
                        "title": c.title,
                        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
                    }
                    for c in conversations
                ],
            }
        ), 200
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Database error in /ai/history.")
        return jsonify({"error": "Unable to load conversation history due to a database error."}), 500


@ai_chat_bp.route("/ai/conversations/new", methods=["POST"])
@login_required
def new_conversation():
    try:
        conv = get_or_create_conversation(current_user.id, None)
        return jsonify({"conversation_id": conv.id, "title": conv.title}), 201
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception("Database error in /ai/conversations/new.")
        return jsonify({"error": "Unable to create a new conversation due to a database error."}), 500
