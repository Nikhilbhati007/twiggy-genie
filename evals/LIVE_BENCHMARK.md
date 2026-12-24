# Evaluation Benchmark: Mock Baseline vs. Live LLMs

> **Honesty policy**: Mock-mode numbers come from a deterministic planner (`EvalToolPlannerLLM`) exercising real `/mcp` tools and database state. They are **never** reported as real-world LLM accuracy.

## Summary Comparison

| Mode / Provider | Model | Task Success | Constraint Violations | Confirmation Compliance | Clarification Accuracy | Adversarial & Quirks | Avg Latency | Total Cost (List) | Notes |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **Mock baseline** | `EvalToolPlannerLLM` | `60/60 (100.0%)` | `0` | `100.0%` | `100.0%` | `17/17` | `337 ms` | `$0.009164` *(est.)* | Deterministic planner baseline ([latest_report.json](latest_report.json)) |
| **Live Gemini** | `gemini-2.5-flash` | `26/60 (43.3%)` | `0` | `100.0%` | `100.0%` | `17/17` | `4,316 ms` raw (`~9,960 ms` completed) | `$0.071096` | `0` logic failures; `33 × HTTP 429` free-tier quota + `1 × HTTP 503` starting at `I16` ([gemini_live_report.json](gemini_live_report.json)) |
| **Live Groq** | `openai/gpt-oss-120b` | Partial (free-tier TPM cap) | `0` | `100.0%` | `100.0%` | `17/17` | `~2,135 ms` single-turn smoke test | `$0.000438` single turn | Hit `HTTP 413` (`11,504 > 8,000 TPM`) before payload compaction; after compaction `I01`/`I03`/`I04` passed, then rolling 60s `8,000 TPM` saturated at `I05` |

## Real Bugs Uncovered by Live Testing (Fixed)

1. **Plain-text MCP validation errors crashed `json.loads(...)`** — Fixed with `_parse_mcp_tool_result` in `backend/app/agent/loop.py` so errors return `TOOL_ERROR` feedback and models self-correct.
2. **Gemini rejected `"role": "function"` (`HTTP 400`)** — Fixed to `"role": "user"` for `functionResponse` turns in `backend/app/agent/llm.py`.
3. **Oversized `search_restaurants` / `get_menu` payloads blew Groq's `8,000 TPM` limit (`HTTP 413`)** — Fixed with `_compact_tool_result_for_llm` in `backend/app/agent/loop.py` while keeping full results in `trace_entry["result"]` for UI cards.
4. **Optional `cuisine` parameter misused by live models** — Clarified MCP tool docstrings in `backend/app/mcp/server.py` (`cuisine` must be a single cuisine string, never a list or `"vegetarian"`).

## Reproducing Live Benchmarks

```powershell
# With GEMINI_API_KEY configured in .env:
backend\.venv\Scripts\python.exe evals\run_evals.py --mode live --delay 2 --output evals\gemini_live_report.json

# With GROQ_API_KEY configured in .env (paid/higher TPM recommended for rapid 60-case runs):
backend\.venv\Scripts\python.exe evals\run_evals.py --mode live --delay 15 --output evals\groq_live_report.json
```
