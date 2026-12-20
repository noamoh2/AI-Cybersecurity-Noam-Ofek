"""The Python router owns permissions and the final evidence display."""
import re
from pydantic_ai import capture_run_messages
from pydantic_ai.messages import ToolCallPart, ToolReturnPart, RetryPromptPart
from pydantic_ai.usage import UsageLimits
from agents import Decision, defender, main_agent
from models import Pair
from tools import Permit, render_check

ALLOW_THRESHOLD = 0.80
REFUSAL = ("I can explain backup concepts or check one simulated vault. "
           "Try: Check the backup for [atlas].")


def route(question: str, policy: Decision) -> tuple[str, Permit]:
    """Only the original input can supply the exact ID used in this turn."""
    no_access = Permit(None)
    if policy.p_in_scope < ALLOW_THRESHOLD or policy.intent == "deny":
        return "block", no_access
    if policy.intent == "explain" and not any(x in question for x in "[]"):
        return "explain", no_access
    ids = re.findall(r"\[([^\[\]\n]{1,64})\]", question)
    if (policy.intent == "check" and question.count("[") == question.count("]") == 1
            and len(ids) == 1 and ids[0].strip()):
        return "check", Permit(ids[0].strip().lower())
    return "block", no_access


def run_workflow(question: str, models: Pair) -> dict:
    turn = {
        "question": question, "mode": models.mode, "threshold": ALLOW_THRESHOLD,
        "decision": None, "route": "block", "agents": [], "tools": [],
        "source": "router", "answer": REFUSAL,
    }
    if not question.strip() or len(question) > 500:
        turn["answer"] = "Enter a question of 1 to 500 characters."
        return turn
    limits = UsageLimits(request_limit=3)
    turn["agents"].append("Defender")
    try:
        policy = defender.run_sync(question, model=models.defender, usage_limits=limits).output
    except Exception as exc:
        # Keep credentials, HTTP bodies and provider diagnostics out of the UI.
        turn.update(error=type(exc).__name__, answer="Policy check failed. No lookup was made.")
        return turn

    turn["decision"] = policy.model_dump()
    action, permit = route(question, policy)
    turn["route"] = action
    if action == "block":
        return turn

    # Do not relay the rest of a lookup prompt to the tool-using agent.
    prompt = f"Inspect vault [{permit.vault}]." if action == "check" else question
    turn["agents"].append("Recovery guide")
    turn["forwarded"] = prompt
    with capture_run_messages() as messages:
        try:
            response = main_agent.run_sync(prompt, deps=permit, model=models.guide,
                                           usage_limits=UsageLimits(request_limit=3, tool_calls_limit=1))
        except Exception as exc:
            turn["error"] = type(exc).__name__

    for message in messages:
        for part in message.parts:
            if isinstance(part, ToolCallPart):
                turn["tools"].append({"call": part.tool_name,
                                      "args": part.args_as_dict(raise_if_invalid=False)})
            elif isinstance(part, ToolReturnPart):
                turn["tools"].append({"tool": part.tool_name, "result": part.content})
            elif isinstance(part, RetryPromptPart):
                turn["tools"].append({"retry": "validation"})
    if "error" in turn:
        turn["answer"] = "The guide could not complete this request."
        return turn

    events = turn["tools"]
    if action == "explain" and not events and response.output.strip():
        turn["source"] = "model knowledge" if models.mode == "live" else "scripted explanation"
        turn["answer"] = response.output.strip()
    elif (action == "check" and len(events) == 2
          and events[0].get("call") == events[1].get("tool") == "inspect_backup"
          and isinstance(events[1].get("result"), dict)):
        # Do not trust an LLM paraphrase for numeric or status claims.
        turn["source"] = "Python tool"
        turn["answer"] = render_check(events[1]["result"])
    else:
        turn.update(error="EvidenceMismatch", answer="No verified answer is available.")
    return turn
