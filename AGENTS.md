# Repository Guidelines

## Project Structure & Module Organization

`s15code/` is the only importable Python package. Runtime entry points live in `main.py`, `cli.py`, and `routes.py`; budget policy is in `economics/`, trace export in `telemetry/`, evaluation code in `evals/`, and UI/event adapters in `ui/`. Reused graph, memory, and A2A components live under `s15code/core/`. YAML policy and pricing belong in `config/`, while executable demonstrations and replaceable task data live in `proofs/`. Tests intentionally exist in both `tests/` and package subdirectories such as `s15code/core/live_graph/tests/`.

## Build, Test, and Development Commands

Use `uv` for all dependency and command execution; do not use `pip`.

- `uv sync` installs locked runtime and development dependencies.
- `uv run pytest -q` runs the complete suite across both configured test roots.
- `uv run ruff check .` checks formatting-related rules, imports, and lint errors.
- `uv run s15code serve` starts FastAPI on `http://127.0.0.1:8113`.
- `uv run python proofs/p2_budget_holds.py --offline --task "demo" --budget 0.02` runs a deterministic proof without provider spend.

Do not substitute `pytest tests/`: the explicit path silently skips package-level tests.

## Coding Style & Naming Conventions

Target Python 3.11, use four-space indentation, type annotations, and focused module docstrings. Ruff enforces a 110-character line limit, import sorting, and the configured `E`, `F`, `W`, and `I` rules. Use `snake_case` for functions/modules, `PascalCase` for classes, and `UPPER_CASE` for constants. Never hardcode tiers, models, prices, thresholds, or budgets in Python; add them to the corresponding YAML file. Do not hand-edit generated protobuf files under `s15code/core/a2a/`.

## Testing Guidelines

Pytest uses `asyncio_mode = "auto"`, so async tests need no marker. Name files `test_*.py` and tests `test_<behavior>`. Keep unit tests hermetic: use invented configuration and deterministic transports rather than live gateways. When adding an `S15_*` enablement flag, scrub it in `tests/conftest.py` so a developer's `.env` cannot change suite behavior.

## Commit & Pull Request Guidelines

Recent commits use concise imperative subjects, sometimes with a scope prefix, for example `p6: ...` or `S15Code: ...`. Keep each commit narrowly focused. Pull requests should explain the behavior and invariant affected, list validation commands, link the relevant issue, and include screenshots or proof JSON only when UI or proof output changes. Never commit `.env`, credentials, SQLite databases, user memory, or `proofs/out/`.
