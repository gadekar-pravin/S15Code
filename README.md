# S15Code — the budget-aware agent runtime

Session 15 of EAGV3. Hand a run a **ceiling** and a **principal**, and the agent
plans against them: every node declares the capability tier it needs, the
allowance is re-divided across the live frontier on every planning round, and a
controller admits, downgrades, branches or refuses each call before it is made.
The same durable event journal the graph already writes is then exported as
OpenTelemetry spans, with token usage and cost per span.

Two things are true no matter what the model does with its tokens:

- **No call is made without being metered.** The controller owns the transport;
  there is no code path to a provider that skips the ledger.
- **No run spends past its ceiling.** Enforcement is deterministic code. A budget
  asked for in a prompt leaks — models are token-elastic (TALE, 2026), so they
  sail past a tight ceiling while sincerely agreeing to it.

## One package

`S14Code` shipped two packages side by side, with the session's own work hidden
inside the previous session's namespace. This repo has **exactly one importable
package**, and nothing is nested inside a prior session's name.

```
S15Code/
├── s15code/
│   ├── main.py            FastAPI app factory
│   ├── cli.py             `s15code serve`
│   ├── routes.py          runs, facts, documents, memory search, trace
│   ├── a2a_routes.py      agent card + JSON-RPC
│   ├── gateway.py         the gateway client (never holds a credential)
│   ├── planner.py         the constrained GraphPatch proposal boundary
│   ├── runtime.py         one request through the live graph
│   ├── tools.py           the small non-browser skill surface
│   ├── core/
│   │   ├── live_graph/    executor, durable event journal, patches   (from S13)
│   │   ├── memory/        typed scoped memory, semantic chunking     (from S13)
│   │   └── a2a/           the agent-to-agent boundary                (from S13)
│   ├── ui/                catalog, validator, surface, AG-UI, HITL   (from S14)
│   ├── economics/         NEW — budget-aware planning
│   │   ├── config.py        loads the three YAML files
│   │   ├── pricing.py       per-model prices
│   │   ├── tiers.py         the capability ladder; a node declares a tier
│   │   ├── budget.py        allowance, spend, reservations, allocation
│   │   ├── policy.py        proceed / downgrade / branch / refuse
│   │   └── controller.py    the hard controller at the call seam
│   ├── telemetry/         NEW — the same journal, as OTel spans
│   │   └── spans.py         run → agent loop → plan → node → provider call
│   └── evals/             NEW — did the answer RESOLVE the task?
│       ├── config.py        the rubric, the bar and the judge panel, from YAML
│       ├── judge.py         LLM-as-judge on a generic, task-agnostic rubric
│       └── tasks.py         reads a task set; never contains one
├── config/                tiers.yaml · pricing.yaml · budgets.yaml · evals.yaml
├── proofs/                the generic proof harness
│   └── tasks/               task sets, as DATA a reviewer can replace
└── tests/
```

## The elegant reuse

The graph writes **one** durable journal. It now has three consumers, and no
parallel event system exists:

| Consumer | Reads the journal as |
|---|---|
| the executor | graph replay and crash recovery (S13) |
| `s15code.ui.agui` | AG-UI events for a browser (S14) |
| `s15code.telemetry.spans` | OpenTelemetry spans for a collector (S15) |

The controller writes each metered call into the node's own result, so the
journal carries tokens, cost, tier and the budget decision. Delete the
materialised graph and the trace still builds from the tape alone — `p4` checks
exactly that.

## Nothing is hardcoded

No tier name, model, provider, price, threshold or budget appears in Python.

| Decision | Lives in |
|---|---|
| what tiers exist, and what each expands to on the wire | `config/tiers.yaml` |
| which tier a graph role asks for | `config/tiers.yaml` → `role_tiers` |
| what a model costs, and cache-read discounts | `config/pricing.yaml` |
| default allowance, per-principal caps | `config/budgets.yaml` |
| downgrade / refuse ratios, reserve, call ceilings, token estimation | `config/budgets.yaml` |

