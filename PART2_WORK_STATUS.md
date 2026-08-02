# Part 2 Work Status — Historical Completion Snapshot

Checkpoint: 2026-08-02 (Asia/Kolkata)

This file preserves the state at the end of Part 2. Part 1 later reran the full
repository suite with 287 passing tests and consolidated the current cross-part
validation in `PART1_REPORT.md`, which is the authority for the current suite
result; the measurements below remain the sole valid Part 2 results.

## Checkpoint State

Part 2 is measured and documented using one valid live experiment. The frozen
30-task SaaS incident-triage workload remains in
`proofs/tasks/incident_triage.jsonl`, with ten tasks in each declared depth
band. The sole valid live artifact is:

`proofs/out/p1_cost_per_task_incident_triage_latest_20260802.json`

It is intentionally gitignored because `proofs/out/` contains per-call ledger
records. Do not replace this run because its capability results or judge
agreement are unfavorable.

## Measurement Configuration

The complete pinned configuration is in
`proofs/config/incident_triage_latest_20260802/`. It preserves the policy,
rubric, thresholds, frozen tasks, and output ceilings. The answer ladder is
OpenRouter `deepseek/deepseek-v4-flash-0731`, Gemini
`gemini-3.5-flash-lite`, and OpenAI `gpt-5.6-terra`. The panel is OpenRouter
`x-ai/grok-4.5` plus direct OpenAI `gpt-5.6-sol`.

Static checks passed: projected rung costs are $0.00020016, $0.00331000, and
$0.07644000; prices increase rung by rung; every selected and fallback model
has an exact price; answer and judge models are disjoint; and $0.083 admits the
full cascade plus 2% headroom under DeepSeek ($0.08154916) or MiMo
($0.08166259).

Grok passed correct, incorrect, and frozen depth-12 rubric cases on the first
attempt. Sol independently passed its preflight. The zero-pacing offline smoke
then passed before the one live measurement.

## Valid Measurement

```bash
uv run python proofs/p1_cost_per_task.py \
  --tasks proofs/tasks/incident_triage.jsonl \
  --config-dir proofs/config/incident_triage_latest_20260802 \
  --budget 0.083 \
  --principal you/incident-triage-latest-20260802 \
  --base-url http://127.0.0.1:8111 \
  --label incident_triage_latest_20260802
```

| Strategy | Spend | Calls | Resolved | Cost/resolved |
|---|---:|---:|---:|---:|
| A always-frontier | $0.13800000 | 30 | 30/30 | $0.00460000 |
| B always-cheapest | $0.00494183 | 73 | 9/30 | $0.00054909 |
| C budget-aware | $0.11586752 | 74 | 30/30 | $0.00386225 |

The ladder break-even is 84.0%; C observed 100.0%, 16.0 points above it.
Configured-price answering spend was $0.25880935, and judge meta-cost was
$3.56885720 for 256 successful calls. Their $3.82766655 total stayed below the
$8 cap. The gateway separately reported $0.313393 answer spend and $3.075526
judge spend, or $3.388919 total.

All live checks passed: 90/90 rows, 177/177 answering calls metered, Terra on
every A call, exact configured models, and zero final answer errors, refusals,
judge failures, self-judging, or cache hits. The panel fully agreed on 106/128
unique verdicts (82.8%), with 22 score-tie-break disagreements and 49 reused
verdicts.

## Wrong Choices and Limitations

No quality loss (`A resolved, C unresolved`) occurred. Eighteen full-cascade
money losses totaled $0.00954947. The preregistered money candidate was one:
both A and C resolved, but C cost $0.00699178 versus A's $0.00588500, an extra
$0.00110678 (18.8%).

The report records the material limitations:

- Chain depth was non-monotone for B, while A and C saturated every band.
- The frozen data yields 24/30 P1 outcomes, making severity highly guessable.
- Independent temperature-1 Terra samples add sampling variance.
- Panel disagreement was 17.2%, above the preregistered 10% warning level.
- Grok's reported usage exceeded the 500-token request on 127/128 calls; the
  reported usage was metered.
- Provider spend differs from frozen-table accounting; both are reported.

## Invalidated Run

The earlier incident-triage run used `z-ai/glm-4.7` as one judge. Subsequent
judge qualification established that it was not a reliable semantic grader, so
none of that run's verdicts or derived metrics are assignment evidence. Its
unmodified raw artifact is retained for audit only as:

`proofs/out/p1_cost_per_task_incident_triage_final_invalid_glm47.json`

At this checkpoint, cleanup was limited to Part 2: the root `config/evals.yaml`
and unrelated historical claims in `EVIDENCE.md` were unchanged. Later Part 1
documentation labeled the current and historical evidence explicitly. Part 2
reproduction must always pass
`--config-dir proofs/config/incident_triage_latest_20260802`.

## Final Validation

- `uv run pytest -q`: 277 passed at this checkpoint, with one third-party
  Starlette deprecation warning. The count is not the current one: the conftest
  telemetry-scrub test and the p2, p3, and p4 capture tests landed afterwards,
  taking the suite to the 287 recorded in `PART1_REPORT.md`.
- `uv run ruff check .`: passed.
- `git diff --check`: passed.
- The valid artifact is live, successful, contains all 30 tasks under A/B/C,
  uses Terra for every A call, and uses Grok/Sol for judging.
- The frozen JSON task records are unchanged; only their comment header changed.
- The invalid artifact retained the same SHA-256 checksum across its rename.
- The port-8111 gateway is stopped.

At this checkpoint, all files were unstaged and uncommitted. `AGENTS.md` and
`.gitignore` were untouched.
