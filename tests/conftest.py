from __future__ import annotations

import pytest

#: Everything that switches tracing on or renames the service
#: (`s15code/telemetry/spans.py`).
#:
#: `s15code/main.py` calls `load_dotenv()` at import, so a developer's `.env` is
#: live for every test that boots the app. Exporting to the Jaeger in
#: `glc_v4/docker-compose.observability.yml` is the documented way to watch a run
#: — and doing it used to turn the suite red on the assertions that tracing and
#: content capture are *off*, e.g. `exported_over_the_wire is False` in
#: test_budget_runtime.py. CI never reproduced it, because CI has no `.env`, so
#: it failed only for whoever enabled the feature under test.
#:
#: `S15_A2A_GRPC_ENABLED` below is pinned for the same reason; this is the rest
#: of that idea. Tests that want tracing on still set these afterwards.
_TELEMETRY_ENV = (
    "S15_OTEL_CAPTURE_CONTENT",
    "S15_OTEL_EXPORTER_ENDPOINT",
    "S15_OTEL_SERVICE_NAME",
)


@pytest.fixture(autouse=True)
def _isolated_state(monkeypatch, tmp_path):
    for var in _TELEMETRY_ENV:
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("S15_DATA_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("S15_A2A_GRPC_ENABLED", "0")
    monkeypatch.setenv("S15_SANDBOX_ROOT", str(tmp_path / "sandbox"))
    (tmp_path / "sandbox").mkdir()


@pytest.fixture
def app_client():
    from fastapi.testclient import TestClient

    from s15code.main import app

    with TestClient(app) as client:
        yield client