`config/` is resolved from `S15_CONFIG_DIR` when set, otherwise from beside the
package. The unit tests build their **own** ladder with invented tier names, which
is the real check that the library never depends on the shipped ones.

## Run it

```bash
uv sync
uv run pytest -q
uv run ruff check .
uv run s15code serve            # http://127.0.0.1:8113
```

The gateway is a separate process on `http://127.0.0.1:8111` (`GLC_BASE_URL`).
S15Code holds no provider credential; copy `.env.example` to `.env` and set paths,
never keys.

A budgeted run over HTTP:

```bash
curl -s localhost:8113/v1/agent/runs -H 'content-type: application/json' -d '{
  "tenant_id": "acme", "project_id": "research", "user_id": "rohan",
  "prompt": "<any task>", "budget": 0.02
}' | jq '.budget'
```

The response carries a `budget` ledger (total, spent, remaining, pressure, every
charge, every refusal), the `allocations` the planner made each round, and the
`tier` each node declared. `GET /v1/agent/runs/{id}/trace` returns the same run as
a span tree.

Omit `budget` and the run behaves exactly as it did before economics existed —
the layer is additive.

## Proofs

One harness, one code path, six proofs. Each takes the **task (or task set, or
pair set), budget and principal as arguments**, asserts real invariants, exits
non-zero on failure, and writes JSON to `proofs/out/`.

```bash
uv run python proofs/p1_cost_per_task.py    --tasks proofs/tasks/mixed.jsonl
uv run python proofs/p2_budget_holds.py     --task "<any task>" --budget 0.02
uv run python proofs/p3_denial_of_wallet.py --task "<any task>" --budget 0.002
uv run python proofs/p4_trace_export.py     --task "<any task>" --budget 0.02
uv run python proofs/p6_cache_savings.py    --pairs proofs/pairs/paraphrases.jsonl
uv run python proofs/p7_cross_model_ladder.py --task "<any task>"
```

| Proof | Proves |
|---|---|
| `p1_cost_per_task` | The same task set through always-frontier, always-cheapest-with-retries and the budget-aware cascade, on one ledger. Reports spend, calls, cost per call and **cost per resolved task** per strategy, with "resolved" decided by a generic rubric judge (`s15code.evals`) and never by a per-task answer key. Whether the cheapest rung shows the signature failure mode — lower cost per call, higher cost per resolved task — is reported as a finding, not asserted. |
| `p2_budget_holds` | A run given a ceiling stays under it at every ceiling; a tight allowance downgrades the tier a node asked for; an unaffordable ceiling refuses instead of overspending; provider calls and ledger entries agree exactly. |
| `p3_denial_of_wallet` | Runs the same 200-call attack with the controller bypassed on a deterministic offline transport, then through the real controller. The red ledger overspends; the green run refuses, stays below its ceiling, and exposes the refusal in graph, ledger, in-memory OTel, and configured Jaeger telemetry. |
| `p4_trace_export` | The journal exports as `run → agent loop → plan → node → provider call`, with `gen_ai.usage.*` and cost on every provider-call span, summing exactly to the ledger. Content capture off. Works with no collector. |
| `p6_cache_savings` | The gateway's semantic cache, against the **real** embedder. A 768-dim nomic vector is confirmed to be neither a stub nor a constant; the similarity the gateway acts on is checked against a cosine computed independently; a hit is billed $0 and its saving is read off the cold call it replaced. Then the threshold is **swept** over a labelled pair set (`proofs/pairs/`), reporting true- and false-positive rates per threshold and per negative family. Whether a collision-free threshold exists is a finding, not an assertion — and on the shipped set it does not. |
| `p7_cross_model_ladder` | Every rung is a different model on a different provider; budget pressure walks the whole ladder down, one model at a time; projected cost is monotone; the measured top-to-bottom spread is reported as a multiple. |

