# ScholarRAG

[**v1.0.0**](https://github.com/csycsycsy18/scholar-rag/releases/tag/v1.0.0) · Python 3.12–3.14 · [MIT](LICENSE)

[中文](README.md) · [Retrieval results](benchmarks/reports/README.md) · [Privacy](SECURITY.md)

ScholarRAG is a Python package and JSON CLI for evidence-based study. It connects versioned course notes to practice items and uses graded attempts to plan reviews. It runs without an LLM. A host assistant can use the returned evidence to teach a lesson.

## Try it locally

With Python 3.12 and uv available, run these commands from a checkout.

~~~sh
uv sync --locked --python 3.12 --no-python-downloads
uv run --no-sync python scripts/verify_installation.py
uv run --no-sync scholar-rag demo
uv run --no-sync scholar-rag search "library workshop" --subject english --distinct
uv run --no-sync scholar-rag quiz preview --subject english --group 2024/Text1
uv run --no-sync scholar-rag overview
~~~

The smoke test uses a temporary home. The demo command initializes a separate local store under `SCHOLAR_HOME` or `~/.local/share/scholar-rag`. Use one home per collection. The package includes 48 original exercises and four guides across computer science, English, mathematics and political theory. The examples are fictional, not historical papers. The demo does not require credentials or network services.

## Modes

- **Portable** — SQLite, bilingual BM25, explicit version activation, bound source passages and manual or objective grading.
- **Local neural search** — Ollama text embeddings by field, rank fusion and an optional ONNX INT8 BGE cross-encoder. The model directory and loopback service are opt-in. No model is downloaded by search.
- **PostgreSQL** — psycopg and pgvector on separate, loopback-only development and test profiles. Only the project's names and ports are accepted. The package does not import existing PostgreSQL service profiles.
- **Host integrations** — four repository-scoped [skill templates](skills) and a note-draft guard. No Notion credentials, automatic installs or remote note writes.

## Evidence and practice

Use `ingest` or `import-questions` to review a plan, then repeat with `--apply --expect TOKEN` for a deliberate write. Replaying historical content does not change the active revision. Only current, verified main-text chunks can be bound to topics.

A quiz preview does not persist answers. Use the preview UUID with the same options and `quiz start` to create the set. Responses go to `quiz submit` through stdin. Manually reviewed answers remain pending until `quiz grade`. Recent graded work, distinct-item coverage, due errors and previously unseen questions are tracked separately.

The public benchmark uses 32 queries on small, per-subject candidate pools. Single-vector retrieval hit 29 targets at rank one; fusion and re-ranking hit 28. All four routes and the evaluation limitations are [documented with per-query results](benchmarks/reports/README.md). To reproduce sparse retrieval, run `uv run --no-sync python benchmarks/evaluate.py`.

See [architecture](docs/architecture.md), [deployment](docs/deployment.md), [examples](examples) and [contribution guidelines](CONTRIBUTING.md). The package is designed for a single learner. It contains no hosted generation service, historical test papers, user notes or pretrained weights.

## License

Project code, documentation and original demo content are available under the [MIT License](LICENSE). Dependencies and separately downloaded models retain their own terms. Importing a document does not change its ownership or grant permission to redistribute it.
