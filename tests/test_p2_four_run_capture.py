"""Part 1's four p2 runs retain enough evidence to audit routing and spend."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "proofs"))

from harness import Args  # noqa: E402
from p2_budget_holds import run  # noqa: E402

PROMPT = (
    "Explain how a write-ahead log enables crash recovery, including the ordering invariant and what "
    "recovery does after a crash. Answer in two concise paragraphs."
)
CONFIG = ROOT / "proofs" / "config" / "incident_triage_latest_20260802"


def test_part1_four_run_capture_is_complete_and_exercises_the_ladder():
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

    expected = {
        "declared": ("economy", "deepseek/deepseek-v4-flash-0731"),
        "generous": ("frontier", "gpt-5.6-terra"),
        "tight": ("standard", "gemini-3.5-flash-lite"),
    }
    for label, (tier, model) in expected.items():
        record = runs[label]
        sequences = [event["sequence"] for event in record["ordered_events"]]
        assert sequences == sorted(set(sequences))
        assert record["tiers_charged"] == [tier]
        assert record["models"] == [model]
        assert record["final_answer"]
        assert record["ledger"]["charges"]
        assert record["telemetry"]["capture_content"] is False

    refused = runs["impossible"]
    assert refused["requested_tiers"] == ["frontier"]
    assert refused["selections"] == [
        {
            "node_id": "answer",
            "requested_tier": "frontier",
            "served_tier": None,
            "provider": None,
            "model": None,
            "decision": "refuse",
        }
    ]
    assert refused["ledger"]["charges"] == []
    assert refused["ledger"]["refusal_log"]
    assert refused["final_answer"] == ""
