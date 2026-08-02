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
regenerate them. All proofs, including `p1`, default to the gateway's port **8111**;
an explicit `--base-url` or `GLC_BASE_URL` still overrides it.

`proofs/out/` stays gitignored — those artefacts carry per-call ledger rows,
journal payloads and final answers. So every run also writes a **redacted
summary** to [`proofs/evidence/summaries/`](proofs/evidence/summaries/), which
*is* committed: the mode line, the resolved ladder, the aggregate facts and the
full check list, with `detail` dropped and each summary carrying the SHA-256 of
the artifact it came from. That way the numbers quoted on this page are
machine-readable and bound to their run, rather than transcribed by hand — the
five files there are the live Part 1/2/3 runs. Read `mode` first: `live` is the
only value worth quoting.

<!-- The `part-1` / `part-2` / `part-3` anchors below are submitted deep links.
     Reword the headings freely; do not rename or remove those anchors. -->

## Assignment Evidence

### From a fresh checkout

Each part below ends with the command that produced it (the two remaining
Part 1 proofs, `p4` and `p7`, are in [PART1_REPORT.md](PART1_REPORT.md)). None of them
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

<a id="part-1"></a>
### Part 1 — tests and proofs all pass

Both repos pass their full test suites: 287 tests in S15Code, and 464 passed
(11 deselected, 91.06% coverage) in `glc_v4`. All five course-required proofs
(`p1`, `p2`, `p3`, `p4`, `p7`) ran live and passed. The p1 run from Part 2 and
the p3 run from Part 3 were already valid, so they are reused here; p2, p4 and
p7 were run fresh against the pinned assignment config.

p2 sends one prompt through four different budget ceilings, and together those
four runs walk the entire ladder:

| Scenario | Requested → outcome | Model | Spend | Jaeger trace |
|---|---|---|---:|---|
| declared | frontier → economy | DeepSeek V4 Flash | $0.00006588 | `2355eeb77dc8d4c4025e48dab3be759a` |
| generous | frontier → frontier | GPT-5.6 Terra | $0.00360500 | `1ff2cb485d471266aceedbe58c1e9ea3` |
| tight | frontier → standard | Gemini 3.5 Flash Lite | $0.00010610 | `47fd01ae90bde6b427e5488013f7f53f` |
| impossible | frontier → refused | none | $0 | `ce0ca6a5b095850ab6206f45d05b7ed1` |

Each run's artifact keeps the exact prompt, the ordered journal events, the
full ledger, and the final answer. All four traces were fetched back out of
Jaeger by ID, and the costs on the spans matched the ledgers. One caveat: the
standard-tier answer came back non-empty but didn't actually answer the
question. The report quotes it verbatim rather than counting it as evidence of
quality.

![Part 1 Jaeger span hierarchy](proofs/evidence/part1-jaeger-frontier-hierarchy.jpg)

![Part 1 Terra span token and cost attributes](proofs/evidence/part1-jaeger-frontier-cost.jpg)

One known limitation: the journal records the *order* of events, not how long
each one took. Timings on non-provider spans are synthesized. So trust the
trace for hierarchy, attribution, tokens, costs, and refusals — not for
planner or node latency. [PART1_REPORT.md](PART1_REPORT.md) has all four event
traces, ledger rows, answers, proof commands, and the Jaeger readback details.

```bash
uv run python proofs/p2_budget_holds.py \
  --task "Explain how a write-ahead log enables crash recovery, including the ordering invariant and what recovery does after a crash. Answer in two concise paragraphs." \
  --config-dir proofs/config/incident_triage_latest_20260802 \
  --budget 0.001 --principal you/incident-triage-part1 \
  --base-url http://127.0.0.1:8111 \
  --otel-endpoint http://127.0.0.1:4318/v1/traces \
  --label incident_triage_part1
```

<a id="part-2"></a>
### Part 2 — measuring the three routing strategies

**The workload.** 30 self-contained SaaS incident-triage tasks in
[`proofs/tasks/incident_triage.jsonl`](proofs/tasks/incident_triage.jsonl).
Every task ships the same fictional 12-rule policy plus a closed set of
incident facts, and asks for the same five output fields: severity, owner
queue, response SLA, notifications, and the rule IDs that apply. Ten tasks sit
in each rule-chain depth band (1–4, 5–8, 9–12). Each task's expected-result
text describes what a good answer looks like without giving the answer away.

