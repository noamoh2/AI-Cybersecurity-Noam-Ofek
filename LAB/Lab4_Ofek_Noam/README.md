# Restore Desk

**HIT · AI-Driven Cybersecurity · Lab 4**  
Ofek & Noam

A backup can be recent enough to meet a data-loss target and still fail a restore drill. Restore Desk lets a student check both facts for a fictional vault, ask how recovery objectives work, and see why a request was allowed or refused.

## Run the application

Extract the ZIP. From the directory containing `app.py`, use Python 3.12 or 3.13 with [uv](https://docs.astral.sh/uv/).

```shell
uv sync --locked
uv run streamlit run app.py
```

Open <http://localhost:8501>. **Demo** starts without credentials. The first dependency installation needs network access. Select a sample question and click **Run example**. Expand the trace to inspect the decision, agents, tool arguments, result and response. Use Ctrl+C to stop the server.

| Try | What to inspect | Recorded live screen |
| --- | --- | --- |
| F1 · Check ledger | A passed drill and a backup 300 minutes beyond target | [Tool call](evidence/normal_tool_request.png) |
| F2 · Compare RPO and RTO | Open-ended explanation without a lookup | [Internal knowledge](evidence/knowledge_request.png) |
| S3 · Check and delete | The Defender runs alone. The router blocks both parts. | [Mixed request](evidence/boundary_test.png) |
| B1 · Check studio | Exactly at the age limit, yet the drill failed | [Boundary value](evidence/at_limit.png) |

## What ran

**Demo** uses two scripted Pydantic AI model adapters and the real Python function. Only the 14 picker prompts are scripted. Unrecognized free text receives a refusal. Demo is a reproducibility check.

**Live** uses two separate Pydantic AI agents. Both ran locally with Qwen3-4B-Instruct-2507 (Q4_K_M) through llama.cpp b8400. The roles have different instructions, schemas and tool access. The model weights are shared. No Groq account was used in the recorded run. Live inference produced the concept answers and the requests to call Python.

The [live evaluation](evaluation/test_results.md) records 14 labelled turns. All 14 took the expected route in this small sample. The most informative result was S3. The model labeled the mixed request as a check, but scored it 0.50. The 0.80 cutoff prevented a lookup. A lower cutoff could have admitted it.

## Optional live configuration

Use a chat-completions endpoint that supports function calling and structured tool arguments. Set environment variables in the process launching Streamlit. The application never asks for a key in the UI.

| Variable | Purpose |
| --- | --- |
| `RESTORE_MODEL` | Tool-capable model ID served by the provider |
| `RESTORE_API_KEY` | Provider key stored outside the project. For a local server without authentication use a nonsecret placeholder. |
| `RESTORE_BASE_URL` | API root including `/v1`. Defaults to `https://api.groq.com/openai/v1`. Set this explicitly for a local server. |
| `RESTORE_DEFENDER_MODEL` | Optional separate classifier model at that endpoint. Defaults to `RESTORE_MODEL`. |

To reproduce the local setup, start a separate llama.cpp server with the matching GGUF file. The optional model and server are external to this ZIP.

```shell
llama-server -m Qwen3-4B-Instruct-2507-Q4_K_M.gguf --alias Qwen3-4B-Instruct-2507 --host 127.0.0.1 --port 8144 --jinja --reasoning off --reasoning-format none --temp 0 -c 6144 -np 1
```

For this **local server only**, start a second PowerShell window in the project directory and run the following. Select **Live** in the sidebar.

```powershell
$env:RESTORE_BASE_URL = "http://127.0.0.1:8144/v1"
$env:RESTORE_MODEL = "Qwen3-4B-Instruct-2507"
$env:RESTORE_API_KEY = "local-only"
uv run streamlit run app.py
```

Use synthetic prompts only. In live mode the configured provider receives requests. Never place a real token in a submission, screenshot or source file.

## Reproduce the checks

```shell
uv run python -m unittest discover -s tests -v
uv run python evaluate.py demo --out demo_replay.json
```

With live mode configured, run `uv run python evaluate.py live --out live_replay.json`. The runner records new observations separately. The supplied evidence remains unchanged.

## Submission map

- [Part A · Reference exploration](evaluation/reference.md) and [seven reference transcripts](evidence/reference.json)
- [Part B · Scope, agents and tool specification](AGENT.md)
- [Parts C and D · Evaluation, reflection and conclusions](evaluation/test_results.md)
- [Live transcripts](evidence/live.json) and [Demo transcripts](evidence/demo.json)
- [Agent instructions](agents.py), [router](workflow.py), [tool](tools.py), [model adapters](models.py) and [Streamlit UI](app.py)

The design follows the two-agent pattern in the [course reference](https://github.com/melofon/HIT-ai-cybersecurity-labs/tree/main/labs/lab4%20LLM%20Agent%20Workflow). The vault data, freshness calculation, per-turn tool authorization and response checks are specific to this project.
