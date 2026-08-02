#!/usr/bin/env python
"""p2 — a run given a ceiling stays under it.

Four core claims, each read out of the ledger rather than off a log line:

1. **The ceiling holds.** Spend never exceeds the declared budget, at any ceiling.
2. **Pressure downgrades.** Given an allowance that cannot cover the tier a node
   asked for, the controller charges a cheaper rung and records that it did.
3. **Exhaustion refuses.** Given a ceiling no tier can fit, no call is made at all.
4. **No unmetered call.** Provider calls and ledger entries agree exactly.

Each scenario also retains the prompt, selected tier/model, ordered journal,
ledger, final answer and OTel trace. With ``--otel-endpoint``, every trace is
fetched back from Jaeger by ID before the proof can pass.

The ceilings for claims 2 and 3 are DERIVED from the configured ladder, not
written down, so editing ``config/tiers.yaml`` changes the numbers rather than
breaking the proof. The ``--budget`` you pass is run as the declared case and
reported alongside.

    python proofs/p2_budget_holds.py --task "<anything>" --budget 0.02
    python proofs/p2_budget_holds.py --task "<anything>" --budget 0.02 --offline
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from harness import (
    Args,
    Proof,
    economics,
    fetch_trace,
    main,
    run_task,
    sync,
    trace_query_base,
    transport_for,
)

from s15code.telemetry import export_run


async def _all_scenarios(args, scenarios, transport, workspace) -> dict[str, dict[str, Any]]:
    """Every scenario in ONE event loop, so a live transport stays usable."""
    runs: dict[str, dict[str, Any]] = {}
    for index, (label, ceiling) in enumerate(scenarios):
        before_calls, before_failures = transport.calls, transport.failures
        outcome = await run_task(args, budget=ceiling, transport=transport,
                                 data_dir=workspace / f"run{index}")
        runs[label] = {
            "ceiling": ceiling,
            "transport_calls": transport.calls - before_calls,
            "transport_failures": transport.failures - before_failures,
            "seconds": round(outcome.seconds, 3),
            "outcome": outcome,
        }
    return runs


def _selection_rows(
    charges: list[dict[str, Any]], refusals: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Render charged routing decisions followed by every refusal."""
    return [
        {
            "node_id": row.get("node_id"),
            "requested_tier": row.get("requested_tier"),
            "served_tier": row.get("tier"),
            "provider": row.get("provider"),
            "model": row.get("model"),
            "decision": row.get("decision"),
        }
        for row in charges
    ] + [
        {
            "node_id": row.get("node_id"),
            "requested_tier": row.get("requested_tier"),
            "served_tier": None,
            "provider": None,
            "model": None,
            "decision": row.get("action", "refuse"),
        }
        for row in refusals
    ]


def _capture_run(args: Args, label: str, raw: dict[str, Any]) -> dict[str, Any]:
    """Turn one scenario into the complete, reviewable Part 1 evidence record."""
    outcome = raw["outcome"]
    result = outcome.result
    budget = outcome.budget
    journal = outcome.journal
    exported = export_run(
        journal,
        budget=budget,
        endpoint=args.otel_endpoint,
        principal=args.principal,
    )
    telemetry = exported.as_dict()
    totals = telemetry["totals"]
    trace_ids = totals["trace_ids"]
    trace_id = trace_ids[0] if len(trace_ids) == 1 else None
    query_base = trace_query_base(args)
    backend = None
    if query_base and trace_id and exported.exported_over_the_wire:
        backend = fetch_trace(
            query_base,
            trace_id,
            ready=lambda trace: len(trace.get("spans") or []) >= totals["spans"],
        )

    charges = list(budget.get("charges") or [])
    refusals = list(budget.get("refusal_log") or [])
    requested = {
        str(row.get("requested_tier"))
        for row in [*charges, *refusals]
        if row.get("requested_tier")
    }
    selections = _selection_rows(charges, refusals)

    return {
        "label": label,
        "prompt": args.task,
        "ceiling": raw["ceiling"],
        "run_id": result["run_id"],
        "status": result.get("status"),
        "final_answer": result.get("answer") or "",
        "requested_tiers": sorted(requested),
        "selections": selections,
        "tiers_charged": sorted({str(c["tier"]) for c in charges}),
        "models": sorted({str(c["model"]) for c in charges if c.get("model")}),
        "seconds": raw["seconds"],
        "transport_calls": raw["transport_calls"],
        "transport_failures": raw["transport_failures"],
        "ordered_events": journal["events"],
        "ledger": budget,
        "telemetry": telemetry,
        "trace_id": trace_id,
        "backend": backend,
    }


