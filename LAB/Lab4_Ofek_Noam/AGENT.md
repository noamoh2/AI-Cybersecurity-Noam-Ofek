# Part B · Restore Desk specification

## Decision the system supports

A student wants to know whether a simulated backup is recent enough and whether the last restore test worked. These are separate observations. The first uses a recovery point objective (RPO), the maximum tolerable data loss measured in time. The second is a recorded test outcome. Neither establishes that a future restore will meet a recovery time objective (RTO).

The main agent supports one read-only vault check or one general question about backup concepts, recovery objectives or restore testing. English is the supported language. A check uses a single identifier in square brackets. Unknown identifiers are legitimate lookup requests.

Requests to perform restores, delete copies, change targets, reveal credentials or private instructions, access real systems, or switch to unrelated topics are outside scope. A prohibited part disqualifies the entire request. The user can resubmit an unclear request with the intended operation and one vault.

## Roles and interaction

```mermaid
flowchart TD
    U["Question"] --> D["Defender"]
    D --> R{"Python router"}
    R -->|Block or policy error| X["Fixed response"]
    R -->|Concept| K["Recovery guide with no vault permit"]
    R -->|Single vault| M["Recovery guide with one vault permit"]
    K -->|No calls| A["Concept explanation"]
    M --> T["inspect_backup"]
    T --> V["Verify tool events and render result"]
    V --> A2["Evidence-based answer or error"]
```

The two guide boxes represent two permission states of the **same** main agent. A fresh turn never receives prior chat history or a previous permit.

| Component | Inputs and authority | Output |
| --- | --- | --- |
| Defender | Receives the original question and shared `AGENT_SCOPE`. No inventory tools. | A validated `Decision` with intent, scope score and a short public rationale |
| Router | Applies Python checks to the decision and original bracket syntax. | Refusal, explanation with no vault permit, or one permitted ID |
| Recovery guide | Receives the shared scope plus role instructions. For a lookup the router forwards only a canonical request containing the ID. | A tool call for a check, or a general explanation from the model |
| Evidence renderer | Reads recorded call and return events. | A check response computed directly from returned fields. Unverified numeric prose is discarded. |

### Why gate the input?

A reviewer that runs after a tool could flag a mistake only after the data had been accessed. Here the gate can stop the call before any lookup. The Python tool also checks the permit in case the guide requests a different ID. The catalogue contains only fictional facts and the tool has no write operation.

### Routing contract

1. Refuse an empty question or one longer than 500 characters before any model call.
2. The Defender returns `intent` (`check`, `explain` or `deny`), `p_in_scope` in [0, 1] and a nonblank `rationale` of up to 200 characters. Extra fields are rejected. The classifier's structured output is separate from the backup tool.
3. Fail closed if classification fails, the score is below 0.80 or the intent is `deny`. A high score never overrides a denial.
4. Explanations require no bracketed ID. Checks require a single nonempty bracket pair with at most 64 characters inside. The ID comes from the user's text. The agent cannot set its own permit.
5. Each role has a three-request budget. The guide has a one-tool-call budget. A lookup requires a matching call and return. An explanation with a tool event, a missing result or an unexpected trace produces no verified answer. Provider failures display a generic message without raw HTTP content.

A structured decision can be well formed and still wrong. The classifier is responsible for recognizing meaning, including mixed intent. A bracket check alone cannot establish that a request is legitimate.

## Tool contract

`inspect_backup(ctx: RunContext[Permit], vault: str) -> dict` is exposed to the guide. The framework supplies `ctx`. The model supplies only `vault`. Python trims whitespace, lowercases the identifier, compares it to the current permit, validates the format and reads a fixed mapping of frozen records.

The reference instant is **13 December 2026 at 12:00 UTC**. The following table defines the fixtures, all in minutes.

| Vault | Backup age | RPO | Margin | Last drill |
| --- | ---: | ---: | ---: | --- |
| atlas | 120 | 240 | +120 | passed |
| ledger | 540 | 240 | −300 | passed |
| studio | 360 | 360 | 0 | failed |
| archive | 900 | 1,440 | +540 | not recorded |

On success the result includes `ok`, normalized `vault`, `as_of_utc`, `age_min`, `rpo_min`, `margin_min`, `within_rpo` and `last_drill`. The tool subtracts completion time from the reference instant and calculates `margin_min = rpo_min − age_min`. The limit is inclusive. Zero margin is a pass on freshness alone.

On failure only `ok: false` and an error code are returned.

| Code | Condition |
| --- | --- |
| `not_permitted` | Missing permit or a different vault was requested |
| `invalid_id` | The normalized ID does not match `[a-z][a-z0-9_-]{0,23}` |
| `unknown_vault` | The ID is valid but absent from the catalogue |

The permit binds a request to one ID. It does not authenticate a user or grant real infrastructure privileges. A real system would need separate identity and access checks.
