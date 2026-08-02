"""Part 1's four p2 runs retain enough evidence to audit routing and spend."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "proofs"))

from harness import Args  # noqa: E402
from p2_budget_holds import _selection_rows, run  # noqa: E402

from s15code.economics import EconomicsConfig  # noqa: E402

PROMPT = (
    "Explain how a write-ahead log enables crash recovery, including the ordering invariant and what "
    "recovery does after a crash. Answer in two concise paragraphs."
)
CONFIG = ROOT / "proofs" / "config" / "incident_triage_latest_20260802"


def test_part1_four_run_capture_is_complete_and_exercises_the_ladder():
    ladder = EconomicsConfig.load(CONFIG).ladder
    proof = run(
        Args(
            task=PROMPT,
            budget=0.001,
            principal="tests/part1",
            offline=True,
            base_url="http://127.0.0.1:1",
            otel_endpoint=None,
            respond_as="text",
            config_dir=str(CONFIG),
            live_embeddings=False,
            label="",
        )
    )

    assert proof.ok
    runs = proof.detail["runs"]
    assert list(runs) == ["declared", "generous", "tight", "impossible"]
    assert {record["prompt"] for record in runs.values()} == {PROMPT}
    assert len({record["trace_id"] for record in runs.values()}) == 4

    below_top = ladder.downgrade(ladder.most_capable)
    assert below_top is not None
    expected = {
        "declared": ladder.cheapest,
        "generous": ladder.most_capable,
        "tight": below_top,
    }
    for label, tier in expected.items():
        record = runs[label]
        sequences = [event["sequence"] for event in record["ordered_events"]]
        assert sequences == sorted(set(sequences))
        assert record["tiers_charged"] == [tier.name]
        assert record["models"] == [tier.model]
        assert record["final_answer"]
        assert record["ledger"]["charges"]
        assert record["telemetry"]["capture_content"] is False

    refused = runs["impossible"]
    assert refused["requested_tiers"] == [ladder.most_capable.name]
    assert refused["selections"] == [
        {
            "node_id": "answer",
            "requested_tier": ladder.most_capable.name,
            "served_tier": None,
            "provider": None,
            "model": None,
            "decision": "refuse",
        }
    ]
    assert refused["ledger"]["charges"] == []
    assert refused["ledger"]["refusal_log"]
    assert refused["final_answer"] == ""


def test_selection_rows_retain_charges_and_later_refusals():
    charged = {
        "node_id": "first",
        "requested_tier": "requested-a",
        "tier": "served-a",
        "provider": "provider-a",
        "model": "model-a",
        "decision": "downgrade",
    }
    refused = {"node_id": "second", "requested_tier": "requested-b", "action": "refuse"}

    assert _selection_rows([charged], [refused]) == [
        {
            "node_id": "first",
            "requested_tier": "requested-a",
            "served_tier": "served-a",
            "provider": "provider-a",
            "model": "model-a",
            "decision": "downgrade",
        },
        {
            "node_id": "second",
            "requested_tier": "requested-b",
            "served_tier": None,
            "provider": None,
            "model": None,
            "decision": "refuse",
        },
    ]
