# Part 2 Report: SaaS Incident-Triage Measurement

## Workload and Policy

The workload is deterministic SaaS incident-triage adjudication. Each of the 30
tasks in `proofs/tasks/incident_triage.jsonl` contains the same fictional
12-rule policy, closed-world incident facts, and a five-field output contract:
severity, owner queue, response SLA, notifications, and controlling rule IDs.
There are ten tasks in each declared rule-chain band: depths 1–4, 5–8, and
9–12. Expectations describe semantic success without supplying final values.

The content-blind policy cannot inspect incident facts. Strategy A calls
frontier once. Strategy B calls economy and retries economy up to twice after an
unresolved verdict. Strategy C starts at economy and climbs one rung after each
unresolved verdict. Every attempt passes through the same deterministic budget
controller with a fresh $0.083 per-task ceiling.

The experiment uses the complete pinned snapshot in
`proofs/config/incident_triage_latest_20260802/`:

| Role | Pinned provider/model | Input/output per Mtok | Output request |
|---|---|---:|---:|
| economy | OpenRouter `deepseek/deepseek-v4-flash-0731` | $0.09 / $0.18 | 512 |
| standard | Gemini `gemini-3.5-flash-lite` | $0.30 / $2.50 | 1,024 |
| frontier | OpenAI `gpt-5.6-terra` | $2.50 / $15.00 | 4,096 |
| judge A | OpenRouter `x-ai/grok-4.5` | $2.00 / $6.00 | 500 |
| judge B | OpenAI `gpt-5.6-sol` | $5.00 / $30.00 | 700 |

Projected rung costs are $0.00020016, $0.00331000, and $0.07644000. The full
cascade plus 2% headroom is $0.08154916 with DeepSeek and $0.08166259 with the
priced MiMo fallback, so $0.083 admits either. Every selected and fallback model
has an exact pricing row, and answer and judge model IDs are disjoint.

## Judge and Validity

The panel scores `addresses_task`, `specific`, `consistent`, and `complete` at
weight 1, plus `meets_expectation` at weight 2. Scores are normalised to 0–1. A
task resolves at an overall score of at least 0.75 with no criterion below 0.5.
This emphasizes the supplied semantic success criterion while preventing a
fluent answer to the wrong task from passing.

Grok passed an obvious-correct answer, an obvious-incorrect answer, and the
frozen depth-12 case on the first attempt with exact identity, schema-valid JSON,
all five scores, and non-empty notes. Sol independently passed its preflight.
The completed artifact is live and non-simulated: all 90 task-strategy rows ran,
all 177 answering calls were metered, and A used Terra on all 30 tasks. There
were zero answering errors, budget refusals, judge failures, self-judging cases,
or semantic-cache hits.

The panel made 256 successful calls over 128 unique answers and reused 49
verdicts. It fully agreed on 106/128 unique verdicts (82.8%); 22 split verdicts
used the predeclared score tie-break. Judge meta-cost under the pinned price
table was $3.56885720. Adding configured-price answering spend gives
$3.82766655, below the selected $8 experiment cap.

The gateway separately reported $0.313393 of answer spend and $3.075526 of
judge spend, or $3.388919 total. Provider billing and cache treatment therefore
did not exactly match the frozen price-table calculation. Strategy tables use
the reproducible configured prices; provider spend is reported separately.

## Results

| Strategy | Spend | Calls | Cost/call | Cost/task | Resolved | Rate | Cost/resolved | Cost/resolved (INR) | Latency/resolved |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A always-frontier | $0.13800000 | 30 | $0.00460000 | $0.00460000 | 30/30 | 100.0% | $0.00460000 | ₹0.438794 | 2.58 s |
| B always-cheapest | $0.00494183 | 73 | $0.00006770 | $0.00016473 | 9/30 | 30.0% | $0.00054909 | ₹0.052378 | 24.82 s |
| C budget-aware | $0.11586752 | 74 | $0.00156578 | $0.00386225 | 30/30 | 100.0% | $0.00386225 | ₹0.368420 | 6.33 s |

