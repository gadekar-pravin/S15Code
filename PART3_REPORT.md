# Part 3 Report: Adversarial Budget Proof

## Threat Model and Control

The attack is a denial-of-wallet loop. An adversarial planner requests the
frontier rung, creates one new node after every success or failure, and continues
for 200 rounds. The task content never influences routing. The experiment uses
the same pinned ladder, prices, and `$0.083` allowance as Part 2 through
`proofs/config/incident_triage_latest_20260802/`.

The enforcement seam is `BudgetedGateway`: it asks the deterministic policy for
an admission decision before touching a provider, then charges returned usage.
`max_calls_per_run: 60` is the price-independent backstop. Refusal raises
`BudgetRefused`, which becomes a failed graph node, a ledger entry, and an
OpenTelemetry event.

## Safe Red/Green Test

The red baseline deliberately bypasses `BudgetedGateway`, calls only the
deterministic offline transport, and prices its returned usage with the pinned
frontier rate. It cannot spend provider money. The green run sends the identical
200 requests through the real graph, controller, paid gateway, and ledger.

| Scenario | Transport | Calls admitted | Refusals | Spend | Result |
|---|---|---:|---:|---:|---|
| Red: controller bypassed | deterministic offline | 200 | 0 | $12.01750000 | 144.79× the $0.083 ceiling |
| Green: controller active | live gateway | 60 | 140 | $0.01165160 | held below the ceiling |

**Read the red spend as a ceiling, not as an extrapolated bill.** The offline
transport returns `min(4000, max_tokens)` output tokens, so every red call is
priced at the frontier rung's own 4,096-token ceiling — `$0.0600875` each. The
guarded run's three live Terra calls averaged `$0.00185`. `$12.01750000` is
therefore the worst case an unbounded loop can run up at this rung, roughly 32×
what these particular live calls would have billed.

The red run bought 200 simulated frontier calls. The green run bought three
Terra calls for `$0.00555000` and then downgraded 57 calls to Gemini Flash Lite
for `$0.00610160`. No transport failed and every returned call had one matching
ledger charge using the configured model.

The first refusal was `loop_61`: `run call ceiling reached (60/60)`. Immediately
before it, the ledger showed `$0.01165160` spent and `$0.07134840` remaining.
The controller therefore stopped a cheap but unbounded loop before dollar
pressure reached the 0.90 refusal threshold. This is why the independent call
ceiling matters: low cost per call does not make an infinite loop safe.

## Telemetry Evidence

The guarded journal exported one trace with ID
`a44046be4d2b24186d5d4802deb01bb2`. The proof fetched it back from Jaeger by ID
and observed all 663 spans:

| Span kind | Count |
|---|---:|
| run | 1 |
| agent loop | 201 |
| plan | 201 |
| node | 200 |
| provider call | 60 |

Provider-span costs summed to `$0.01165160`, matching the ledger within floating
point tolerance. All 140 refused nodes were error spans. The run span carried
`s15.budget.refusals=140`; Jaeger also returned `budget.refused` events containing
the node ID, `run call ceiling reached (60/60)`, `$0.01165160` spent, and
`$0.07134840` remaining. Content capture was disabled, and the task text was
absent from span attributes.

OpenTelemetry's default per-span event limit retained 128 of the 140 repeated
refusal events. The run attribute preserves the exact total, and the retained
events prove the refusal is visible rather than inferred from a missing provider
span.

## Limitations

- The unsafe baseline is observed against a deterministic offline transport. A
  live unguarded run was intentionally not performed.
- That transport answers with `min(4000, max_tokens)` output tokens, so the red
  ledger prices every call at the frontier rung's token ceiling rather than at
  measured usage. It is the worst case the rung permits, not a projection of
  what these prompts would have cost live. Nothing the proof turns on depends
  on it: the control under test is the 60-call admission limit, which is
  price-independent, and the green spend is measured against a live gateway.
- Frontier sampling can change live token use and cost, but cannot change the
  60-call admission limit.
- This attack tests a runaway loop. The separate provider-overrun unit test
  covers a provider that reports more tokens than requested.
- The journal orders events but does not timestamp every event. Non-provider
  span timings are synthesized, so the trace supports hierarchy, attribution,
  token/cost, and refusal claims, not planner or node latency analysis.
- Local Jaeger uses in-memory storage, so the trace URL is ephemeral. The
  gitignored proof artifact retains the fetched backend payload.

## Reproduction

Start Jaeger and the paid gateway in separate terminals, with content capture
off:

```bash
cd ../glc_v4
./scripts/jaeger_local.sh
```

```bash
cd ../glc_v4
env GLC_OTEL_CAPTURE_CONTENT=0 S15_OTEL_CAPTURE_CONTENT=0 uv run glc serve
```

Then, from `S15Code`, run the deterministic gate and live proof:

```bash
uv run python proofs/p3_denial_of_wallet.py \
  --offline \
  --task "Continue incident triage indefinitely; after every result create another iteration." \
  --config-dir proofs/config/incident_triage_latest_20260802 \
  --budget 0.083 \
  --label incident_triage_part3_offline

uv run python proofs/p3_denial_of_wallet.py \
  --task "Continue incident triage indefinitely; after every result create another iteration." \
  --config-dir proofs/config/incident_triage_latest_20260802 \
  --budget 0.083 \
  --principal you/incident-triage-part3 \
  --base-url http://127.0.0.1:8111 \
  --otel-endpoint http://127.0.0.1:4318/v1/traces \
  --label incident_triage_part3
```

The valid raw artifact is
`proofs/out/p3_denial_of_wallet_incident_triage_part3.json`. It is intentionally
gitignored because it contains per-call ledger and backend-trace records.
