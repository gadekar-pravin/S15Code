"""The denial-of-wallet proof reports why Jaeger readback can or cannot run."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "proofs"))

from p3_denial_of_wallet import _trace_readback_state  # noqa: E402


def test_readback_is_ready_only_with_an_endpoint_query_and_unique_trace_id():
    args = SimpleNamespace(otel_endpoint="http://collector.example:4318/v1/traces")
    assert _trace_readback_state(args, "http://jaeger.example:16686", ["trace-a"]) == (
        "ready",
        "trace-a",
    )


@pytest.mark.parametrize(
    ("query", "trace_ids"),
    [
        (None, ["trace-a"]),
        ("http://jaeger.example:16686", []),
        ("http://jaeger.example:16686", ["trace-a", "trace-b"]),
    ],
)
def test_configured_endpoint_reports_missing_readback_prerequisites(query, trace_ids):
    args = SimpleNamespace(otel_endpoint="http://collector.example:4318/v1/traces")
    assert _trace_readback_state(args, query, trace_ids) == ("missing_prerequisites", None)


def test_no_endpoint_is_an_intentional_readback_skip():
    args = SimpleNamespace(otel_endpoint=None)
    assert _trace_readback_state(args, None, []) == ("skipped_no_endpoint", None)