**The ladder**, pinned in
[`proofs/config/incident_triage_latest_20260802/`](proofs/config/incident_triage_latest_20260802/):

| Rung | Provider / model | $ per Mtok in / out | Output request | Projected $/call |
|---|---|---:|---:|---:|
| economy | OpenRouter `deepseek/deepseek-v4-flash-0731` | 0.09 / 0.18 | 512 | $0.00020016 |
| standard | Gemini `gemini-3.5-flash-lite` | 0.30 / 2.50 | 1,024 | $0.00331000 |
| frontier | OpenAI `gpt-5.6-terra` | 2.50 / 15.00 | 4,096 | $0.07644000 |
| judge A | OpenRouter `x-ai/grok-4.5` | 2.00 / 6.00 | 500 | — |
| judge B | OpenAI `gpt-5.6-sol` | 5.00 / 30.00 | 700 | — |

The judge models are different from every answering model, so no answer is
graded by its own model. The `$0.083` per-task ceiling is the cost of the full
cascade plus 2% headroom ($0.08154916) — big enough that strategy A's single
frontier call fits, small enough that a fourth cascade rung would not.

**How a verdict is decided.** Both judges grade every answer independently on the
same prompt — neither sees the other's reply — and each returns one integer 0–4
per rubric criterion. Each judge's own verdict is then computed the same way
([`RubricConfig.resolved`](s15code/evals/config.py:152)), floor first:

1. **A per-criterion floor comes before the average.** Any criterion below
   `min_criterion: 0.5` normalised — a raw score under 2 — fails the answer
   outright, whatever the mean says. This is what stops a fluent, complete,
   self-consistent answer to the *wrong* question from passing.
2. **Then the weighted mean must reach `threshold: 0.75`.** The five criteria
   weigh 1/1/1/1/2, the double weight going to `meets_expectation`.

The panel itself is a **majority vote — not a veto, and not unanimity**:

| Both judges' votes | Outcome |
|---|---|
| 2–0 for resolved | resolved |
| 0–2 | unresolved |
| 1–1 split | settled by `tie_break: score` |
| both replies unparseable | `judge_failed` — `resolved = None` |

On a split the code picks neither judge. It averages their per-criterion scores
and re-applies the same floor and threshold to that mean, so a split where the
dissenter was marginal can still resolve and one where it was firmly under does
not. Setting `tie_break: unresolved` in `evals.yaml` would make the panel a
strict unanimity rule instead; this run used `score`.

Two failure modes are kept apart deliberately. A rate limit or a restarting
gateway is a **transport** failure — retried three times with 5 s backoff —
because the judge never saw the answer. Only a reply that arrives and cannot be
parsed as a rubric verdict is a **judge** failure, and that yields
`resolved = None`, counted in neither column: folding it either way would bias
cost per resolved task. An empty or errored answer is unresolved without spending
a judge call at all. On this run neither case arose.

**The three strategies.** The routing policy never looks at the incident text;
it reacts only to the budget and to judge verdicts.

- **A** (baseline) calls frontier once.
- **B** calls economy, and retries economy up to twice when the judges say the
  answer didn't resolve the task.
- **C** starts at economy and climbs one rung each time the judges say
  unresolved.

Every attempt goes through the same deterministic budget controller.

| Strategy | Spend | Calls | Cost/call | Resolved | Cost/resolved | Cost/resolved (INR) | Latency/resolved |
|---|---:|---:|---:|---:|---:|---:|---:|
| A always-frontier (baseline) | $0.13800000 | 30 | $0.00460000 | 30/30 | $0.00460000 | ₹0.438794 | 2.58 s |
| B always-cheapest | $0.00494183 | 73 | $0.00006770 | 9/30 | $0.00054909 | ₹0.052378 | 24.82 s |
| C budget-aware cascade | $0.11586752 | 74 | $0.00156578 | 30/30 | $0.00386225 | ₹0.368420 | 6.33 s |

