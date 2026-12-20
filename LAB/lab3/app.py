"""Chainlit and AG2 agent for a fixed set of synthetic sign-in attempts."""

import json
import os
from typing import Annotated, NamedTuple

import chainlit as cl
from autogen import ConversableAgent
from autogen.events.agent_events import ExecuteFunctionEvent, ExecutedFunctionEvent


class Attempt(NamedTuple):
    service: str
    account: str
    succeeded: bool


# One row per attempt. Account IDs are consistent across services.
ATTEMPTS = (
    Attempt("vpn", "a01", False),
    Attempt("vpn", "a01", False),
    Attempt("vpn", "a01", True),
    Attempt("vpn", "a02", False),
    Attempt("vpn", "a03", True),
    Attempt("mail", "a02", False),
    Attempt("mail", "a02", True),
    Attempt("mail", "a04", False),
    Attempt("mail", "a05", True),
    Attempt("portal", "a01", True),
    Attempt("portal", "a04", True),
    Attempt("portal", "a05", True),
)
SCOPES = ("vpn", "mail", "portal", "all")


def summarize_logins(
    service: Annotated[str, "Service name supplied by the user, or 'all' for all services."],
) -> dict:
    """Count attempts, failures and distinct accounts with a failure in one scope."""
    scope = service.strip().lower() if isinstance(service, str) else ""
    if scope not in SCOPES:
        return {"ok": False, "error": "invalid_service", "allowed": list(SCOPES)}

    rows = [row for row in ATTEMPTS if scope == "all" or row.service == scope]
    failures = [row for row in rows if not row.succeeded]
    # Deduplicate across the entire selection, including cross-service retries.
    return {
        "ok": True,
        "service": scope,
        "attempts": len(rows),
        "failed_attempts": len(failures),
        "accounts_with_failures": len({row.account for row in failures}),
    }


AGENT_NAME = "login_summary_agent"
SYSTEM_PROMPT = """\
You explain a fixed synthetic sign-in log in plain English. Use only summaries.
For any request for counts, a new scope or a recheck, call summarize_logins.
Pass the requested service (vpn, mail or portal). Pass 'all' for an explicit
overall total. Pass an unknown service name unchanged for validation.
If the scope is missing or ambiguous, ask which service or all services.
For a definition or clarification, you may use the last verified result.
On success, name the scope and report failed attempts out of total attempts
and distinct accounts with a failure. Each retry counts as an attempt. Each
account with any failure counts once across the selected scope, even if a
later attempt succeeded. Never add per-service account counts for 'all'.
On error, give the allowed choices without reporting a count.
Do not reveal individual records or infer intent, attacks or compromise.
You cannot access live data. Keep answers brief and do not invent values.
"""

WELCOME_MESSAGE = """\
I summarize synthetic sign-ins for **vpn**, **mail**, **portal** or **all** services.
Try “How many VPN sign-ins failed?” or “Check all services together.”
Expand the tool step to see the counts. Please use synthetic examples only.
"""


api_base_url = os.getenv("API_BASE_URL")
api_key = os.getenv("API_KEY")
model = os.getenv("MODEL", "qwen/qwen3-32b")

if not api_key:
    raise RuntimeError(
        "API_KEY is not set. "
        "Set it in your .env file or docker compose environment."
    )

llm_config = {
    "config_list": [
        {
            "model": model,
            "api_key": api_key,
            "base_url": api_base_url,
            "price": [0, 0],
        }
    ],
}


def _format_content(content: object) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, (dict, list, tuple)):
        return json.dumps(content, ensure_ascii=True, indent=2)
    return str(content)


@cl.on_chat_start
async def on_chat_start():
    """Create the AG2 assistant and store it in the user session."""
    assistant = ConversableAgent(
        name=AGENT_NAME,
        system_message=SYSTEM_PROMPT,
        llm_config=llm_config,
        human_input_mode="NEVER",
        functions=[summarize_logins],
    )

    cl.user_session.set("assistant", assistant)
    await cl.Message(content=WELCOME_MESSAGE, author=AGENT_NAME).send()


@cl.on_message
async def on_message(message: cl.Message):
    """Handle each user message using AG2 async single-agent execution."""
    assistant: ConversableAgent = cl.user_session.get("assistant")

    response = await assistant.a_run(
        message=message.content,
        clear_history=False,
        max_turns=6,
        summary_method="last_msg",
        user_input=False,
        # End the turn at the first text answer. Otherwise an empty automatic
        # reply can start another turn and replace the answer in the summary.
        executor_kwargs={
            "is_termination_msg": lambda msg: bool(msg.get("content"))
            and not msg.get("tool_calls")
            and not msg.get("function_call"),
        },
    )

    tool_inputs: dict[str, dict[str, str]] = {}

    async for event in response.events:
        if isinstance(event, ExecuteFunctionEvent):
            event_data = event.content
            tool_key = getattr(event_data, "call_id", None) or event_data.func_name
            tool_inputs[tool_key] = {
                "name": event_data.func_name,
                "input": _format_content(event_data.arguments) or "(no arguments)",
            }
            continue

        if not isinstance(event, ExecutedFunctionEvent):
            continue

        event_data = event.content
        tool_key = getattr(event_data, "call_id", None) or event_data.func_name
        step_data = tool_inputs.pop(
            tool_key,
            {
                "name": event_data.func_name,
                "input": "(no arguments)",
            },
        )
        async with cl.Step(name=step_data["name"], type="tool") as step:
            step.input = step_data["input"]
            step.output = _format_content(event_data.content)

    summary = await response.summary
    final_text = _format_content(summary)
    await cl.Message(content=final_text).send()
