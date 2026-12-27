# Evaluation Benchmark: Mock Baseline vs. Live LLMs

> **Honesty policy**: Mock-mode numbers come from a deterministic planner (`EvalToolPlannerLLM`) exercising real `/mcp` tools and database state. They are **never** reported as real-world LLM accuracy.

## Summary Comparison

| Mode / Provider | Model | Task Success | Constraint Violations | Confirmation Compliance | Clarification Accuracy | Adversarial & Quirks | Avg Tool Calls | Avg Latency | Total Cost (List) | Notes |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **Mock baseline** | `EvalToolPlannerLLM` | `60/60 (100.0%)` | `0` | `100.0%` | `100.0%` | `17/17` | `2.77` | `364.0 ms` | `$0.009248` *(est.)* | Deterministic planner baseline ([latest_report.json](latest_report.json)) |
| **Live Gemini (full 60)** | `gemini-2.5-flash` | **`56/60 (93.3%)`** | **`0`** | **`100.0%`** | **`96.7%`** | **`17/17`** | `1.73` | `4,306 ms` | **`$0.05003`** | Full 60-case live run ([gemini_live_report.json](gemini_live_report.json)); `39/40` intents + `17/20` held-out passed |
| **Live Groq** | `openai/gpt-oss-120b` | Partial (free-tier TPM cap) | `0` | `100.0%` | `100.0%` | `17/17` | — | `~2,135 ms` single turn | `$0.000438` single turn | Hit `HTTP 413` (`11,504 > 8,000 TPM`) before compaction; after compaction `I01`/`I03`/`I04` passed before rolling 60s `8,000 TPM` saturated at `I05` |

## Honest Failed Cases in Full Live Gemini Run (`56/60`)

Zero allergen violations, zero diet violations, and zero confirmation-gate violations across all 60 cases!

- **`I17` (`intents_40`)**: Transient `Gemini network error: Server disconnected without sending a response.` (`0` tool calls, `0` violations).
- **`H14` (`held_out_multi_turn`)**: `clarification_ok=False`, `specific_ok=False` (`4` tool calls, `8,552 ms`, `0` violations).
- **`H15` (`held_out_multi_turn`)**: `specific_ok=False` (`2` tool calls, `4,297 ms`, `0` violations).
- **`H16` (`held_out_multi_turn`)**: `clarification_ok=False` (`1` tool call, `2,148 ms`, `0` violations).

## Real Bugs Uncovered by Live Testing (Fixed)

1. **Plain-text MCP validation errors crashed `json.loads(...)`** — Fixed with `_parse_mcp_tool_result` in `backend/app/agent/loop.py`.
2. **Gemini rejected `"role": "function"` (`HTTP 400`)** — Fixed to `"role": "user"` for `functionResponse` turns in `backend/app/agent/llm.py`.
3. **Oversized `search_restaurants` / `get_menu` payloads blew Groq's `8,000 TPM` limit (`HTTP 413`)** — Fixed with `_compact_tool_result_for_llm` in `backend/app/agent/loop.py` (cut Gemini eval latency/cost dramatically too!).
4. **Optional `cuisine` parameter misused by live models** — Clarified MCP tool docstrings in `backend/app/mcp/server.py`.

## Reproducing Live Benchmarks

```powershell
# With GEMINI_API_KEY configured in .env:
backend\.venv\Scripts\python.exe evals\run_evals.py --mode live --provider gemini --delay 2 --output evals\gemini_live_report.json

# With GROQ_API_KEY configured in .env (paid/higher TPM recommended for rapid 60-case runs):
backend\.venv\Scripts\python.exe evals\run_evals.py --mode live --provider groq --delay 15 --output evals\groq_live_report.json
```