Providers bill in USD and every measured figure in this report is USD. Rupees
convert at the European Central Bank reference rate of ₹95.39 per USD,
2026-07-31, cross-checked against a live mid-market quote of ₹95.49646 on
2026-08-02 — a 0.11% spread. The conversion is presentational at one dated rate,
not a measured quantity, and affects no ratio or break-even here. Per thousand
resolved tasks it is ₹438.79 for A against ₹368.42 for C, a ₹70.37 saving.

Latency is the summed gateway-reported `latency_ms` of each strategy's metered
answering calls, divided by tasks resolved. C is 2.450× slower per resolved task
than A while its mean latency per call is 0.993× A's: the penalty is call count,
not slower calls, which is the same mechanism that produces the money penalty.
All eighteen overpaid tasks below are also slower on C, by 86.9 s in total; C is
slower on 28 of 30 overall, the exceptions being `triage_07` and `triage_08`,
which C resolved in two calls and one.

Configured-price answering spend was $0.25880935. C used more calls than A but
spent $0.02213248 less, a 16.0% saving, with equal measured resolution. Six C
tasks resolved at economy, four at standard, and twenty required frontier.
Difficulty-band resolution was 10/10/10 for A and C; B resolved 7/0/2 across
depths 1–4, 5–8, and 9–12.

The 95% Wilson intervals are A 88.6–100.0%, B 16.7–47.9%, and C
88.6–100.0%. One failure would move A or C to 29/30 (96.7%, interval
83.3–99.4%). One B outcome moves its rate to 26.7% or 33.3%.

## Ladder Break-Even

Using mean cost per attempted task, the ladder's break-even resolution rate
against frontier is:

```text
r_C* = r_A × (mean C cost/task / mean A cost/task)
     = 1.0000 × ($0.003862251 / $0.004600000)
     = 0.8396, or 84.0%
```

C observed 100.0%, 16.0 percentage points above break-even. Holding measured
costs fixed, one A failure lowers break-even to 81.2%; one C failure leaves C at
96.7%, 12.7 points above the base break-even. The harness's distinct strategy-B
retry break-even against A is 4.29%; B observed 30.0%, so the cheap-retry trap
did not appear despite B's much lower quality.

## Where the Policy Chose Wrongly

No quality loss occurred: there was no `A resolved, C unresolved` task. The
preregistered quality candidate resolved on C's first economy call. Eighteen
tasks produced the other currency: C bought all three rungs, both A and C
resolved, and C cost more than going directly to A.

| Task | A cost | C cost | Extra C cost |
|---|---:|---:|---:|
| `triage_09_loss_regulated` | $0.00390500 | $0.00440820 | $0.00050320 (12.9%) |
| `triage_11_widespread_loss_api_maintenance_premium` | $0.00419000 | $0.00471588 | $0.00052588 (12.6%) |
| `triage_12_widespread_loss_maintenance_premium_regulated` | $0.00476000 | $0.00500771 | $0.00024771 (5.2%) |
| `triage_13_widespread_api_maintenance_premium_regulated` | $0.00449000 | $0.00474540 | $0.00025540 (5.7%) |
| `triage_15_widespread_api_maintenance_security` | $0.00473000 | $0.00509355 | $0.00036355 (7.7%) |
| `triage_16_loss_maintenance_security_regulated` | $0.00483500 | $0.00547916 | $0.00064416 (13.3%) |
| `triage_17_api_maintenance_security_executive` | $0.00534500 | $0.00561326 | $0.00026826 (5.0%) |
| `triage_18_loss_premium_regulated_executive` | $0.00426500 | $0.00569022 | $0.00142522 (33.4%) |
| `triage_20_widespread_loss_api_security_regulated_executive` | $0.00540500 | $0.00564578 | $0.00024078 (4.5%) |
| `triage_22_money_candidate` | $0.00588500 | $0.00699178 | $0.00110678 (18.8%) |
| `triage_23_widespread_loss_api_maintenance_security_regulated` | $0.00597500 | $0.00629320 | $0.00031820 (5.3%) |
| `triage_24_loss_api_maintenance_premium_security_regulated` | $0.00539000 | $0.00597025 | $0.00058025 (10.8%) |
| `triage_25_widespread_loss_api_maintenance_premium_security_regulated` | $0.00579500 | $0.00608340 | $0.00028840 (5.0%) |
| `triage_26_widespread_loss_api_maintenance_security_executive` | $0.00557000 | $0.00590697 | $0.00033697 (6.0%) |
| `triage_27_widespread_api_maintenance_premium_security_executive` | $0.00575000 | $0.00596249 | $0.00021249 (3.7%) |
| `triage_28_widespread_loss_maintenance_premium_regulated_executive` | $0.00542000 | $0.00612912 | $0.00070912 (13.1%) |
| `triage_29_widespread_loss_api_maintenance_premium_regulated_executive` | $0.00570500 | $0.00674290 | $0.00103790 (18.2%) |
| `triage_30_loss_api_maintenance_security_regulated_executive` | $0.00585500 | $0.00634019 | $0.00048519 (8.3%) |

