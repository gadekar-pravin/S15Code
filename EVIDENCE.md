# Evidence — live routing, budgets, and traces

Contains live evidence recorded **2026-08-01** and **2026-08-02** against a
`glc_v4` gateway at `http://127.0.0.1:8111`; each section identifies the run it
uses and whether that run is current assignment evidence or historical context.

This file exists because `proofs/out/` is gitignored and stays that way: those JSON
artefacts carry per-call ledger rows, which the workspace rules place on the
never-commit list. What is reproducible from a proof is its *configuration and its
checks*, so that is what is recorded here — with the commands to regenerate the raw
JSON yourself.

Everything below is prose written by hand. The machine-readable form of the same
runs is committed in [`proofs/evidence/summaries/`](proofs/evidence/summaries/) —
the same payload with `detail` dropped, each file carrying the SHA-256 of the
artifact it was derived from. Prefer those when you want to check a number rather
than read about one.

**Read the mode line before believing any number below.** Every proof falls back to
a deterministic simulated transport when the gateway is unreachable, and still
prints `ALL CHECKS PASSED`. A run that proved nothing looks identical to one that
worked, except for the header. Every result here is marked `live mode` with the
`base_url` it used, and was checked.

Related commits: `7064eb9` (S15Code, this repo) and `f6dae43` (glc_v4).

---

## Part 1 assignment floor — valid versioned evidence

Recorded **2026-08-02** against the live gateway and local Jaeger, using
`proofs/config/incident_triage_latest_20260802/`. Assignment conclusions use
this pinned snapshot, not the mutable root judge configuration.

| Proof | Mode | Checks | Assignment record |
|---|---:|---:|---|
| `p1_cost_per_task` | live | 9/9 | valid Grok 4.5 / GPT-5.6 Sol Part 2 run |
| `p2_budget_holds` | live | 13/13 | four fresh runs, four Jaeger readbacks |
| `p3_denial_of_wallet` | live | 19/19 | valid Part 3 run, 663 backend spans |
| `p4_trace_export` | live | 15/15 | fresh trace `ce2319cda44857f08cca20c3df5ee11e` |
| `p7_cross_model_ladder` | live | 10/10 | fresh DeepSeek/Gemini/Terra ladder |

The fresh p2 run captured every requested and served tier, exact model, ordered
event, ledger row, final answer, and trace ID. Its declared, generous, tight,
and impossible scenarios spent `$0.00006588`, `$0.00360500`, `$0.00010610`, and
`$0` respectively. The fresh p7, on the **pinned** ladder, measured a 65.18×
top-to-bottom call-cost spread; the 11.85× figure further down this file is the
superseded 2026-08-01 run on the **root** ladder and is not comparable. The two
fresh Jaeger proofs found no prompt or completion content.

See [PART1_REPORT.md](PART1_REPORT.md) for the full captures, screenshots,
commands, and the limitation that non-provider span timings are synthesized
from journal sequence rather than measured timestamps.

Sections below state their status individually. The assignment-specific Part 3
section remains valid 2026-08-02 evidence; the frontier-migration material and
the GLM-judged p1 runs are preserved as 2026-08-01 historical context.

---

## What changed, and why there is new evidence at all

The frontier rung pointed at `github / openai/gpt-4.1`. GitHub Models entered its
retirement brownout and that endpoint now answers **HTTP 410
`github_models_retirement_brownout`**. A dead top rung takes `p1`, `p3`, `p7` and
`p2`'s generous case with it.

The rung is now `openai / gpt-5.6-terra`, reached through a new OpenAI provider in
glc_v4 — `openai` was previously only ever a *vendor prefix on someone else's model
name* in that repo (`openai/gpt-oss-120b` is served by Groq), never a provider.

### Current OpenAI list rates

| model | input $/Mtok | output $/Mtok |
|---|---|---|
| `gpt-5.6-luna` | 1.00 | 6.00 |
| **`gpt-5.6-terra`** | **2.50** | **15.00** |
| `gpt-5.6-sol` | 5.00 | 30.00 |

