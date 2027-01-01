# Evaluation protocol

1. Freeze the corpus and targets. The bundled [queries](../benchmarks/datasets/synthetic.jsonl) have one or more target IDs per query. Their SHA-256 and the corpus fingerprint are in the [record](../benchmarks/reports/synthetic-v1.json).
2. Use a distinct temporary SQLite home. Run each of the four modes on the same eligible set. A query is scoped to its subject but not to a particular year or question number.
3. Save ranked IDs for each query, compute metrics per query and report the macro average. An absent target contributes zero reciprocal rank. Recall uses all labeled targets; Hit@K needs only one.
4. Preserve the initial run. Use a new output path for further experiments, then compare both rank changes and totals.

See [scores, limitations and commands](../benchmarks/reports/README.md). The tests recompute the stored metrics and replay lexical search. The optional backend tests compare SQLite and pgvector cosine scores; the neural integration test checks actual embeddings, re-ranking, preview and feedback.

## Scope

- These are regression examples, not a blind test. Unlabeled candidates can be relevant.
- The dataset is small enough that all candidates in a subject may reach the cross-encoder. Top-five saturation is expected.
- Higher scores here do not imply better teaching or user outcomes. Score changes should be interpreted alongside individual misses and the candidate pool.
- Optional improvements include independent labeling, holdout evaluation, a larger candidate pool and separate tests for evidence citation, generated explanation and grading.