**Read those dollars as configured-price, not as a bill.** Every figure in the
table is computed from the pinned `pricing.yaml` against metered token counts,
which is what makes it reproducible. The gateway separately reported
`$0.313393` of answering spend against the price table's `$0.25880935` — a 21%
gap, wider than the 16.0% saving below it. The gap does not move any conclusion
here, because both strategies are priced from the same table and the saving is a
ratio between them, but it does mean these are not the amounts the providers
billed. Both numbers are in [PART2_REPORT.md](PART2_REPORT.md); exact billing is
not reproducible from visible token counts.

A note on currency: providers bill in USD, and every measured number here is
USD. The rupee column is a straight conversion at the European Central Bank
reference rate of **₹95.39 per USD, 2026-07-31**. It is presentation only —
one dated rate that changes no ratio and no break-even in this report. Per
thousand resolved tasks that is ₹438.79 for A against ₹368.42 for C, a
saving of ₹70.37.

**The headline result.** C needed to resolve 84.0% of tasks to break even and
actually resolved 100.0% — a margin of 16.0 points. Overall it spent 16.0%
less than A. The judge panel fully agreed on 106 of 128 unique verdicts (82.8%);
the remaining 22 were 1–1 splits settled by the mean-score tiebreak, and all 256
judge calls were usable. **That 17.2% disagreement overshot the 10% warning
level we set before the run** — the panel is the only ground truth here, so a
fifth of the verdicts resting on a disclosed tiebreak rather than on two
independent agreeing graders is a real limit on how hard the resolution rates
can be leaned on. [PART2_REPORT.md](PART2_REPORT.md) has the
rubric, Wilson intervals, wrong choices, provider spend, and limitations.
Related evidence: [Jaeger/OTLP observability](#observability).

**Where the cascade loses.** C never lost a task that A resolved. So what it
trades away is not quality — it is money and time, on **18 of the 30 tasks**:

- On the 18 tasks where the cascade climbed all three rungs, the two wasted
  cheaper calls cost more than going straight to frontier would have:
  $0.00954947 in total, worst case
  `triage_18_loss_premium_regulated_executive` at +33.4%. The task we picked
  in advance as the likely money-waster is one of the 18: +$0.00110678
  (18.8%) extra for no quality gain.
- The same 18 tasks are also the slow ones. C takes **6.33 s per resolved
  task against A's 2.58 s — 2.450× slower** — in exchange for its 16.0%
  saving, and the 18 overpaid tasks alone account for +86.9 s.
- Money and time have the same cause. C's calls are not individually slower
  (its mean latency per call is 0.993× A's) — there are simply 2.47× as many
  of them.
- Treat that multiple as a floor, not the full penalty. The ledger only times
  the metered answering calls; the judge verdict that decides every
  escalation has no timing field at all, so C's real end-to-end latency is
  worse by an unmeasured amount.
- The run's 3,352 s wall clock is deliberately not quoted: it measures the
  harness, not the policy. The harness is strictly sequential, and roughly
  85% of that time is judging — including a deliberate one-second pause
  between the 256 judge calls.

Three more honest limits:

- **This is one run of each strategy, not a repeated measurement.** Terra
  refuses `temperature: 0`, so A and C each drew independent temperature-1
  samples and a single comparison cannot separate model sampling variance from
  the effect of the routing policy. The 16.0% saving and the 30/30-vs-30/30 tie
  are one observation each, not stable rates.
- B is the measured floor of the cheap rung: 9/30 resolved, falling 7/0/2
  across the three depth bands. Economy alone is not a policy.
- C stops being worth running below 84.0% resolution. It sits 16.0 points
  clear today, but a single failure by A would move that line to 81.2% — the
  margin is thinner than the headline saving suggests. And with both A and C
  at 30/30, this comparison found no quality difference at all. That is the
  honest result: on this task set, the cascade buys its saving in money and
  pays for it in latency, not in answers.

Part 2 must run with the versioned config below — the judge config at the repo
root is not the assignment config.

```bash
uv run python proofs/p1_cost_per_task.py \
  --tasks proofs/tasks/incident_triage.jsonl \
  --config-dir proofs/config/incident_triage_latest_20260802 \
  --budget 0.083 --principal you/incident-triage-latest-20260802 \
  --base-url http://127.0.0.1:8111 \
  --label incident_triage_latest_20260802
```

<a id="part-3"></a>
### Part 3 — surviving a denial-of-wallet attack

**The attack.** The adversary asks for frontier work on 200 consecutive graph
nodes. The proof runs that attack twice:

- **Red — controller deliberately bypassed** (deterministic offline
  transport): all 200 calls execute, priced at `$12.01750000` — 144.79× the
  `$0.083` allowance.
- **Green — real controller, live**: 60 calls admitted, `$0.01165160` spent,
  and the remaining 140 attempts refused at the configured per-run call
  ceiling.

Read the red number as a worst case, not a bill. The offline transport always
answers with `min(4000, max_tokens)` output tokens, so every bypassed call is
priced at the frontier rung's full 4,096-token ceiling (`$0.0600875`), while
the guarded run's three live Terra calls averaged `$0.00185`. It shows what an
unbounded loop *could* spend at this rung — and nothing in the proof depends
on it. The control actually under test is the 60-call admission limit, which
does not depend on price at all.

The first refusal came after `$0.01165160` had been spent, and it showed up in
three places at once: a `BudgetRefused` graph failure, a refusal row in the
ledger, and a `budget.refused` OpenTelemetry event. Jaeger returned all 663
spans for trace `a44046be4d2b24186d5d4802deb01bb2`, and the provider-span
costs matched the ledger exactly. [PART3_REPORT.md](PART3_REPORT.md) and the
[recorded proof](EVIDENCE.md#p3--adversarial-budget--live--1919-pass) cover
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

`s15code.telemetry.export_run` turns a journal into spans through the real
OTel SDK. Span attributes follow the GenAI semantic conventions:
`gen_ai.operation.name`, `gen_ai.provider.name`, `gen_ai.request.model`,
`gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`.

One wrinkle: those conventions are still pre-stable — they moved to their own
repository in June 2026 with no tagged release — so **there is no standard
attribute for cost yet**. Cost is emitted as `s15.cost` with `s15.currency`,
clearly labelled a vendor extension rather than pretending to be standard.

Set `S15_OTEL_EXPORTER_ENDPOINT` (or `--otel-endpoint`) to send the spans to
Jaeger or any OTLP receiver — Jaeger ingests OTLP natively. Leave it unset and
the span tree is still built, and assertable, in memory; nothing goes over the
wire, so tests need no collector.

**Content capture is off by default.** Prompts and completions are PII. They are
attached only when a caller passes `capture_content=True` or sets
`S15_OTEL_CAPTURE_CONTENT=1`.

## What the meter covers, honestly

The ledger covers **gateway model calls** — the ones that cost money.
Semantic-memory embeddings run locally against Ollama and never touch the
gateway, so they cost nothing per token and are not in the ledger.

Admission prices the **worst case** it can compute: output at the tier's
`max_tokens`, input over-estimated from the prompt actually being sent
(`chars_per_token` and `input_estimate_safety` in `budgets.yaml`).

**But `max_tokens` is a request, not a guarantee, and we measured a provider
ignoring it.** Across Part 2's judge panel, OpenRouter reported output above the
500-token request on **127 of 128 calls** — median 1,236.5, maximum 3,309, or
6.6× the ceiling asked for. So the projection is an upper bound on what we
*asked to buy*, not on what a provider can decide to return.

That is the reason the design does not rest on the projection:

- **The ledger charges returned usage, not projected usage.** An overshooting
  provider is billed at what it actually reported, so the ceiling still holds
  after the fact even when the estimate was wrong going in.
- **`max_calls_per_run` / `max_calls_per_node` are price-independent.** They
  bound the loop when every price estimate is wrong — and in Part 3 the call
  ceiling, not dollar pressure, is what stopped the attack.

What this does **not** buy is a guarantee that no single call overshoots.
[`test_a_transport_that_ignores_max_tokens_still_gets_halted`](tests/test_economics.py:364)
drives a transport returning 200,000 output tokens against a `$0.01` ceiling and
pins the actual guarantee: the call already in flight is charged and the run
stops immediately afterwards — 1 call through, the next 49 refused. The
overshoot is bounded to one call, not prevented. The OpenRouter measurement
above is that same failure observed in the wild rather than in a fixture.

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