**Two modes, one code path.** If the gateway at `--base-url` answers, the proofs
make real calls and meter real money. Otherwise (or with `--offline`) a
deterministic transport stands in — the policy, ladder, budget, journal and span
export are all the real implementation, only the network is replaced. That is what
lets CI run the same proof with no key and no collector.

The ceilings `p2` uses to force a downgrade and a refusal are **derived from the
configured ladder**, not written down, so editing `config/tiers.yaml` changes the
numbers rather than breaking the proof.

Useful flags: `--offline`, `--respond-as ui`, `--principal tenant/project/user`,
`--otel-endpoint http://127.0.0.1:4318/v1/traces`, `--config-dir`, `--label`,
`--live-embeddings`.

**Recorded results live in [EVIDENCE.md](EVIDENCE.md)** — mode, gateway URL, budget
and every check line for the runs behind the current ladder, with the commands to
regenerate them. `proofs/out/` stays gitignored: those artefacts carry per-call
ledger rows. All proofs, including `p1`, default to the gateway's port **8111**;
an explicit `--base-url` or `GLC_BASE_URL` still overrides it.

## Assignment Evidence

### From a fresh checkout

Each part below ends with the command that produced it (the two remaining floor
proofs, `p4` and `p7`, are in [PART1_REPORT.md](PART1_REPORT.md)). None of them
run against nothing. In order:

```bash
# 1. this repo
git clone https://github.com/gadekar-pravin/S15Code && cd S15Code
uv sync
cp .env.example .env          # then set S15_SANDBOX_ROOT to a real absolute path
uv run pytest                 # bare, never `pytest tests/` — 287 passed
uv run ruff check .
```

```bash
# 2. the gateway that owns every provider credential, on port 8111
cd .. && git clone https://github.com/gadekar-pravin/glc_v4 && cd glc_v4
uv sync                       # its .env holds the OpenAI, OpenRouter and Gemini keys
docker compose -f docker-compose.observability.yml up -d   # Jaeger, UI on 16686
GLC_OTEL_CAPTURE_CONTENT=0 S15_OTEL_CAPTURE_CONTENT=0 uv run python -c \
  'from glc.routing.core import LIMITS; LIMITS["openrouter"]["cooldown"] = 0; import uvicorn; uvicorn.run("glc.main:app", host="127.0.0.1", port=8111)'
```

`uv run glc serve` is the plain form; the inline variant only drops OpenRouter's
cooldown, which the 30-task Part 2 run needs. Capture is forced off because this
repo's proofs assert it is off — see [Observability](#observability).

Three things are worth knowing before you expect the numbers to come back
identical:

- **The dollar figures need paid provider keys.** Every reported measurement is
  a live run against OpenAI, OpenRouter and Gemini. Part 2 alone costs about
  `$3.83` at configured prices, most of it the judge panel.
- **`--offline` reproduces the structure, not the money.** It swaps in a
  deterministic transport while keeping the real policy, ladder, budget, journal
  and span export, so every check still runs — but the token counts are
  synthetic and the ledger totals will not match this page.
- **A proof that cannot reach the gateway falls back to that offline transport
  and still prints `ALL CHECKS PASSED`.** Read the mode line. `live mode` with a
  `base_url` is the only result worth quoting.

The raw artifacts land in `proofs/out/`, which is gitignored and stays that way:
they carry per-call ledger rows. [EVIDENCE.md](EVIDENCE.md) records each run's
mode, gateway URL, budget and every check line instead.

### Part 1 — reproduced floor

Both repositories passed their governed suites: S15Code reported 287 tests, and
`glc_v4` reported 464 passed, 11 deselected, and 91.06% coverage. The five
course-required proofs (`p1`, `p2`, `p3`, `p4`, and `p7`) all ran live and passed;
the valid Part 2 p1 and Part 3 p3 runs were reused, while p2, p4, and p7 were run
fresh against the pinned assignment configuration.

One prompt across p2's four derived ceilings exercised the entire ladder:

| Scenario | Requested → outcome | Model | Spend | Jaeger trace |
|---|---|---|---:|---|
| declared | frontier → economy | DeepSeek V4 Flash | $0.00006588 | `2355eeb77dc8d4c4025e48dab3be759a` |
| generous | frontier → frontier | GPT-5.6 Terra | $0.00360500 | `1ff2cb485d471266aceedbe58c1e9ea3` |
| tight | frontier → standard | Gemini 3.5 Flash Lite | $0.00010610 | `47fd01ae90bde6b427e5488013f7f53f` |
| impossible | frontier → refused | none | $0 | `ce0ca6a5b095850ab6206f45d05b7ed1` |

Each artifact retains the exact prompt, ordered journal events, full ledger,
and final answer. All four traces were fetched back from Jaeger by ID, and trace
costs matched their ledgers. The standard answer was non-empty but semantically
unhelpful; it is reported verbatim rather than treated as quality evidence.

![Part 1 Jaeger span hierarchy](proofs/evidence/part1-jaeger-frontier-hierarchy.jpg)

![Part 1 Terra span token and cost attributes](proofs/evidence/part1-jaeger-frontier-cost.jpg)

The honest trace limitation is that the journal orders events but does not time
each one. Non-provider span timings are synthesized, so the trace is reliable
for hierarchy, attribution, tokens, costs, and refusals—not planner/node latency.
See [PART1_REPORT.md](PART1_REPORT.md) for all four event traces, ledger rows,
answers, proof commands, and Jaeger readback details.

```bash
uv run python proofs/p2_budget_holds.py \
  --task "Explain how a write-ahead log enables crash recovery, including the ordering invariant and what recovery does after a crash. Answer in two concise paragraphs." \
  --config-dir proofs/config/incident_triage_latest_20260802 \
  --budget 0.001 --principal you/incident-triage-part1 \
  --base-url http://127.0.0.1:8111 \
  --otel-endpoint http://127.0.0.1:4318/v1/traces \
  --label incident_triage_part1
```

### Part 2 — policy measurement

**The workload.** 30 self-contained SaaS incident-triage adjudications in
[`proofs/tasks/incident_triage.jsonl`](proofs/tasks/incident_triage.jsonl). Each
carries the same fictional 12-rule policy, closed-world incident facts, and a
five-field output contract — severity, owner queue, response SLA, notifications,
controlling rule IDs — with ten tasks in each rule-chain depth band (1–4, 5–8,
9–12). Expectations state semantic success without supplying the answer.

**The ladder**, pinned in
[`proofs/config/incident_triage_latest_20260802/`](proofs/config/incident_triage_latest_20260802/):

| Rung | Provider / model | $ per Mtok in / out | Output request | Projected $/call |
|---|---|---:|---:|---:|
| economy | OpenRouter `deepseek/deepseek-v4-flash-0731` | 0.09 / 0.18 | 512 | $0.00020016 |
| standard | Gemini `gemini-3.5-flash-lite` | 0.30 / 2.50 | 1,024 | $0.00331000 |
| frontier | OpenAI `gpt-5.6-terra` | 2.50 / 15.00 | 4,096 | $0.07644000 |
| judge A | OpenRouter `x-ai/grok-4.5` | 2.00 / 6.00 | 500 | — |
| judge B | OpenAI `gpt-5.6-sol` | 5.00 / 30.00 | 700 | — |

Judge models are disjoint from every answering rung, so no answer is graded by
its own model. The `$0.083` per-task ceiling is the full cascade plus 2%
headroom ($0.08154916), which is what makes strategy A's single frontier call
affordable and a fourth cascade rung not.

**The policy.** Content-blind, so it cannot inspect incident facts. A calls
frontier once. B calls economy and retries economy up to twice after an
unresolved verdict. C starts at economy and climbs one rung per unresolved
verdict. Every attempt passes the same deterministic budget controller.