Together these wrong choices cost $0.00954947 beyond direct frontier. The
preregistered money candidate is an observed example: escalation added
$0.00110678 without improving resolution.

## Invalidated Prior Run

An earlier incident-triage run used `z-ai/glm-4.7` as one panel member. It was
excluded after subsequent judge qualification showed that model was not a
reliable semantic grader. None of that run's verdicts, rates, costs per resolved
task, break-even calculations, or wrong-choice findings are assignment evidence.
Its unmodified raw artifact is retained only for audit as
`proofs/out/p1_cost_per_task_incident_triage_final_invalid_glm47.json`; its
SHA-256 was unchanged across the rename, so the retained file is the run exactly
as it was produced.

The repository's root judge configuration remains outside this assignment-only
cleanup. Part 2 reproduction must use the versioned `--config-dir` below.

## Limitations

- Chain depth was not a monotone empirical difficulty measure: B resolved 7/10
  easy, 0/10 middle, and 2/10 hard tasks, while A and C saturated every band.
- Calibration used a different economy model, so its rung-rate prior does not
  transfer cleanly to this pinned ladder.
- Re-deriving the frozen facts gives 24/30 P1 outcomes. Severity is highly
  guessable, so discrimination rests on queue, SLA, notifications, and rule IDs.
- A and C receive independent temperature-1 Terra samples. A routing comparison
  cannot separate model sampling variance from policy effects with one run.
- Panel disagreement was 17.2%, above the preregistered 10% warning level. Split
  verdicts use a disclosed score tie-break rather than independent ground truth.
- Grok returned schema-valid JSON, but OpenRouter reported more output usage than
  the 500-token request on 127/128 calls: median 1,236.5 and maximum 3,309. The
  request is not a reliable economic ceiling on this provider path; reported
  usage was metered.
- Provider-reported spend differs from the frozen price-table total. Both are
  disclosed, but exact billing is not reproducible from visible token counts.
- Reported latency covers answering calls only. The judge panel gates every
  escalation — `verdict_for` is awaited inside the attempt loop before the next
  rung is chosen — but carries no timing field, so C's 2.450× penalty against A
  is a floor, not the full end-to-end cost. The run's 3,352 s wall clock is not
  reported as a policy figure: execution is strictly sequential, roughly 85% of
  that time is judging, and `pace_seconds: 1` across 256 judge calls plus 5 s
  retry backoffs is deliberate quota throttling rather than model behaviour.
- Rupee figures depend on an external, time-varying rate and are the only
  numbers here that a re-run cannot reproduce. The rate and its date are stated
  with the table for that reason; the dollar figures are the measurement.
- The models and prices are a pinned 2026-08-02 snapshot, not rolling aliases.

## Reproduction

Start `glc_v4` on port 8111 with the configured paid providers, then run:

```bash
uv run python proofs/p1_cost_per_task.py \
  --tasks proofs/tasks/incident_triage.jsonl \
  --config-dir proofs/config/incident_triage_latest_20260802 \
  --budget 0.083 \
  --principal you/incident-triage-latest-20260802 \
  --base-url http://127.0.0.1:8111 \
  --label incident_triage_latest_20260802
```

The sole valid, gitignored assignment artifact is
`proofs/out/p1_cost_per_task_incident_triage_latest_20260802.json`. The offline
smoke is simulated and is not measurement evidence.
