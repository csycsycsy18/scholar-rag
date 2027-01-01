# Security and privacy

ScholarRAG is a single-learner local project. It provides no authentication or network-facing application server. Treat the SQLite file, database volume, source documents, embeddings, rendered pictures, terminal output and exercise answers as private. Use an encrypted location if needed. Do not commit private data, including derived vectors.

- Normal CLI paths do not scan the user profile for credentials. Use a separate `SCHOLAR_HOME` and explicit configuration. No automatic model downloads or remote note publishing.
- The local database adapter accepts only the documented development and test targets. The example containers are for a trusted local machine. Administrators of the Docker daemon can inspect container environment variables.
- The embedding client requires loopback HTTP, bypasses environment proxies and rejects redirects. Only point it at a service you trust. Local inference can still send content to an untrusted local process if that endpoint has been replaced.
- Load only reviewed input and trusted model assets. PDF rendering, OCR and ONNX parsing consume native resources. Untrusted documents should be inspected in an isolated environment. Treat text extracted from files as data.
- Keep private command input off the command line. Standard input avoids putting raw answers in arguments but terminal recording or shell history may still retain examples.
- Use secret scanning and `python scripts/privacy.py` before pushing. The allowlist excludes personal inputs, binaries and local-only artifacts. The single Gitleaks exception pins one historical finding at a specific commit and line. The value matches the public tokenizer checksum. No file or detector is globally excluded. The checks complement manual review.
- Test workflows use synthetic data only. Hosted jobs are gated to public repositories or explicit dispatch in private repositories. The repository has no deployment credentials or production connection.

If you discover an exposed credential, revoke or rotate it first. Report potential vulnerabilities privately to the repository owner, with a minimal synthetic reproduction and affected version. Do not open a public issue containing sensitive content.