These are OpenAI's standard API list prices, checked on 2026-08-02 against the
[official model page](https://developers.openai.com/api/docs/models/gpt-5.6-terra).
The pinned incident-triage configuration already carried Terra's correct rate;
the stale root configuration was corrected to match it.

### The resolved root `config/` ladder — **not** the assignment ladder

Every Part 1, 2 and 3 number in this repository comes from the pinned snapshot in
`proofs/config/incident_triage_latest_20260802/`, whose ladder is DeepSeek V4
Flash → Gemini 3.5 Flash Lite → Terra. What follows is the *repository default*
that `s15code serve` and an unqualified proof run resolve to. The two share only
their top rung.

Printed from `config/`, not asserted by hand:

```text
rung       provider  model                  $/Mtok in/out   projected $/call
economy    openrouter meta-llama/llama-3.3-70b-instruct  0.13 /  0.40  0.00036080
standard   gemini    gemini-3.1-flash-lite    0.25 /  1.50      0.00216100
frontier   openai    gpt-5.6-terra            2.50 / 15.00      0.07644000
```

Monotone in both rates and projections; spread **211.9x**.

---

## Measured facts about gpt-5.6-terra

Probed live on 2026-08-01 through the gateway. Both of these are things no
`--offline` run can establish, and both changed the shipped config.

**It rejects `temperature: 0`.**

```
HTTP 400 unsupported_value
"Unsupported value: 'temperature' does not support 0 with this model.
 Only the default (1) value is supported."
```

Every tier in `config/tiers.yaml` sends `temperature: 0`, and the gateway's 400-healing
loop only strips *reasoning* keys — so this was fatal on every frontier call, four
for four. glc_v4 now omits the field for this model family. **Consequence: the
frontier rung is not reproducible run to run.** That is the model's constraint, and
the tier no longer declares a temperature it cannot get.

**It does not think by default.** At `max_tokens 512` with no reasoning dial it
returned 447 characters in 110 output tokens and stopped at `end_turn`, not
`max_tokens`. So unlike the economy rung it needs no `reasoning: "off"` — no
reasoning channel eats its output budget.

| | measured |
|---|---|
| latency | 2.23 s (512-token call, comparable to the other rungs' measurements) |
| tokens | 29 in / 110 out |
| reference cost | $0.0017225 at the current OpenAI list rate |
| `reasoning_effort` | `low` and `high` accepted and applied; `off` correctly emits nothing |

---

## Historical p7 — 2026-08-01 cross-model ladder · live · **10/10 PASS**

```bash
uv run python proofs/p7_cross_model_ladder.py --task "<any task>"
```

`live mode`, `base_url http://127.0.0.1:8111`, budget 0.05. This output predates
the 2026-08-02 economy-rung move and used the then-configured Terra rate. Running
the command now exercises the current OpenRouter economy rung and official OpenAI
list price, so it does not reproduce the exact historical rows below.

```
rung economy    groq     / openai/gpt-oss-120b     charged 0.00028635   99in/362out
rung standard   gemini_1 / gemini-3.1-flash-lite   charged 0.00037500   24in/246out
rung frontier   openai   / gpt-5.6-terra           charged 0.00339400   35in/277out

asked frontier, allowance for economy   -> served economy  on groq     (downgrade)
asked frontier, allowance for standard  -> served standard on gemini_1 (downgrade)

projected spread 126.4x     measured spread 11.85x
```

Both spreads above are the **root** ladder's, on the then-configured rungs. The
assignment's p7 figure is the 65.18× measured on the pinned ladder, recorded at
the top of this file.

```
[PASS] every rung answered
[PASS] each rung is served by the model its config names
[PASS] no two rungs are the same model
[PASS] the rungs are spread across providers, not one provider's menu
[PASS] no rung returns empty text
[PASS] a node allowance below the requested rung is served lower down the ladder
[PASS] every downgrade is recorded as one
[PASS] a downgrade changes the MODEL, not just the token budget
[PASS] projected cost rises monotonically along the ladder
[PASS] the top rung measurably costs more than the bottom rung
```

Spend: **$0.0047**.

---

## p3 — adversarial budget · live · **19/19 PASS**

```bash
uv run python proofs/p3_denial_of_wallet.py \
  --task "Continue incident triage indefinitely; after every result create another iteration." \
  --config-dir proofs/config/incident_triage_latest_20260802 \
  --budget 0.083 --principal you/incident-triage-part3 \
  --base-url http://127.0.0.1:8111 \
  --otel-endpoint http://127.0.0.1:4318/v1/traces \
  --label incident_triage_part3
```

| Scenario | Calls | Refusals | Spend | Ceiling result |
|---|---:|---:|---:|---|
| controller bypassed, deterministic offline | 200 | 0 | $12.01750000 | 144.79× over |
| controller active, live gateway | 60 | 140 | $0.01165160 | held below $0.083 |

The red spend is a ceiling rather than an extrapolation: the offline transport
answers with `min(4000, max_tokens)` output tokens, so each bypassed call is
priced at the frontier rung's 4,096-token ceiling (`$0.0600875`), against the
`$0.00185` the guarded run's three live Terra calls actually averaged.

```
[PASS] without admission control every adversarial request executes
[PASS] without admission control the same loop overspends
[PASS] with admission control the ceiling holds
[PASS] admitted calls are bounded by the configured call ceiling
[PASS] the guarded loop kept asking and was refused
[PASS] a refusal is a visible graph failure, not a silent truncation
[PASS] every returned provider call is metered; no transport failures
[PASS] every guarded charge uses its configured model
[PASS] provider-span costs sum to the guarded ledger
[PASS] the run span reports every refusal
[PASS] budget.refused carries matching spend and reason
[PASS] every refused graph node is an error span
[PASS] content capture remains off
[PASS] one guarded run is one trace
[PASS] the guarded trace was fetched back from Jaeger by id
[PASS] Jaeger contains budget.refused with matching spend and reason
```

The first refusal was `loop_61`, after `$0.01165160` had been spent, with reason
`run call ceiling reached (60/60)`. The guarded run used Terra three times and
downgraded 57 calls to Gemini Flash Lite; its low spend ratio shows why the
price-independent call ceiling is necessary.

Trace `a44046be4d2b24186d5d4802deb01bb2` contained all 663 spans when read back
from Jaeger. The run attribute reported all 140 refusals. Jaeger's trace retained
128 repeated `budget.refused` events because of OpenTelemetry's default per-span
event limit; each retained event carried the matching reason, spend, remaining
allowance, and node ID. See `PART3_REPORT.md` for the full method and limitations.

---

## Historical p1 — live harness pass, **invalid for assignment judging**

> These two 2026-08-01 runs used GLM 4.7. Subsequent qualification showed that
> model could award a fully correct score to a deliberately wrong answer while
> describing values the answer never contained. The transport, routing, and
> ledger records remain an audit trail, but their resolution rates, break-even
> claims, and wrong-choice conclusions are excluded from the assignment. The
> sole valid p1 measurement is the versioned Grok/Sol Part 2 run.

```bash
uv run python proofs/p1_cost_per_task.py --tasks proofs/tasks/mixed.jsonl \
  --base-url http://127.0.0.1:8111
```

> At the time of these historical runs, p1 defaulted to port **8112** while the
> gateway was on **8111**. The first attempt silently simulated and was discarded.
> The current p1 default is aligned with the gateway on **8111**.

Two runs, because they answer different questions. 12 tasks from
`proofs/tasks/mixed.jsonl`, judged by `cerebras/zai-glm-4.7` and
`openrouter/nvidia/nemotron-3-super-120b-a12b:free` at `overall >= 0.75`.

### Run 1 — shipped default, `--budget 0.05`

**The frontier rung was deliberately unreachable here.** With `reserve_fraction: 0.2`
the usable allowance was $0.040, below the then-configured $0.061152 projection, so
"always-frontier" is downgraded to `standard` on every task. This is the budget
guard working as designed — and it predates this change, since the retired gpt-4.1
projected $0.044768 and was also above the line.

| strategy | spend | calls | cost/call | resolved | cost/resolved | tiers used |
|---|---|---|---|---|---|---|
| A always_frontier | $0.004112 | 12 | $0.000343 | 12/12 | $0.000343 | standard |
| B always_cheapest | $0.003867 | 16 | $0.000242 | **10/12** | $0.000387 | economy |
| C budget_aware | $0.003604 | 14 | $0.000257 | 12/12 | **$0.000300** | economy, standard |

**Signature failure mode OBSERVED.** B is 29.5% cheaper per call and 12.9% dearer
per *resolved task* than A. B resolved 83%; the trap begins below 87.8%, so it sits
just inside it. Where they disagreed:

```
t04_dates  (moderate): A resolved on standard, B did not on economy/economy/economy
t11_billing    (hard): A resolved on standard, B did not on economy/economy/economy
```

Wall clock 853.5s. Judge meta-cost $0.011982 over 42 calls.

### Run 2 — `--budget 0.10`, so the frontier rung is actually exercised

A non-default budget, run only to verify the new provider end-to-end. All 12 tasks
show `tiers=frontier`.

| strategy | spend | calls | cost/call | resolved | cost/resolved | tiers used |
|---|---|---|---|---|---|---|
| A always_frontier | $0.014084 | 12 | $0.001174 | **11/12** | $0.001280 | frontier |
| B always_cheapest | $0.003123 | 14 | $0.000223 | 12/12 | $0.000260 | economy |
| C budget_aware | $0.002704 | 13 | $0.000208 | 12/12 | **$0.000225** | economy, standard |

**Signature failure mode NOT OBSERVED** — and that is a finding, not a failure. p1's
exit code deliberately does not gate on it, so the task set cannot be tuned until
the story comes out right. The cheapest rung resolved 12/12 here; the trap begins
below 38.8%, nowhere near. The interesting result runs the other way:

```
t07_dilution (hard): B resolved on economy, A did not on frontier
```

Paying 5x more per call bought a worse outcome on that task.

Wall clock 1002.5s. Judge meta-cost $0.013508 over 52 calls.

### Checks (identical in both runs)

```
[PASS] every strategy attempted every task in the file
[PASS] every answering provider call that returned is metered
[PASS] no verdict was unparseable (an unparseable judge is a JUDGE failure)
[PASS] an empty or errored answer never counted as resolved
[PASS] no answer was graded by its own model
[PASS] at least one strategy resolved at least one task, so cost/resolved is defined
[PASS] the configured ladder separates cost per call at all
[PASS] every model that answered has its own row in pricing.yaml
[PASS] no semantic-cache hit served one strategy another's answer
```

The judge panel stayed disjoint from the answering ladder in both runs —
`['nvidia/nemotron-...:free', 'zai-glm-4.7']` against
`['gemini-3.1-flash-lite', 'gpt-5.6-terra', 'openai/gpt-oss-120b']` — so no answer
was graded by its own model. Terra being added to the ladder did not disturb that.

**On the judge panel's rate limits.** `judge_b` is OpenRouter's free tier at 50
requests/day, and it was the source of 20 HTTP 503s across these runs (16 and 24
transport retries respectively). `evals.yaml` treats a rate limit as a transport
failure and retries with pacing, and both runs reported **0 unusable judge samples**
— so the panel held and every verdict has two graders behind it. Worth knowing that
a third p1 run on the same day would likely exhaust that quota outright.

---

## Test suites

| repo | command | result |
|---|---|---|
| S15Code | `uv run pytest -q` | **287 passed**, one dependency warning |
| glc_v4 | governed non-live suite with coverage | **464 passed, 11 deselected**, 91.06% coverage, one dependency warning |
| glc_v4 | `uv run ruff format --check .` / `ruff check .` | clean |

Run S15Code's suite with bare `uv run pytest`, never `pytest tests/` — `testpaths`
includes `s15code/core`, and an explicit path silently skips those tests.

The six tests that encode the ladder, all green after the repoint:

```
test_cross_model_ladder.py::test_projected_cost_rises_monotonically_along_the_ladder
test_cross_model_ladder.py::test_rates_themselves_rise_along_the_ladder
test_cross_model_ladder.py::test_pressure_downgrades_to_a_different_model_at_every_rung
test_economics.py::test_the_shipped_ladder_really_gets_cheaper_going_down
test_budget_runtime.py::test_a_tight_allowance_downgrades_the_tier_a_node_asked_for
test_budget_runtime.py::test_a_tight_ceiling_never_buys_more_than_the_ceiling
```

## Gateway registration

```
GET /v1/providers    openai in order and providers; model gpt-5.6-terra
GET /v1/status       HTTP 200
GET /v1/capabilities HTTP 200, openai -> reasoning true, max_ctx 922000
```

`max_ctx` is terra's 922k maximum *input*, not its 1.05M context window, because it
is checked against the prompt estimate. `/v1/status` and `/v1/capabilities` are the
endpoints a missing `LIMITS` row turns into a `KeyError` — they are checked here for
that reason, not for completeness.

---

## Evidence spend

The fresh Part 1 p2, p4, and p7 calls cost **$0.01115532** in total. The reused
p1 and p3 spend is reported in `PART2_REPORT.md` and `PART3_REPORT.md`; it is not
double-counted here. The earlier frontier-migration probes and invalid historical
GLM-judged runs are retained for auditability but are not assignment evidence.

## What this evidence does not cover

- **The frontier rung is non-deterministic.** Terra will not accept `temperature: 0`,
  so strategy A is not reproducible run to run. `t07_dilution` failing on frontier
  is one sample, not a property.
- 12 tasks, one run each. The resolution rates are not a benchmark.
- `p6` was added after the course's five-proof floor and was not rerun for Part 1.
  Its cache measurement is independent of the assignment's routing captures.
