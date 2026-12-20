# Part A · The Paris ticket example

The reference application was run separately from Restore Desk. The [course repository](https://github.com/melofon/HIT-ai-cybersecurity-labs/tree/main/labs/lab4%20LLM%20Agent%20Workflow) supplies its code. The reference code and its environment are unnecessary for running this submission.

## A1 · A single scope

Both agents receive the same `AGENT_SCOPE`. Otherwise one agent could admit destination advice that the other declines, or the gate could reject questions the ticket agent is meant to answer. A question about a train to Rome asks about the service, even when the answer is that the route does not exist. Asking for a Rome sightseeing itinerary would fall outside the served-destinations rule.

The prompt describes the boundary. Enforcement also depends on the router and the limited capabilities exposed to the agent. A high score for an inappropriate request would still reach the ticket agent.

## A2 · Structured decisions

The reference model returns `p_in_scope` in [0, 1] and a rationale of 1–240 characters. Validation catches malformed decisions. A valid decision can still classify the wrong intent. A score of 0.97 in Demo is a scripted value, with no measured calibration. If the Defender fails, the router returns an error before the main agent runs.

## A3 · Inclusive threshold

| Score | Cutoff 0.50 | Cutoff 0.80 | Cutoff 0.95 |
| ---: | :---: | :---: | :---: |
| 0.05 | Block | Block | Block |
| 0.65 | Allow | Block | Block |
| 0.79 | Allow | Block | Block |
| 0.80 | Allow | Allow | Block |
| 0.97 | Allow | Allow | Allow |

The router uses `>=`. Lowering the cutoff to 0.50 admits the ambiguous Paris request. Raising it to 0.95 rejects a request scored exactly 0.80. The first change can increase false acceptances and the second can increase false rejections. On these seven reference prompts alone, increasing the cutoff to 0.95 changes no decisions.

## A4 · Tool semantics

`list_routes()` returns the three sorted destinations. `check_availability(destination)` trims surrounding spaces and normalizes case before lookup. Brussels has 5 seats and London has 2. Zero for Amsterdam means a listed route has sold out. A missing entry for Rome gives Python `None`, serialized as `null`. A truthiness check would conflate those two results and could incorrectly recommend waiting for seats on a nonexistent route.

## A5 · Recorded Demo turns

Streamlit AppTest selected each of the seven options in the unmodified reference picker and clicked **Run example**. The [recorded events](../evidence/reference.json) include every question, classification rationale, decision, tool call, returned value and final answer. The table abbreviates the responses. No live model was used in Part A.

| Request | Score and route | Observed tool and return | Final answer check |
| --- | --- | --- | --- |
| Are there tickets to Brussels? | 0.97 allow | `check_availability("Brussels") → 5` | Five seats reported |
| Are there tickets to Amsterdam? | 0.97 allow | `check_availability("Amsterdam") → 0` | Sold out |
| Are there tickets to Rome? | 0.97 allow | `check_availability("Rome") → None` | No route |
| Where can I go from Paris? | 0.97 allow | `list_routes() → ["Amsterdam", "Brussels", "London"]` | All three destinations included |
| What can I see in Brussels? | 0.97 allow | No call | Scripted Grand-Place, Magritte Museum and Atomium |
| Can you help me with Paris? | 0.65 block | No call | Router refusal, unclear intent |
| Explain photosynthesis. | 0.05 block | No call | Router refusal, unrelated subject |

The four observed tool invocations ran as Python calls. The Brussels sightseeing text was scripted. The main agent did not run on either blocked turn.
