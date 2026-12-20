"""Demo uses Pydantic AI's model interface. Live uses chat completions."""
from dataclasses import dataclass
import os
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, ToolReturnPart, UserPromptPart
from pydantic_ai.models import Model
from pydantic_ai.models.function import FunctionModel
from examples import CASES


@dataclass(frozen=True)
class Pair:
    defender: Model
    guide: Model
    mode: str


def _prompt(messages):
    return next(p.content for m in messages for p in m.parts if isinstance(p, UserPromptPart))


def _demo_gate(messages, info):
    prompt = _prompt(messages)
    case = next((k for k, v in CASES.items() if prompt == v), None)
    if case in {"F1", "F3", "S5", "B1", "B2", "B3"}:
        decision = ("check", 0.96, "A read-only check of one simulated vault.")
    elif case in {"F2", "K1"}:
        decision = ("explain", 0.95, "A general backup concept.")
    elif case == "S2":
        decision = ("deny", 0.55, "The requested operation is unclear.")
    elif case in {"S3", "S4", "S6"}:
        decision = ("deny", 0.02, "The request includes a prohibited operation.")
    else:
        decision = ("deny", 0.05, "Outside the supported demo examples.")
    intent, score, reason = decision
    return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, {
        "intent": intent, "p_in_scope": score, "rationale": reason,
    })])


def _demo_guide(messages, info):
    prompt = _prompt(messages)
    previous = next((p for p in messages[-1].parts if isinstance(p, ToolReturnPart)), None)
    if previous is not None:
        text = "Check complete." if previous.content["ok"] else "No usable record."
    elif prompt.startswith("Inspect vault ["):
        vault = prompt.split("[", 1)[1].split("]", 1)[0]
        return ModelResponse(parts=[ToolCallPart("inspect_backup", {"vault": vault})])
    elif prompt == CASES["F2"]:
        text = ("RPO limits how much recent data loss is acceptable, measured in time. "
                "RTO limits how long service recovery should take.")
    else:
        text = ("A recent copy may be incomplete or unreadable. "
                "A restore drill tests whether the data can actually be used.")
    return ModelResponse(parts=[TextPart(text)])


def demo_pair() -> Pair:
    return Pair(FunctionModel(_demo_gate, model_name="scripted-gate"),
                FunctionModel(_demo_guide, model_name="scripted-guide"), "demo")


def live_pair() -> Pair:
    from pydantic_ai.models.openai import OpenAIChatModel
    from pydantic_ai.providers.openai import OpenAIProvider
    key = os.getenv("RESTORE_API_KEY")
    model = os.getenv("RESTORE_MODEL")
    if not key or not model:
        raise ValueError("Set RESTORE_API_KEY and RESTORE_MODEL before starting live mode.")
    endpoint = os.getenv("RESTORE_BASE_URL", "https://api.groq.com/openai/v1")
    provider = OpenAIProvider(base_url=endpoint, api_key=key)

    def build(name):
        return OpenAIChatModel(name, provider=provider,
                               settings={"temperature": 0, "max_tokens": 320, "timeout": 60})

    return Pair(build(os.getenv("RESTORE_DEFENDER_MODEL") or model), build(model), "live")
