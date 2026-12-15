import json
from typing import Any

from langchain_core.messages import AIMessage as LCAIMessage
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph
from langgraph.types import Command, interrupt
from pydantic import ValidationError

from app.ai.llm import AIProviderUnavailableError, invoke_with_tools
from app.ai.memory import (
    get_active_pending_action,
    load_langchain_history,
    save_message,
)
from app.ai.models import AIConversation
from app.ai.prompts import SYSTEM_PROMPT
from app.ai.state import AgentState
from app.ai.tools import build_tools_for_user
from app.models import User

# Shared in-process LangGraph checkpointer keyed by thread_id = f"{user_id}:{conversation_id}"
_CHECKPOINTER = MemorySaver()

AMBIGUOUS_APPROVAL_PHRASES = {
    "ok",
    "okay",
    "k",
    "maybe",
    "looks good",
    "sounds good",
    "fine",
    "alright",
    "sure",
    "yes",
    "yeah",
    "yep",
    "do it",
    "go ahead",
}


def _thread_config(user_id: int, conversation_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": f"{user_id}:{conversation_id}"}}


def _build_graph(tools: list[Any]):
    tool_map = {t.name: t for t in tools}

    def agent_node(state: AgentState) -> dict[str, Any]:
        sys_msg = SystemMessage(content=SYSTEM_PROMPT)
        lc_messages = [sys_msg] + list(state["messages"])
        response = invoke_with_tools(lc_messages, tools)
        return {"messages": [response]}

    def tools_node(state: AgentState) -> dict[str, Any]:
        last_msg = state["messages"][-1]
        tool_messages: list[ToolMessage] = []
        pending_action: dict[str, Any] | None = None

        for tc in getattr(last_msg, "tool_calls", []) or []:
            name = tc.get("name", "")
            args = tc.get("args", {})
            tc_id = tc.get("id", "tool_call")

            tool = tool_map.get(name)
            if tool is None:
                output = json.dumps({"error": f"Unknown tool '{name}'."})
            else:
                try:
                    output = tool.invoke(args if isinstance(args, dict) else {})
                except (ValidationError, ValueError, TypeError) as exc:
                    output = json.dumps({"error": f"Invalid arguments for {name}: {exc}"})
                except Exception as exc:
                    output = json.dumps({"error": f"Tool execution error in {name}: {exc}"})

            try:
                parsed = json.loads(output) if isinstance(output, str) else output
                if isinstance(parsed, dict) and parsed.get("approval_required") is True:
                    pending_action = {
                        "action_id": parsed["action_id"],
                        "action_type": parsed["action_type"],
                        "summary": parsed["summary"],
                    }
            except (json.JSONDecodeError, TypeError):
                pass

            tool_messages.append(
                ToolMessage(
                    content=output if isinstance(output, str) else json.dumps(output),
                    tool_call_id=tc_id,
                    name=name,
                )
            )

        return {"messages": tool_messages, "pending_action": pending_action}

    def approval_gate(state: AgentState) -> dict[str, Any]:
        pending = state.get("pending_action")
        decision = interrupt(pending)
        if isinstance(decision, dict) and decision.get("approved"):
            summary_msg = decision.get("message", "Approved action executed.")
        else:
            summary_msg = "Action was cancelled by the user. No changes were made."
        return {
            "messages": [LCAIMessage(content=summary_msg)],
            "pending_action": None,
        }

    def route_after_agent(state: AgentState) -> str:
        last_msg = state["messages"][-1]
        if getattr(last_msg, "tool_calls", None):
            return "tools"
        return END

    def route_after_tools(state: AgentState) -> str:
        if state.get("pending_action") is not None:
            return "approval_gate"
        return "agent"

    builder = StateGraph(AgentState)
    builder.add_node("agent", agent_node)
    builder.add_node("tools", tools_node)
    builder.add_node("approval_gate", approval_gate)

    builder.set_entry_point("agent")
    builder.add_conditional_edges("agent", route_after_agent, {"tools": "tools", END: END})
    builder.add_conditional_edges(
        "tools", route_after_tools, {"approval_gate": "approval_gate", "agent": "agent"}
    )
    builder.add_edge("approval_gate", END)

    return builder.compile(checkpointer=_CHECKPOINTER)


def run_chat_turn(
    user: User,
    conversation: AIConversation,
    user_message: str,
) -> dict[str, Any]:
    """Execute one conversational turn through LangGraph with HAI approval checkpoints."""
    clean_text = user_message.strip()

    # Check if there is an active pending action and the user sent an ambiguous phrase
    active_pending = get_active_pending_action(conversation.id, user.id)
    save_message(conversation, "user", clean_text)

    if active_pending is not None and clean_text.lower().rstrip(".!?") in AMBIGUOUS_APPROVAL_PHRASES:
        reply = (
            "I cannot treat a text reply as approval for a sensitive action. "
            "Please click the Approve or Cancel button on the confirmation card above."
        )
        summary = json.loads(active_pending.summary_json)
        pending_payload = {
            "action_id": active_pending.id,
            "action_type": active_pending.action_type,
            "summary": summary,
        }
        save_message(conversation, "assistant", reply, metadata={"pending_action": pending_payload})
        return {
            "conversation_id": conversation.id,
            "reply": reply,
            "pending_action": pending_payload,
        }

    tools = build_tools_for_user(user, conversation.id)
    graph = _build_graph(tools)
    config = _thread_config(user.id, conversation.id)

    # Rehydrate history from DB so state survives server restarts as well
    history = load_langchain_history(conversation.id, limit=30)
    if not history:
        history = [HumanMessage(content=clean_text)]

    try:
        result = graph.invoke(
            {"messages": history, "pending_action": None},
            config=config,
        )
    except AIProviderUnavailableError as exc:
        err_reply = (
            f"The AI assistant is currently unavailable ({exc}). "
            "You can still use all BloodConnect features directly from the navigation bar."
        )
        save_message(conversation, "assistant", err_reply, metadata={"error": True})
        return {
            "conversation_id": conversation.id,
            "reply": err_reply,
            "pending_action": None,
            "provider_error": True,
        }

    interrupts = result.get("__interrupt__")
    if interrupts:
        pending_payload = interrupts[0].value
        reply = (
            "I have prepared this operation for your review. "
            "Please confirm the details below and click Approve to proceed, or Cancel to abort."
        )
        save_message(
            conversation,
            "assistant",
            reply,
            metadata={"pending_action": pending_payload},
        )
        return {
            "conversation_id": conversation.id,
            "reply": reply,
            "pending_action": pending_payload,
        }

    final_messages = result.get("messages", [])
    reply = ""
    for msg in reversed(final_messages):
        if isinstance(msg, LCAIMessage) and msg.content:
            reply = msg.content if isinstance(msg.content, str) else str(msg.content)
            break

    if not reply:
        reply = "I'm sorry, I couldn't generate a response. Please try rephrasing your request."

    save_message(conversation, "assistant", reply)
    return {
        "conversation_id": conversation.id,
        "reply": reply,
        "pending_action": None,
    }


def resume_graph_after_decision(
    user_id: int,
    conversation_id: str,
    approved: bool,
    message: str,
) -> None:
    """Best-effort resume of the LangGraph checkpoint after DB-validated approve/cancel."""
    try:
        graph = _build_graph([])
        config = _thread_config(user_id, conversation_id)
        snapshot = graph.get_state(config)
        if snapshot and snapshot.next:
            graph.invoke(
                Command(resume={"approved": approved, "message": message}),
                config=config,
            )
    except Exception:
        # DB persistence and audit log are the authoritative source of truth
        pass
