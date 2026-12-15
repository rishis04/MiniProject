from typing import Annotated, Any, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


class AgentState(TypedDict):
    """LangGraph conversation and HAI approval state."""

    messages: Annotated[list[AnyMessage], add_messages]
    pending_action: dict[str, Any] | None
