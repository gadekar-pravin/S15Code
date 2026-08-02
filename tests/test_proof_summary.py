"""The committable proof summary: what it keeps, and what it must never carry.

`proofs/out/` is gitignored because those artifacts hold per-call ledger rows,
journal payloads, final answers and fetched backend traces. The summary exists so
a reviewer can check a proof's numbers without being handed any of that, which
makes "drops `detail`, keeps `checks`" the invariant worth pinning: if a later
change moves a per-call row up out of `detail`, this test is what notices.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "proofs"))

from harness import summarise_artifact  # noqa: E402

PAYLOAD = {
    "proof": "p2_budget_holds",
    "ok": True,
    "mode": "live",
    "mode_detail": {"base_url": "http://127.0.0.1:8111"},
    "arguments": {"task": "any task", "budget": 0.02},
    "economics": {"directory": f"{ROOT}/proofs/config/pinned", "tier_models": {"economy": "some/model"}},
    "facts": {"declared": "ceiling 0.001  spent 0.00006588  calls 1"},
    "checks": [{"claim": "the ceiling holds", "ok": True, "observed": "0.00006588 <= 0.001"}],
    "detail": {"runs": [{"answer": "PRIVATE-ANSWER-PROSE", "ledger": [{"call_id": "PRIVATE-CALL-ROW"}]}]},
}


def test_the_summary_drops_detail_and_keeps_the_evidence() -> None:
    summary = summarise_artifact(PAYLOAD)

    assert "detail" not in summary
    assert summary["checks"] == PAYLOAD["checks"]
    assert summary["facts"] == PAYLOAD["facts"]
    assert summary["mode"] == "live"
    assert summary["redaction"]["dropped"] == ["detail"]


def test_no_per_call_record_survives_into_the_summary() -> None:
    """The point of the file: none of `detail`'s contents may leak into it."""
    rendered = str(summarise_artifact(PAYLOAD))

    assert "PRIVATE-ANSWER-PROSE" not in rendered
    assert "PRIVATE-CALL-ROW" not in rendered


def test_absolute_paths_are_rewritten_to_repo_relative() -> None:
    """A committed file should not carry whoever ran the proof home directory."""
    summary = summarise_artifact(PAYLOAD)

    assert summary["economics"]["directory"] == "proofs/config/pinned"
    assert str(ROOT) not in str(summary)


def test_the_summary_is_bound_to_the_artifact_it_came_from() -> None:
    summary = summarise_artifact(PAYLOAD, source="proofs/out/x.json", source_sha256="abc123")

    assert summary["redaction"]["source"] == "proofs/out/x.json"
    assert summary["redaction"]["source_sha256"] == "abc123"
