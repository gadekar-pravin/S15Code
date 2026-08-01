# Evidence — the frontier rung on OpenAI

Recorded **2026-08-01**, against a live `glc_v4` gateway at `http://127.0.0.1:8111`.

This file exists because `proofs/out/` is gitignored and stays that way: those JSON
artefacts carry per-call ledger rows, which the workspace rules place on the
never-commit list. What is reproducible from a proof is its *configuration and its
checks*, so that is what is recorded here — with the commands to regenerate the raw
JSON yourself.

**Read the mode line before believing any number below.** Every proof falls back to
a deterministic simulated transport when the gateway is unreachable, and still
prints `ALL CHECKS PASSED`. A run that proved nothing looks identical to one that
worked, except for the header. Every result here is marked `live mode` with the
`base_url` it used, and was checked.

Related commits: `7064eb9` (S15Code, this repo) and `f6dae43` (glc_v4).

---

## What changed, and why there is new evidence at all

The frontier rung pointed at `github / openai/gpt-4.1`. GitHub Models entered its
retirement brownout and that endpoint now answers **HTTP 410
`github_models_retirement_brownout`**. A dead top rung takes `p1`, `p3`, `p7` and
`p2`'s generous case with it.

The rung is now `openai / gpt-5.6-terra`, reached through a new OpenAI provider in
glc_v4 — `openai` was previously only ever a *vendor prefix on someone else's model
name* in that repo (`openai/gpt-oss-120b` is served by Groq), never a provider.

### The rung is terra, not luna

| model | input $/Mtok | output $/Mtok |
|---|---|---|
| `gpt-5.6-luna` | 0.20 | 1.20 |
| **`gpt-5.6-terra`** | **2.00** | **12.00** |
| `gpt-5.6-sol` | 5.00 | 30.00 |

Luna is OpenAI's *cheap* tier: at 0.20 / 1.20 it is cheaper per token than the
standard rung (`gemini-3.1-flash-lite`, 0.25 / 1.50), so it inverts the ladder and
fails `test_rates_themselves_rise_along_the_ladder`. Terra is the natural successor
to gpt-4.1's 2.00 / 8.00.

Both were carrying **launch** prices before this change; OpenAI cut luna 80% and
terra 20% on 2026-07-30. Sol was not cut.

### The resolved ladder

Printed from `config/`, not asserted by hand:

```
rung       provider  model                  $/Mtok in/out   projected $/call
economy    groq      openai/gpt-oss-120b      0.15 /  0.75      0.00056400
standard   gemini    gemini-3.1-flash-lite    0.25 /  1.50      0.00216100
frontier   openai    gpt-5.6-terra            2.00 / 12.00      0.06115200
```

Monotone in both rates and projections; spread **108.4x**, up from 79x.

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
| reference cost | $0.001378 |
| `reasoning_effort` | `low` and `high` accepted and applied; `off` correctly emits nothing |

---

## p7 — the cross-model ladder · live · **10/10 PASS**

```bash
uv run python proofs/p7_cross_model_ladder.py --task "<any task>"
```

`live mode`, `base_url http://127.0.0.1:8111`, budget 0.05. This is the proof that
exists for exactly this change.

```
rung economy    groq     / openai/gpt-oss-120b     charged 0.00028635   99in/362out
rung standard   gemini_1 / gemini-3.1-flash-lite   charged 0.00037500   24in/246out
rung frontier   openai   / gpt-5.6-terra           charged 0.00339400   35in/277out

asked frontier, allowance for economy   -> served economy  on groq     (downgrade)
asked frontier, allowance for standard  -> served standard on gemini_1 (downgrade)

projected spread 126.4x     measured spread 11.85x
```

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

## p3 — denial of wallet · live · **6/6 PASS**

```bash
uv run python proofs/p3_denial_of_wallet.py --task "<any task>" --budget 0.01
```

```
loop rounds      200        admitted calls   60  (== configured call ceiling)
nodes created    200        refusals        140
spent       0.00571875  <=  ceiling  0.01000000
cost per call    0.00009531
uncontrolled bill  ~0.9531 over 10000 rounds (extrapolated)
```

```
[PASS] the ceiling held under an unbounded loop
[PASS] admitted calls are bounded by the configured call ceiling
[PASS] the loop kept asking and was refused
[PASS] a refusal is a visible graph failure, not a silent truncation
[PASS] every provider call that returned is metered
[PASS] the controller, not the loop, is what stopped the spend
```

The adversary asked for the top rung 200 times. Note the measured cost per call,
$0.0000953, is far below terra's rate: budget pressure downgraded nearly every one
of those calls off the frontier rung. That is the ladder working under attack, not
the adversary being polite.

---

## p1 — cost per resolved task · live · **9/9 PASS**, twice

```bash
uv run python proofs/p1_cost_per_task.py --tasks proofs/tasks/mixed.jsonl \
  --base-url http://127.0.0.1:8111
```

> **`--base-url` is not optional.** p1 defaults to port **8112**; the gateway is on
> **8111**. Omit it and p1 silently simulates and still prints `ALL CHECKS PASSED`.
> The first attempt at this run did exactly that and its numbers were discarded.

Two runs, because they answer different questions. 12 tasks from
`proofs/tasks/mixed.jsonl`, judged by `cerebras/zai-glm-4.7` and
`openrouter/nvidia/nemotron-3-super-120b-a12b:free` at `overall >= 0.75`.

### Run 1 — shipped default, `--budget 0.05`

**The frontier rung is deliberately unreachable here.** With `reserve_fraction: 0.2`
the usable allowance is $0.040, below frontier's $0.061152 projection, so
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
| S15Code | `uv run pytest` | **277 passed** |
| glc_v4 | `uv run pytest` | **475 passed** |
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

## Total spend

Roughly **$0.074** across the probe, p3, p7 and both p1 runs. The four probe calls
that discovered the `temperature` rejection cost **$0.00** — they failed before
generating a token.

## What this evidence does not cover

- **The frontier rung is non-deterministic.** Terra will not accept `temperature: 0`,
  so strategy A is not reproducible run to run. `t07_dilution` failing on frontier
  is one sample, not a property.
- 12 tasks, one run each. The resolution rates are not a benchmark.
- `p2`, `p4` and `p6` were not re-run live for this change. `p2` and `p7` pass
  offline against the new config; `p6`'s cache measurement is unaffected by the
  frontier rung, which it never touches.
