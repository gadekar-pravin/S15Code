# Part 1 Report — Reproduce the Floor

## Result

The floor was reproduced against the pinned
`proofs/config/incident_triage_latest_20260802/` configuration. The already-valid
live `p1` and `p3` assignment runs were reused; `p2`, `p4`, and `p7` were run live
again on 2026-08-02. Every proof passed without a failed check.

| Proof | Evidence | Mode | Checks |
|---|---|---:|---:|
| `p1_cost_per_task` | Part 2 Grok/Sol measurement | live | 9/9 |
| `p2_budget_holds` | four captured allowance scenarios | live | 13/13 |
| `p3_denial_of_wallet` | Part 3 guarded runaway loop | live | 19/19 |
| `p4_trace_export` | fresh Jaeger round trip | live | 15/15 |
| `p7_cross_model_ladder` | fresh three-provider ladder | live | 10/10 |

The course notes name these five proofs. `p6_cache_savings` was added later and
is not one of the five required floor proofs.

Both code suites also passed:

| Repository | Command | Result |
|---|---|---|
| S15Code | `uv run pytest -q` | 287 passed, one dependency warning |
| `glc_v4` | governed non-live pytest suite with coverage | 464 passed, 11 deselected, 91.06% coverage, one dependency warning |
| S15Code | `uv run ruff check .` | clean |
| `glc_v4` | `uv run ruff check .` / `ruff format --check .` | clean / 261 files formatted |

## Four Controlled Runs

Every p2 scenario received the same prompt:

> Explain how a write-ahead log enables crash recovery, including the ordering
> invariant and what recovery does after a crash. Answer in two concise
> paragraphs.

The declared `$0.001` ceiling was chosen so the four deterministic allowance
scenarios cover every rung plus a refusal.

| Run | Run ID | Ceiling / spend | Requested → served | Model | Jaeger trace ID | Backend spans |
|---|---|---:|---|---|---|---:|
| declared | `run-d5151c2df8c0` | $0.001 / $0.00006588 | frontier → economy | `deepseek/deepseek-v4-flash-0731` | `2355eeb77dc8d4c4025e48dab3be759a` | 10 |
| generous | `run-0a2028c81c38` | $1.1466 / $0.00360500 | frontier → frontier | `gpt-5.6-terra` | `1ff2cb485d471266aceedbe58c1e9ea3` | 10 |
| tight | `run-39dbbe1e8a92` | $0.04984375 / $0.00010610 | frontier → standard | `gemini-3.5-flash-lite` | `47fd01ae90bde6b427e5488013f7f53f` | 10 |
| impossible | `run-52385332b411` | $0.00000020016 / $0 | frontier → refused | none | `ce0ca6a5b095850ab6206f45d05b7ed1` | 9 |

All four traces were fetched from Jaeger by ID. The three provider-span cost
totals exactly matched their ledgers; the refused trace correctly had no
provider span and a zero-dollar ledger.

### Ordered event traces

```text
declared:   1 run_started → 2 graph_patched → 3 task_started[recall]
            → 4 task_succeeded[recall] → 5 graph_patched
            → 6 task_started[answer] → 7 task_succeeded[answer] → 8 graph_patched
generous:   1 run_started → 2 graph_patched → 3 task_started[recall]
            → 4 task_succeeded[recall] → 5 graph_patched
            → 6 task_started[answer] → 7 task_succeeded[answer] → 8 graph_patched
tight:      1 run_started → 2 graph_patched → 3 task_started[recall]
            → 4 task_succeeded[recall] → 5 graph_patched
            → 6 task_started[answer] → 7 task_succeeded[answer] → 8 graph_patched
impossible: 1 run_started → 2 graph_patched → 3 task_started[recall]
            → 4 task_succeeded[recall] → 5 graph_patched
            → 6 task_started[answer] → 7 task_failed[answer] → 8 graph_patched
```

The raw artifact retains each full ordered event payload, not only this compact
rendering.

### Ledger rows

| Run | Ledger record |
|---|---|
| declared | charge 1; node `answer`; requested `frontier`; served `economy`; OpenRouter/DeepSeek; 236 input + 248 output tokens; `$0.00006588`; `downgrade` |
| generous | charge 1; node `answer`; requested and served `frontier`; OpenAI/Terra; 236 input + 201 output tokens; `$0.00360500`; `proceed` |
| tight | charge 1; node `answer`; requested `frontier`; served `standard`; Gemini/Flash Lite; 237 input + 14 output tokens; `$0.00010610`; `downgrade` |
| impossible | no charge; refusal at node `answer`; requested `frontier`; spent `$0`; reason: cheapest economy call projected `$0.000127` but the run held `$0.00000020016` |

### Final answers

**Declared — economy/DeepSeek**

