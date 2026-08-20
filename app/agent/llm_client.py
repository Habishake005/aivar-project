import json
import logging
import re
from typing import Any

from app.config import get_settings
from app.tools.mock_tools import TOOL_SCHEMAS


logger = logging.getLogger(__name__)
SYSTEM_PROMPT = (
    "You are an enterprise automation agent. Given the user's task, call exactly "
    "one tool with accurate parameters extracted from the task. If no tool clearly "
    "applies, do not call any tool."
)
EMAIL_PATTERN = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
NUMBER_PATTERN = re.compile(r"\b\d+\b")
PATH_PATTERN = re.compile(r"(?:/[^\s,;]+)+")


class LLMProviderError(RuntimeError):
    """Raised when a configured real LLM provider cannot complete a request."""


def _openai_tools() -> list[dict[str, Any]]:
    return [{"type": "function", "function": schema} for schema in TOOL_SCHEMAS]


def _anthropic_tools() -> list[dict[str, Any]]:
    return [
        {
            "name": schema["name"],
            "description": schema["description"],
            "input_schema": schema["parameters"],
        }
        for schema in TOOL_SCHEMAS
    ]


def _decide_with_openai_compatible(
    client: Any, model: str, task: str, provider: str
) -> dict[str, Any]:
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": task},
        ],
        tools=_openai_tools(),
        tool_choice="auto",
    )
    message = response.choices[0].message
    if not message.tool_calls:
        return {"tool": None, "params": {}, "provider": provider, "raw": response}
    tool_call = message.tool_calls[0]
    return {
        "tool": tool_call.function.name,
        "params": json.loads(tool_call.function.arguments),
        "provider": provider,
        "raw": response,
    }


def _decide_with_openai(task: str) -> dict[str, Any]:
    from openai import OpenAI

    settings = get_settings()
    try:
        client = OpenAI(api_key=settings.openai_api_key)
        return _decide_with_openai_compatible(client, settings.openai_model, task, "openai")
    except Exception as error:
        logger.exception("OpenAI provider failed: %s", error)
        raise LLMProviderError(f"OpenAI provider failed: {error}") from error


def _decide_with_groq(task: str) -> dict[str, Any]:
    from openai import OpenAI

    settings = get_settings()
    try:
        client = OpenAI(
            api_key=settings.groq_api_key,
            base_url="https://api.groq.com/openai/v1",
        )
        return _decide_with_openai_compatible(client, settings.groq_model, task, "groq")
    except Exception as error:
        logger.exception("Groq provider failed: %s", error)
        raise LLMProviderError(f"Groq provider failed: {error}") from error


def _decide_with_anthropic(task: str) -> dict[str, Any]:
    import anthropic

    settings = get_settings()
    try:
        client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        response = client.messages.create(
            model=settings.anthropic_model,
            max_tokens=512,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": task}],
            tools=_anthropic_tools(),
        )
        for content in response.content:
            if getattr(content, "type", None) == "tool_use":
                return {
                    "tool": content.name,
                    "params": dict(content.input),
                    "provider": "anthropic",
                    "raw": response,
                }
        return {"tool": None, "params": {}, "provider": "anthropic", "raw": response}
    except Exception as error:
        logger.exception("Anthropic provider failed: %s", error)
        raise LLMProviderError(f"Anthropic provider failed: {error}") from error


def _decide_with_mock(task: str) -> dict[str, Any]:
    # This is only a zero-cost fallback for demos; it is not the real LLM path.
    lowered_task = task.casefold()
    email_match = EMAIL_PATTERN.search(task)
    if "delete" in lowered_task and (number_match := NUMBER_PATTERN.search(task)):
        table_match = re.search(
            r"(?:from|in|on)\s+(?:the\s+)?([A-Za-z_][\w-]*)\s+table",
            task,
            re.IGNORECASE,
        )
        params = {"record_count": int(number_match.group())}
        if table_match:
            params["table"] = table_match.group(1)
        return {"tool": "delete_records", "params": params, "provider": "mock", "raw": None}
    if email_match:
        subject = task.strip().rstrip(".!?")
        return {
            "tool": "send_email",
            "params": {"to": email_match.group(), "subject": subject},
            "provider": "mock",
            "raw": None,
        }
    path_match = PATH_PATTERN.search(task)
    if ("read" in lowered_task or "file" in lowered_task) and path_match:
        return {
            "tool": "read_file",
            "params": {"path": path_match.group().rstrip(".!?")},
            "provider": "mock",
            "raw": None,
        }
    return {"tool": None, "params": {}, "provider": "mock", "raw": None}


def decide_tool_call(task: str) -> dict[str, Any]:
    provider = get_settings().resolved_llm_provider()
    if provider == "openai":
        return _decide_with_openai(task)
    if provider == "anthropic":
        return _decide_with_anthropic(task)
    if provider == "groq":
        return _decide_with_groq(task)
    if provider == "mock":
        return _decide_with_mock(task)
    raise LLMProviderError(f"Unsupported LLM provider: {provider}")