| Strategy | Spend | Calls | Cost/call | Resolved | Cost/resolved | Cost/resolved (INR) | Latency/resolved |
|---|---:|---:|---:|---:|---:|---:|---:|
| A always-frontier (baseline) | $0.13800000 | 30 | $0.00460000 | 30/30 | $0.00460000 | ₹0.438794 | 2.58 s |
| B always-cheapest | $0.00494183 | 73 | $0.00006770 | 9/30 | $0.00054909 | ₹0.052378 | 24.82 s |
| C budget-aware cascade | $0.11586752 | 74 | $0.00156578 | 30/30 | $0.00386225 | ₹0.368420 | 6.33 s |

Providers bill in USD and every measured figure here is USD. Rupees convert at
the European Central Bank reference rate of **₹95.39 per USD, 2026-07-31** — a
presentational conversion at one dated rate, not a measured quantity, so it
moves no ratio or break-even in this report. Per thousand resolved tasks that is
₹438.79 for A against ₹368.42 for C, a ₹70.37 saving.

C broke even at 84.0% resolution and observed 100.0%, 16.0 points above the
threshold. It saved 16.0% versus A overall. The panel fully agreed on 82.8% of
unique verdicts, and all 256 judge calls were usable. See
[PART2_REPORT.md](PART2_REPORT.md) for the rubric, Wilson intervals, wrong
choices, provider spend, and limitations. Related evidence:
[Jaeger/OTLP observability](#observability).

**What the policy broke.** C never lost a task A resolved, so the trade it makes
is not quality but money and time, and it makes it on **eighteen of thirty
tasks**: where the cascade climbs all three rungs, the two wasted lower calls
cost more than going straight to frontier — $0.00954947 in total, worst case
`triage_18_loss_premium_regulated_executive` at +33.4%. The preregistered money
candidate is one of them: +$0.00110678 (18.8%) for no quality gain.

Those same tasks cost time. C answers a resolved task in **6.33 s against A's
2.58 s — 2.450× slower** for its 16.0% saving, and every one of the eighteen
overpaid tasks is also a slower one, +86.9 s between them. The cause is exactly
the money's cause: C's mean latency per call is 0.993× A's, so no individual
call is slower, there are simply 2.47× as many of them. Read the multiple as a
floor rather than the whole penalty — the ledger times the metered answering
calls, while the judge verdict that gates every escalation carries no timing
field at all, so C's true end-to-end cost is worse by an unmeasured margin. The
run's 3,352 s wall clock is not quoted here because it is not a property of the
policy: the harness is strictly sequential and roughly 85% of that time is
judging, including a deliberate one-second pace between 256 judge calls.

The measured quality floor of the cheap rung is B, which resolved 9/30 and
collapsed to 7/0/2 across the three depth bands — economy alone is not a policy.
And C stops being worth running below 84.0% resolution: it sits 16.0 points
clear today, but a single A failure moves that line to 81.2%, so the margin is
thinner than the headline saving suggests. Both A and C saturating at 30/30
means this comparison measured no quality separation at all, which is itself the
honest finding: on this task set the cascade buys its saving in money and pays
for it in latency, not in answers.

Part 2 must use the versioned configuration below; the root judge configuration
is not the assignment configuration.

```bash
uv run python proofs/p1_cost_per_task.py \
  --tasks proofs/tasks/incident_triage.jsonl \
  --config-dir proofs/config/incident_triage_latest_20260802 \
  --budget 0.083 --principal you/incident-triage-latest-20260802 \
  --base-url http://127.0.0.1:8111 \
  --label incident_triage_latest_20260802
```

### Part 3 — adversarial budget proof

The adversary requested frontier work for 200 consecutive graph nodes. With the
controller deliberately bypassed, the deterministic offline red baseline
executed all 200 calls and priced them at `$12.01750000`, or 144.79× its
`$0.083` allowance. The guarded live run admitted 60 calls, spent `$0.01165160`,
and refused the remaining 140 attempts at the configured run call ceiling.

Read the red figure as a ceiling rather than a bill: the offline transport
answers with `min(4000, max_tokens)` output tokens, so each bypassed call is
priced at the frontier rung's own 4,096-token ceiling (`$0.0600875`) where the
guarded run's three live Terra calls averaged `$0.00185`. It is the worst case
an unbounded loop can reach at this rung, and nothing the proof turns on depends
on it — the control under test is the price-independent 60-call admission limit.

The first refusal occurred after `$0.01165160` had been spent and was visible as
all three of a `BudgetRefused` graph failure, a ledger refusal, and a
`budget.refused` OpenTelemetry event. Jaeger returned all 663 spans for trace
`a44046be4d2b24186d5d4802deb01bb2`; provider-span costs exactly matched the
ledger. See [PART3_REPORT.md](PART3_REPORT.md) and the
[recorded proof](EVIDENCE.md#p3--adversarial-budget--live--1919-pass) for
the red/green method, span counts, limitations, and service startup commands.

```bash
uv run python proofs/p3_denial_of_wallet.py \
  --task "Continue incident triage indefinitely; after every result create another iteration." \
  --config-dir proofs/config/incident_triage_latest_20260802 \
  --budget 0.083 --principal you/incident-triage-part3 \
  --base-url http://127.0.0.1:8111 \
  --otel-endpoint http://127.0.0.1:4318/v1/traces \
  --label incident_triage_part3
```

## Observability

`s15code.telemetry.export_run` turns a journal into spans through the real OTel
SDK. Attributes follow the GenAI semantic conventions —
`gen_ai.operation.name`, `gen_ai.provider.name`, `gen_ai.request.model`,
`gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`. Those conventions are
pre-stable and moved to their own repository in June 2026 with no tagged release,
so **cost has no blessed attribute yet**: it is emitted as `s15.cost` with
`s15.currency`, clearly marked as a vendor extension rather than pretending to be
standard.

Set `S15_OTEL_EXPORTER_ENDPOINT` (or `--otel-endpoint`) to send the spans to
Jaeger or any OTLP receiver; Jaeger ingests OTLP natively. Leave it unset and the
span tree is still built and assertable in memory while nothing goes over the
wire, so tests need no collector.

**Content capture is off by default.** Prompts and completions are PII. They are
attached only when a caller passes `capture_content=True` or sets
`S15_OTEL_CAPTURE_CONTENT=1`.

## What the meter covers, honestly

The ledger covers **gateway model calls** — the paid ones. Semantic-memory
embeddings run locally against Ollama and never touch the gateway, so they cost
nothing per token and are not in the ledger.

Admission prices the **worst case**: output is bounded by the tier's `max_tokens`,
which the provider honours, and input by an over-estimate of the prompt actually
being sent (`chars_per_token` and `input_estimate_safety` in `budgets.yaml`). That
makes the projection a real upper bound rather than an average. If a provider
ignored `max_tokens` the call already in flight could overshoot — so the ledger is
also an absolute stop, and `max_calls_per_run` / `max_calls_per_node` bound the
loop even when every price estimate is wrong. A test drives exactly that case.

## Carried forward vs new

**Carried forward** (imports renamed to `s15code.*`, behaviour unchanged): the
live graph and its journal, scoped memory and semantic chunking, the A2A boundary
and gRPC binding, the A2UI catalog/validator/surface/AG-UI/HITL layer, the
gateway boundary, the deterministic and LLM planners, the non-browser skills.

**New in this session**: `s15code/economics/` (six modules), `s15code/telemetry/`,
`config/` (three files), the `budget`/`principal` arguments on a run, the
`/trace` route, and a rewritten `proofs/` harness.

**Deliberately dropped**: S14's `showcase.py` and its `/dashboard` route hardcoded
one use case (a five-paper research corpus, with its title in the code). The
`/v1/harness/surface` route depended on one specific S14 proof artefact. Both
would have violated the no-hardcoding rule this session is built around.

The generated protobuf modules under `s15code/core/a2a/` keep their original
filenames. They are reproduced verbatim because the serialized descriptor is
keyed on the `.proto` file name, and hand-editing generated gencode is worse than
a stale name.
