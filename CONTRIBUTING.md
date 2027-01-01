# Contributing

Start with the synthetic collection and Python 3.12. Use a new branch and focused commits. Run from the repository root.

~~~sh
uv sync --locked --all-extras
uv run --no-sync ruff check src tests scripts benchmarks examples
uv run --no-sync ruff format --check src tests scripts benchmarks examples
uv run --no-sync mypy src
uv run --no-sync python -m pytest -q tests/unit tests/e2e tests/integration/test_pdf.py
uv run --no-sync python scripts/verify_installation.py
uv run --no-sync python scripts/privacy.py
~~~

Provide synthetic reproduction cases for parsing and scoring issues. Add migrations rather than editing an applied one. Change the allowlist in `scripts/privacy.py` only after reviewing new file categories. Never submit a personal database, model files, credentials, source papers, notes or learner exports. For changes to relevance, retain the original scores and show individual rank changes as well as aggregate metrics.

The integration workflow starts an isolated test container. Neural tests are opt-in and should use local models. A missing optional dependency is not evidence of a successful integration. Tell reviewers which tests ran, which were skipped, and why.