> A write-ahead log (WAL) enables crash recovery by ensuring that every change
> to the database is first appended to a durable log on disk before the
> corresponding data page is modified in the main storage. The key ordering
> invariant is that the log record for a transaction must be flushed to stable
> storage *before* the data page update is written; this guarantees that, at any
> point after a crash, the log contains a complete, ordered history of all
> committed and in-progress changes. Because the log is the source of truth,
> the database never needs to rely on the possibly inconsistent state of data
> pages after a crash.
>
> After a crash, recovery uses the WAL to restore consistency by replaying the
> log from the last known checkpoint. The recovery process scans the log,
> identifies transactions that were committed (their commit records are
> present) and re-applies their changes to the data pages (redo), while
> discarding or rolling back the effects of transactions that were not
> committed (undo). This replay is done in log order, ensuring that the final
> state reflects exactly the set of committed transactions, regardless of which
> data pages were partially written before the crash. The result is that the
> database returns to a consistent, durable state without losing any
> acknowledged commits.

**Generous — frontier/Terra**

> A write-ahead log (WAL) records database changes in durable storage before the
> corresponding data pages are written to disk. Its key ordering invariant is:
> **the log record describing a change, including the transaction’s commit
> record, must reach stable storage before any affected data page or committed
> transaction outcome is allowed to become durable**. Log records typically
> contain enough information to redo a change and, for uncommitted work, undo
> it. This lets the system safely defer writing modified pages for performance
> while retaining a durable history of what happened.
>
> After a crash, recovery reads the log to determine which transactions
> committed and which did not. It **redos** logged updates as needed so that all
> committed transactions’ effects are present, even if their data pages had not
> yet been written before the crash. It then **undos** effects of transactions
> that lacked a durable commit record, restoring atomicity. The result is a
> database state reflecting committed work only, while preserving durability
> for transactions whose commits were safely logged.

**Tight — standard/Gemini Flash Lite**

> I have no authorized memory or external evidence available to answer your
> request.

This is non-empty but not useful. The floor proof checks metering and routing,
not semantic resolution, so the answer is preserved rather than relabelled as
successful work.

**Impossible — refused**

No final answer was produced. The answer node failed with `BudgetRefused` before
any provider or model was selected.

## Jaeger Evidence

The generous run reached Terra. Jaeger shows the recorded hierarchy and the
selected provider-call attributes:

![Jaeger hierarchy for the generous frontier run](proofs/evidence/part1-jaeger-frontier-hierarchy.jpg)

![Jaeger cost attributes for the Terra provider call](proofs/evidence/part1-jaeger-frontier-cost.jpg)

The independent p4 run provided a second backend check: trace
`ce2319cda44857f08cca20c3df5ee11e` returned all 10 spans with hierarchy
`run → agent loop → plan/node → provider call`; its Terra span reported 236
input tokens, 195 output tokens, and `$0.00351500`, exactly matching the ledger.
No prompt or completion attributes reached Jaeger.

## Honest Trace Limitation

The journal records a strict event order but does not timestamp every event.
The exporter anchors its synthetic clock to a real provider-call timestamp and
places otherwise unmeasured planner, loop, and node spans in sequence order.
Consequently, these traces are reliable for hierarchy, attribution, token use,
cost, and refusal visibility, but their non-provider durations are not reliable
planner or node latency measurements. Local Jaeger also uses in-memory storage,
so the recorded IDs become historical references after the container stops.

## Reproduce

Start Jaeger and the paid gateway with content capture disabled:

```bash
cd ../glc_v4
docker compose -f docker-compose.observability.yml up -d
GLC_OTEL_CAPTURE_CONTENT=0 S15_OTEL_CAPTURE_CONTENT=0 uv run python -c \
  'from glc.routing.core import LIMITS; LIMITS["openrouter"]["cooldown"] = 0; import uvicorn; uvicorn.run("glc.main:app", host="127.0.0.1", port=8111)'
```

From S15Code, reproduce the four-run capture:

```bash
uv run python proofs/p2_budget_holds.py \
  --task "Explain how a write-ahead log enables crash recovery, including the ordering invariant and what recovery does after a crash. Answer in two concise paragraphs." \
  --config-dir proofs/config/incident_triage_latest_20260802 \
  --budget 0.001 --principal you/incident-triage-part1 \
  --base-url http://127.0.0.1:8111 \
  --otel-endpoint http://127.0.0.1:4318/v1/traces \
  --label incident_triage_part1
```

The other four proof commands are the Part 2 p1 command and Part 3 p3 command
in README, plus:

```bash
uv run python proofs/p4_trace_export.py \
  --task "Explain how a write-ahead log enables crash recovery, including the ordering invariant and what recovery does after a crash. Answer in two concise paragraphs." \
  --config-dir proofs/config/incident_triage_latest_20260802 \
  --budget 0.083 --principal you/incident-triage-part1 \
  --base-url http://127.0.0.1:8111 \
  --otel-endpoint http://127.0.0.1:4318/v1/traces \
  --label incident_triage_part1

uv run python proofs/p7_cross_model_ladder.py \
  --task "Explain how a write-ahead log enables crash recovery, including the ordering invariant and what recovery does after a crash. Answer in two concise paragraphs." \
  --config-dir proofs/config/incident_triage_latest_20260802 \
  --budget 0.083 --principal you/incident-triage-part1 \
  --base-url http://127.0.0.1:8111 \
  --label incident_triage_part1
```

The machine-readable p2 artifact is
`proofs/out/p2_budget_holds_incident_triage_part1.json`. It is intentionally
gitignored because it contains full answers, event payloads, ledger rows, and
backend trace records.
