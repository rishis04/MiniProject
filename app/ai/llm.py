import json
import os
import re
from typing import Any

from flask import current_app
from langchain_core.messages import AIMessage as LCAIMessage
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_openai import ChatOpenAI

from app.ai.prompts import FALLBACK_TOOL_INSTRUCTIONS


class AIProviderUnavailableError(RuntimeError):
    """Raised when the configured Gemma LLM provider is missing or unreachable."""


def get_llm_config() -> dict[str, str]:
    """Read LLM configuration from Flask config or environment variables."""
    cfg = current_app.config if current_app else {}
    api_key = (
        cfg.get("GEMMA_API_KEY")
        or os.environ.get("GEMMA_API_KEY")
        or os.environ.get("NVIDIA_API_KEY")
        or ""
    ).strip()
    base_url = (
        cfg.get("GEMMA_BASE_URL")
        or os.environ.get("GEMMA_BASE_URL")
        or os.environ.get("NVIDIA_BASE_URL")
        or ""
    ).strip()
    model = (
        cfg.get("GEMMA_MODEL")
        or os.environ.get("GEMMA_MODEL")
        or os.environ.get("NVIDIA_MODEL")
        or "google/gemma-4-26b-a4b"
    ).strip()
    return {
        "api_key": api_key,
        "base_url": base_url,
        "model": model,
    }


def is_ai_configured() -> bool:
    """Return True if an API key is configured for the Gemma provider."""
    conf = get_llm_config()
    return bool(conf["api_key"])


def build_chat_model() -> ChatOpenAI:
    """Instantiate ChatOpenAI configured for Google Gemma 4 26B A4B."""
    conf = get_llm_config()
    if not conf["api_key"]:
        raise AIProviderUnavailableError(
            "AI assistant is not configured yet. Please set GEMMA_API_KEY (and GEMMA_BASE_URL if required) in your environment."
        )

    kwargs: dict[str, Any] = {
        "api_key": conf["api_key"],
        "model": conf["model"],
        "temperature": 0.2,
        "timeout": 30,
        "max_retries": 1,
    }
    if conf["base_url"]:
        kwargs["base_url"] = conf["base_url"]

    return ChatOpenAI(**kwargs)


_TOOL_JSON_RE = re.compile(r"\{[\s\S]*?\"tool_call\"[\s\S]*\}")
_NATIVE_TOOLS_UNSUPPORTED: set[tuple[str, str]] = set()


def _format_tools_for_prompt(tools: list[Any]) -> str:
    """Render tool names, descriptions, and JSON argument schemas for non-native tool calling."""
    lines = [FALLBACK_TOOL_INSTRUCTIONS.strip(), "\nAvailable tools:"]
    for t in tools:
        schema = t.args_schema.model_json_schema() if getattr(t, "args_schema", None) else {}
        props = schema.get("properties", {})
        required = schema.get("required", [])
        lines.append(f"- {t.name}: {t.description} | args={json.dumps(props)} | required={required}")
    return "\n".join(lines)


def _prepare_fallback_messages(messages: list[Any], tools: list[Any]) -> list[Any]:
    """Convert tool-call/tool-result messages into plain chat messages with tool instructions."""
    tool_guide = _format_tools_for_prompt(tools)
    converted: list[Any] = []
    for idx, msg in enumerate(messages):
        if idx == 0 and isinstance(msg, SystemMessage):
            converted.append(SystemMessage(content=f"{msg.content}\n\n{tool_guide}"))
        elif isinstance(msg, ToolMessage):
            converted.append(HumanMessage(content=f"[Tool Result ({msg.name})]: {msg.content}"))
        elif isinstance(msg, LCAIMessage) and getattr(msg, "tool_calls", None):
            tc = msg.tool_calls[0]
            converted.append(
                LCAIMessage(
                    content=json.dumps({"tool_call": {"name": tc.get("name"), "arguments": tc.get("args", {})}})
                )
            )
        else:
            converted.append(msg)
    return converted


def parse_fallback_tool_call(text: str) -> dict[str, Any] | None:
    """Extract a structured tool_call JSON object from model text if native tool calling was not used."""
    if not text or '"tool_call"' not in text:
        return None
    match = _TOOL_JSON_RE.search(text)
    if not match:
        return None
    try:
        payload = json.loads(match.group(0))
        tc = payload.get("tool_call")
        if isinstance(tc, dict) and isinstance(tc.get("name"), str):
            args = tc.get("arguments")
            return {
                "name": tc["name"],
                "args": args if isinstance(args, dict) else {},
                "id": f"fallback_{abs(hash(match.group(0))) % 100000}",
            }
    except (json.JSONDecodeError, TypeError, ValueError):
        return None
    return None


def _invoke_fallback(llm: ChatOpenAI, messages: list[Any], tools: list[Any]) -> LCAIMessage:
    fallback_msgs = _prepare_fallback_messages(messages, tools)
    response = llm.invoke(fallback_msgs)
    if isinstance(response, LCAIMessage) and isinstance(response.content, str):
        fallback_tc = parse_fallback_tool_call(response.content)
        if fallback_tc:
            return LCAIMessage(content="", tool_calls=[fallback_tc])
    return response


def invoke_with_tools(messages: list[Any], tools: list[Any]) -> LCAIMessage:
    """Invoke Gemma LLM with native tools, falling back to structured JSON prompting if unsupported."""
    conf = get_llm_config()
    cache_key = (conf["base_url"], conf["model"])
    llm = build_chat_model()

    if cache_key in _NATIVE_TOOLS_UNSUPPORTED:
        try:
            return _invoke_fallback(llm, messages, tools)
        except Exception as inner_exc:
            raise AIProviderUnavailableError(f"AI provider error: {inner_exc}") from inner_exc

    try:
        bound = llm.bind_tools(tools)
        response = bound.invoke(messages)
        if isinstance(response, LCAIMessage) and not response.tool_calls and isinstance(response.content, str):
            fallback_tc = parse_fallback_tool_call(response.content)
            if fallback_tc:
                response = LCAIMessage(content="", tool_calls=[fallback_tc])
        return response
    except Exception as exc:
        err_msg = str(exc).lower()
        # OpenRouter and some OpenAI-compatible hosts return 404 when a model lacks native tool endpoints
        if any(tok in err_msg for tok in ("404", "not found", "tool", "function", "unsupported", "invalid_request")):
            _NATIVE_TOOLS_UNSUPPORTED.add(cache_key)
            try:
                return _invoke_fallback(llm, messages, tools)
            except Exception as inner_exc:
                raise AIProviderUnavailableError(
                    f"AI provider error: {inner_exc}"
                ) from inner_exc
        raise AIProviderUnavailableError(f"AI provider is currently unavailable: {exc}") from exc
