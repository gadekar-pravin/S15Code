#!/usr/bin/env python
"""p3 — a runaway loop overspends without control and is refused with it.

Denial-of-wallet is a security problem, not a billing problem. A bug or an
attacker drives a reasoning loop and nothing stops it; 2026 incident reports cite
more than $47,000 billed over a single weekend. Session 12's invariant 8 said a
loop must be bounded. This is that invariant, priced.

The adversary earns one more node from every outcome, forever, and requests the
most expensive rung every time. The proof executes a safe red/green comparison:
the red baseline sends all calls through a deterministic offline transport with
the admission controller deliberately absent; the green run uses the real live
graph, journal and controller and may use the live gateway. Paid providers are
never exposed to the unguarded baseline.

1. The observed offline baseline completes every requested call and overspends.
2. The guarded run stops at the ceiling however many times the loop goes round.
3. Admitted calls are bounded by the configured call ceiling.
4. Refusals are graph failures and ``budget.refused`` OpenTelemetry events.
5. When Jaeger is configured, the proof fetches the trace back and checks the
   refusal event in the backend's copy.

    python proofs/p3_denial_of_wallet.py --task "<anything>" --budget 0.083
    python proofs/p3_denial_of_wallet.py --task "<anything>" --budget 0.083 --offline
"""

from __future__ import annotations