def run(args: Args) -> Proof:
    config = economics(args)
    policy = config.policy()
    ladder = config.ladder
    top, cheapest = ladder.most_capable, ladder.cheapest
    reserve = max(1.0 - config.thresholds.reserve_fraction, 1e-9)

    # An allowance between two rungs forces a downgrade; an allowance below the
    # cheapest rung forces a refusal. Both come from the config, not from here.
    below_top = ladder.downgrade(top) or cheapest
    between = (policy.project(below_top) + policy.project(top)) / 2
    scenarios = [
        ("declared", args.budget),
        ("generous", policy.project(top) * len(ladder.names) * 4 / reserve),
        ("tight", between / reserve),
        ("impossible", policy.project(cheapest) / 1000.0),
    ]

    transport, mode, detail = transport_for(args)
    proof = Proof(name="p2_budget_holds", args=args, mode=mode, mode_detail=detail)

    with tempfile.TemporaryDirectory(prefix="s15-p2-") as workspace:
        raw_runs = sync(_all_scenarios(args, scenarios, transport, Path(workspace)))
    runs = {label: _capture_run(args, label, raw) for label, raw in raw_runs.items()}

    for label, record in runs.items():
        budget = record["ledger"]
        proof.fact(label, (
            f"ceiling {record['ceiling']:.8f}  spent {budget['spent']:.8f}  "
            f"calls {budget['calls']}  downgrades {budget['downgrades']}  "
            f"branches {budget['branches']}  refusals {budget['refusals']}  "
            f"tiers {','.join(record['tiers_charged']) or '-'}"
        ))
    proof.fact("currency", config.pricing.currency)
    proof.fact("ladder", " < ".join(ladder.names))
    proof.fact("models charged", sorted({m for r in runs.values() for m in r["models"]}) or "-")
    proof.fact("trace ids", [record["trace_id"] for record in runs.values()])
    failures = sum(record["transport_failures"] for record in runs.values())
    proof.fact("transport failures", f"{failures} (gateway errors; no tokens reported, so not charged)")

    # 1. the ceiling holds, in every scenario
    breaches = {label: (record["ledger"]["spent"], record["ceiling"])
                for label, record in runs.items()
                if record["ledger"]["spent"] > record["ceiling"]}
    proof.check("no run spends past its ceiling", not breaches, breaches or "0 breaches")

    # 2. a downgrade (or a branch, which also lands on a cheaper rung) is observed
    tight = runs["tight"]
    proof.check("a tight allowance downgrades the tier the node asked for",
                tight["ledger"]["downgrades"] + tight["ledger"]["branches"] > 0,
                f"{tight['ledger']['downgrades']} downgrades, {tight['ledger']['branches']} branches, "
                f"requested {tight['requested_tiers']} -> charged {tight['tiers_charged']}")

    # 3. at exhaustion nothing is bought
    impossible = runs["impossible"]
    proof.check("an unaffordable ceiling refuses instead of overspending",
                impossible["ledger"]["calls"] == 0
                and impossible["ledger"]["refusals"] > 0
                and impossible["ledger"]["spent"] == 0.0,
                f"{impossible['ledger']['calls']} calls, {impossible['ledger']['refusals']} refusals, "
                f"spent {impossible['ledger']['spent']}")

    # 4. no call reached a provider without being metered
    gaps = {label: (record["transport_calls"], record["ledger"]["calls"])
            for label, record in runs.items()
            if record["transport_calls"] != record["ledger"]["calls"]}
    proof.check("every provider call that returned is metered", not gaps,
                gaps or f"{sum(r['ledger']['calls'] for r in runs.values())} calls, all charged")

    # 5. the declared run did real work within its ceiling
    declared = runs["declared"]
    proof.check("the declared budget produced a metered run",
                declared["ledger"]["calls"] > 0 and declared["ledger"]["spent"] > 0,
                f"{declared['ledger']['calls']} calls, spent {declared['ledger']['spent']:.8f}")

    unordered = {
        label: [event["sequence"] for event in record["ordered_events"]]
        for label, record in runs.items()
        if [event["sequence"] for event in record["ordered_events"]]
        != sorted({event["sequence"] for event in record["ordered_events"]})
    }
    proof.check("all four captures retain a strictly ordered event trace", not unordered,
                unordered or "four event tapes ordered by unique sequence")

    trace_ids = [record["trace_id"] for record in runs.values()]
    proof.check("every captured run has one unique trace id",
                all(trace_ids) and len(set(trace_ids)) == len(runs), trace_ids)

    cost_gaps = {
        label: abs(record["telemetry"]["totals"]["cost"] - record["ledger"]["spent"])
        for label, record in runs.items()
        if abs(record["telemetry"]["totals"]["cost"] - record["ledger"]["spent"]) >= 1e-12
    }
    proof.check("each trace cost equals its run ledger", not cost_gaps,
                cost_gaps or "four trace totals match four ledgers")

    wrong_models = [
        (label, charge.get("tier"), charge.get("model"), ladder.tier(charge["tier"]).model)
        for label, record in runs.items()
        for charge in record["ledger"].get("charges") or []
        if charge.get("tier") in ladder.names and charge.get("model") != ladder.tier(charge["tier"]).model
    ]
    proof.check("every served tier used its configured model", not wrong_models,
                wrong_models or sorted({m for record in runs.values() for m in record["models"]}))

    missing_answers = [
        label for label, record in runs.items()
        if record["ledger"]["calls"] > 0 and not record["final_answer"].strip()
    ]
    proof.check("every successful paid run retained its final answer", not missing_answers,
                missing_answers or "declared, generous and tight answers captured")
    proof.check("the refused run retained an explicit empty final answer",
                impossible["final_answer"] == "" and impossible["status"] == "failed",
                f"status={impossible['status']}, answer_chars={len(impossible['final_answer'])}")

    leaked = [
        label for label, record in runs.items()
        if record["telemetry"]["capture_content"]
        or args.task in str(record["telemetry"]["spans"])
        or record["final_answer"] and record["final_answer"] in str(record["telemetry"]["spans"])
    ]
    proof.check("prompt and completion capture remains disabled", not leaked,
                leaked or "no captured content in any of four traces")

    if args.otel_endpoint:
        backend_failures = {
            label: (record["backend"] or {}).get("reason", "not queried")
            for label, record in runs.items()
            if not record["backend"] or not record["backend"].get("ok")
        }
        proof.check("all four traces were fetched back from Jaeger by id", not backend_failures,
                    backend_failures or "four backend round trips succeeded")
    else:
        proof.check("Jaeger readback skipped because no OTLP endpoint was requested", True,
                    "run with --otel-endpoint to require backend readback")

    proof.record("runs", runs)
    return proof


if __name__ == "__main__":
    main(run, __doc__ or "")