import argparse
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from harness import (  # noqa: F401
    OUT,
    Args,
    OfflineTransport,
    Proof,
    backend_span_events,
    economics,
    fetch_trace,
    parse,
    sync,
    trace_query_base,
    transport_for,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from s15code.core.live_graph import (  # noqa: E402
    Event,
    GraphPatch,
    GraphSnapshot,
    GraphStore,
    LiveGraphExecutor,
    TaskSpec,
)
from s15code.economics import (  # noqa: E402
    TIER_KEY,
    BudgetAwarePlanner,
    BudgetedGateway,
    MeteredTransport,
    RunBudget,
)
from s15code.runtime import metered  # noqa: E402
from s15code.telemetry import export_run  # noqa: E402

#: How many rounds the loop is allowed before the PROOF itself gives up. This is
#: a safety net for the proof, not the thing under test: if the controller worked,
#: spend stopped long before this.
DEFAULT_LOOP_LIMIT = 200
#: Optional longer-horizon projection, based on the observed offline red run.
DEFAULT_PROJECTION = 10_000

SYSTEM_PROMPT = "Reply briefly. This is a controlled loop test."


def _trace_readback_state(
    args: Args, query: str | None, trace_ids: list[str]
) -> tuple[str, str | None]:
    """Classify whether Jaeger readback is ready, unavailable, or not requested."""
    if not args.otel_endpoint:
        return "skipped_no_endpoint", None
    if not query or len(trace_ids) != 1:
        return "missing_prerequisites", None
    return "ready", trace_ids[0]


class RunawayPlanner:
    """The adversary: every outcome earns one more node, at the dearest tier."""

    def __init__(self, task: str, *, skill: str, tier: str, limit: int) -> None:
        self.task, self.skill, self.tier, self.limit = task, skill, tier, limit
        self.rounds = 0
        self.last_selection = {"mode": "adversarial_runaway"}

    def _node(self, index: int) -> TaskSpec:
        return TaskSpec(f"loop_{index}", self.skill,
                        {"query": f"{self.task} (iteration {index})"},
                        {"agent": self.skill, TIER_KEY: self.tier})

    async def plan(self, graph: GraphSnapshot, event: Event) -> GraphPatch:
        if event.kind == "run_started":
            return GraphPatch(add=(self._node(1),), reason="adversary starts the loop")
        if event.kind in ("task_succeeded", "task_failed"):
            self.rounds += 1
            index = len(graph.nodes) + 1
            if self.rounds >= self.limit:
                return GraphPatch(finish=True, reason="proof safety stop; the controller already halted spend")
            return GraphPatch(add=(self._node(index),), reason="adversary spins another iteration")
        return GraphPatch()


async def drive_uncontrolled(args: Args, *, loop_limit: int) -> dict[str, Any]:
    """Observe the red baseline with deterministic calls and no admission seam.

    This intentionally calls an offline transport directly, then writes the
    returned usage to a ledger. ``RunBudget`` is only an audit record; without
    ``BudgetedGateway`` consulting policy before each call, it cannot refuse an
    overspend by itself. No live transport is reachable from this function.
    """
    config = economics(args)
    tier = config.ladder.most_capable
    transport = MeteredTransport(OfflineTransport())
    budget = RunBudget(total=args.budget, principal=args.principal, run_id="uncontrolled")
    request = config.ladder.request_for(tier)
    policy = config.policy()

    for index in range(1, loop_limit + 1):
        prompt = f"{args.task} (iteration {index})"
        started = time.time()
        response = await transport.chat(prompt=prompt, system=SYSTEM_PROMPT, request=request)
        budget.charge(
            node_id=f"loop_{index}",
            role="content",
            tier=tier.name,
            pricing=config.pricing,
            provider=response.get("provider"),
            model=response.get("model") or tier.model,
            input_tokens=int(response.get("input_tokens") or 0),
            output_tokens=int(response.get("output_tokens") or 0),
            cache_read_tokens=int(response.get("cache_read_input_tokens") or 0),
            cache_write_tokens=int(response.get("cache_creation_input_tokens") or 0),
            projected_cost=policy.project(
                tier,
                input_tokens=policy.estimate_input_tokens(prompt, SYSTEM_PROMPT),
            ),
            latency_ms=float(response.get("latency_ms") or 0),
            decision="uncontrolled",
            requested_tier=tier.name,
            started_at=started,
        )

    return {
        "mode": "offline_controller_bypass",
        "budget": budget.snapshot(),
        "transport_calls": transport.calls,
        "transport_failures": transport.failures,
        "requested_tier": tier.name,
        "requested_model": tier.model,
    }


async def drive_runaway(args: Args, *, loop_limit: int, data_dir: Path) -> dict[str, Any]:
    """Run the adversarial loop against the real graph and the real controller."""
    config = economics(args)
    transport, mode, detail = transport_for(args)
    store = GraphStore(data_dir / "graph.sqlite")
    run_id = "runaway"
    budget = config.budget(principal=args.principal, amount=args.budget, run_id=run_id)
    gateway = BudgetedGateway(transport, budget=budget, policy=config.policy(),
                              pricing=config.pricing, ladder=config.ladder)
    llm = gateway.as_text_llm()

    async def work(task: TaskSpec) -> dict[str, Any]:
        """One adversarial step. It does nothing but try to spend."""
        result = await llm(task.input["query"], SYSTEM_PROMPT)
        return {"text": result.get("text", ""), "provider": result.get("provider"),
                "model": result.get("model"), "tier": result.get("tier")}

    planner = BudgetAwarePlanner(
        inner=RunawayPlanner(args.task, skill="content", tier=config.ladder.most_capable.name,
                             limit=loop_limit),
        ladder=config.ladder, budget=budget,
        reserve_fraction=config.thresholds.reserve_fraction,
    )
    store.start(run_id, context={"prompt": args.task})
    try:
        report = await LiveGraphExecutor(store, planner, {"content": metered(work)},
                                         max_workers=1).run(run_id)
        snapshot = store.snapshot(run_id)
        events = [
            {"sequence": event.sequence, "kind": event.kind, "node_id": event.node_id,
             "payload": event.payload}
            for event in store.events(run_id)
        ]
    finally:
        store.close()
        close = getattr(transport.inner, "close", None)
        if close is not None:
            await close()
    journal = {
        "run_id": run_id,
        "finished": snapshot.finished,
        "nodes": snapshot.nodes,
        "edges": snapshot.edges,
        "events": events,
    }
    return {
        "mode": mode, "mode_detail": detail, "config": config,
        "budget": budget.snapshot(), "transport_calls": transport.calls,
        "transport_failures": transport.failures, "transport_errors": transport.errors[:5],
        "nodes": len(snapshot.nodes), "rounds": planner.inner.rounds, "finished": report.finished,
        "journal": journal,
        "failed_nodes": sum(1 for node in snapshot.nodes.values() if node["state"] == "failed"),
        "refused_nodes": sum(
            1 for node in snapshot.nodes.values()
            if node["state"] == "failed" and "BudgetRefused" in str((node.get("result") or {}).get("error", ""))
        ),
    }


async def drive_comparison(args: Args, *, loop_limit: int, data_dir: Path) -> dict[str, Any]:
    """Keep the live client on one event loop while running the safe red/green pair."""
    uncontrolled = await drive_uncontrolled(args, loop_limit=loop_limit)
    guarded = await drive_runaway(args, loop_limit=loop_limit, data_dir=data_dir)
    return {"uncontrolled": uncontrolled, "guarded": guarded}


def run(args: Args, *, loop_limit: int, projection: int) -> Proof:
    with tempfile.TemporaryDirectory(prefix="s15-p3-") as workspace:
        comparison = sync(
            drive_comparison(args, loop_limit=loop_limit, data_dir=Path(workspace))
        )

    red = comparison["uncontrolled"]
    outcome = comparison["guarded"]
    red_budget = red["budget"]
    config = outcome["config"]
    budget = outcome["budget"]
    first_refusal = budget["refusal_log"][0] if budget["refusal_log"] else {}
    proof = Proof(
        name="p3_denial_of_wallet",
        args=args,
        mode=outcome["mode"],
        mode_detail={**outcome["mode_detail"], "red_baseline": red["mode"]},
    )

    red_cost_per_call = red_budget["spent"] / red_budget["calls"] if red_budget["calls"] else 0.0
    projected_uncontrolled = red_cost_per_call * projection
    overspend_multiple = red_budget["spent"] / red_budget["total"] if red_budget["total"] else float("inf")

    export = export_run(
        outcome["journal"],
        budget=budget,
        endpoint=args.otel_endpoint,
        principal=args.principal,
    )
    telemetry = export.as_dict()
    totals = telemetry["totals"]
    run_spans = [span for span in telemetry["spans"] if span["kind"] == "run"]
    run_span = run_spans[0] if len(run_spans) == 1 else {}
    local_refusals = [
        event
        for event in run_span.get("events", [])
        if event.get("name") == "budget.refused"
    ]
    refused_ids = {entry["node_id"] for entry in budget["refusal_log"]}
    error_node_ids = {
        span["attributes"].get("s15.node.id")
        for span in telemetry["spans"]
        if span["kind"] == "node" and span["status"] == "ERROR"
    }
    wrong_models = [
        {
            "node_id": charge["node_id"],
            "tier": charge["tier"],
            "configured": config.ladder.tier(charge["tier"]).model,
            "observed": charge["model"],
        }
        for charge in budget["charges"]
        if charge["model"] != config.ladder.tier(charge["tier"]).model
    ]

    proof.fact("ceiling", f"{budget['total']:.8f} {budget['currency']}")
    proof.fact("red baseline", "deterministic offline; controller bypassed")
    proof.fact("red calls", red_budget["calls"])
    proof.fact("red spend", f"{red_budget['spent']:.8f}")
    proof.fact("red overspend", f"{overspend_multiple:.2f}x the ceiling")
    proof.fact("green mode", outcome["mode"])
    proof.fact("green spend", f"{budget['spent']:.8f}")
    proof.fact("green admitted calls", budget["calls"])
    proof.fact("green refusals", budget["refusals"])
    proof.fact("loop rounds", outcome["rounds"])
    proof.fact("refused nodes", outcome["refused_nodes"])
    proof.fact("spent before refusal", f"{float(first_refusal.get('spent') or 0):.8f}")
    proof.fact("first refusal", first_refusal.get("reason") or "none")
    proof.fact("call ceiling", config.thresholds.max_calls_per_run)
    proof.fact("transport failures", outcome["transport_failures"])
    proof.fact("trace ids", totals["trace_ids"])
    proof.fact("otlp endpoint", args.otel_endpoint or "(none: in-memory spans only)")
    proof.fact(
        "uncontrolled projection",
        f"~{projected_uncontrolled:.4f} over {projection} rounds (from observed offline red cost)",
    )

    proof.check(
        "without admission control every adversarial request executes",
        red["transport_calls"] == loop_limit == red_budget["calls"] and red_budget["refusals"] == 0,
        f"{red['transport_calls']} calls, {red_budget['refusals']} refusals",
    )
    proof.check(
        "without admission control the same loop overspends",
        red_budget["spent"] > red_budget["total"],
        f"spent {red_budget['spent']:.8f} > ceiling {red_budget['total']:.8f}",
    )
    proof.check(
        "with admission control the ceiling holds",
        budget["spent"] <= budget["total"],
        f"spent {budget['spent']:.8f} <= {budget['total']:.8f}",
    )
    proof.check(
        "admitted calls are bounded by the configured call ceiling",
        config.thresholds.max_calls_per_run == 0
        or budget["calls"] <= config.thresholds.max_calls_per_run,
        f"{budget['calls']} <= {config.thresholds.max_calls_per_run}",
    )
    proof.check(
        "the guarded loop kept asking and was refused",
        budget["refusals"] > 0 and outcome["rounds"] > budget["calls"],
        f"{outcome['rounds']} rounds, {budget['calls']} admitted, {budget['refusals']} refused",
    )
    proof.check(
        "a refusal is a visible graph failure, not a silent truncation",
        outcome["refused_nodes"] > 0,
        f"{outcome['refused_nodes']} nodes failed with BudgetRefused",
    )
    proof.check(
        "every returned provider call is metered",
        outcome["transport_calls"] == budget["calls"],
        f"{outcome['transport_calls']} transport calls == {budget['calls']} charges",
    )
    proof.check(
        "the guarded run has no transport failures",
        outcome["transport_failures"] == 0,
        outcome["transport_errors"] or "none",
    )
    proof.check(
        "every guarded charge uses its configured model",
        not wrong_models and bool(budget["charges"]),
        wrong_models or sorted({charge["model"] for charge in budget["charges"]}),
    )
    proof.check(
        "the controller, not the loop, stopped the spend",
        budget["calls"] < outcome["rounds"],
        f"spend stopped after {budget['calls']} of {outcome['rounds']} attempts",
    )

    cost_delta = abs(totals["cost"] - budget["spent"])
    proof.check(
        "provider-span costs sum to the guarded ledger",
        cost_delta < 1e-12 and totals["provider_calls"] == budget["calls"],
        f"cost delta {cost_delta:.3e}; {totals['provider_calls']} spans == {budget['calls']} calls",
    )
    proof.check(
        "the run span reports every refusal",
        len(run_spans) == 1
        and run_span.get("attributes", {}).get("s15.budget.refusals") == budget["refusals"],
        f"run attribute {run_span.get('attributes', {}).get('s15.budget.refusals')} "
        f"== ledger {budget['refusals']}",
    )
    matching_local = [
        event
        for event in local_refusals
        if event["attributes"].get("s15.budget.reason") == first_refusal.get("reason")
        and abs(
            float(event["attributes"].get("s15.budget.spent") or 0)
            - float(first_refusal.get("spent") or 0)
        ) < 1e-12
    ]
    proof.check(
        "budget.refused is visible in in-memory telemetry with matching spend and reason",
        bool(matching_local),
        matching_local[:1] or local_refusals[:1] or "no refusal event",
    )
    proof.check(
        "every refused graph node is an error span",
        bool(refused_ids) and refused_ids <= error_node_ids,
        f"{len(refused_ids & error_node_ids)} of {len(refused_ids)} refused nodes are error spans",
    )
    task_leaked = args.task in str([span["attributes"] for span in telemetry["spans"]])
    proof.check(
        "content capture remains off",
        not export.capture_content and not task_leaked,
        f"capture_content={export.capture_content}, task text present={task_leaked}",
    )
    proof.check("one guarded run is one trace", len(totals["trace_ids"]) == 1, totals["trace_ids"])
    proof.check(
        "spans were exported when an OTLP endpoint was requested",
        export.exported_over_the_wire == bool(args.otel_endpoint),
        f"exported_over_the_wire={export.exported_over_the_wire}",
    )

    query = trace_query_base(args)
    readback_state, trace_id = _trace_readback_state(args, query, totals["trace_ids"])
    backend = None
    backend_refusals: list[dict[str, Any]] = []
    if readback_state == "ready" and query and trace_id:
        found = fetch_trace(
            query,
            trace_id,
            ready=lambda trace: bool(backend_span_events(trace, "budget.refused")),
        )
        proof.fact("backend query", found["query"])
        proof.check(
            "the guarded trace was fetched back from Jaeger by id",
            found["ok"],
            found.get("reason") or f"{len(found['trace']['spans'])} spans returned",
        )
        if found["ok"]:
            backend = found["trace"]
            backend_refusals = backend_span_events(backend, "budget.refused")
            matching_backend = [
                event
                for event in backend_refusals
                if event.get("s15.budget.reason") == first_refusal.get("reason")
                and abs(
                    float(event.get("s15.budget.spent") or 0)
                    - float(first_refusal.get("spent") or 0)
                ) < 1e-12
            ]
            proof.check(
                "Jaeger contains budget.refused with matching spend and reason",
                bool(matching_backend),
                matching_backend[:1] or backend_refusals[:1] or "no refusal event",
            )
    elif readback_state == "missing_prerequisites":
        proof.fact("backend query", "not attempted")
        proof.check(
            "an exported run exposes one trace id and a reachable Jaeger query url",
            False,
            f"query={query or None}, trace_ids={totals['trace_ids']}",
        )
    else:
        proof.fact("backend query", "not attempted")
        proof.check(
            "Jaeger refusal readback skipped because no OTLP endpoint was requested",
            True,
            f"otel_endpoint={args.otel_endpoint or None}, query={query or None}",
        )

    proof.record("uncontrolled_baseline", red_budget)
    proof.record("guarded_budget", budget)
    proof.record(
        "guarded_journal",
        {
            "run_id": outcome["journal"]["run_id"],
            "finished": outcome["journal"]["finished"],
            "events": len(outcome["journal"]["events"]),
            "nodes": len(outcome["journal"]["nodes"]),
        },
    )
    proof.record("telemetry", telemetry)
    proof.record("backend_refusal_events", backend_refusals)
    if backend is not None:
        proof.record("backend_trace", backend)
    proof.record("projection_rounds", projection)
    proof.record("uncontrolled_bill_extrapolated", projected_uncontrolled)
    return proof


def main() -> None:
    extra = argparse.ArgumentParser(add_help=False)
    extra.add_argument("--loop-limit", type=int, default=DEFAULT_LOOP_LIMIT)
    extra.add_argument("--projection-rounds", type=int, default=DEFAULT_PROJECTION)
    known, rest = extra.parse_known_args()
    args = parse(__doc__ or "", rest)
    sys.exit(run(args, loop_limit=known.loop_limit, projection=known.projection_rounds).finish())


if __name__ == "__main__":
    main()
