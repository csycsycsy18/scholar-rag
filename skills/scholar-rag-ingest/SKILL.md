---
name: scholar-rag-ingest
description: Use ScholarRAG for learning document or question ingestion, duplicate detection, revision review and evidence binding.
---

# Review an import

Use `scholar-rag doctor`, then `status`. Keep raw inputs outside the checkout. Preview only the user-selected source, for example `scholar-rag ingest PATH --key course/notes --subject cs`. Inspect the logical key, digest, version and planned changes. For a PDF with a commentary appendix use the verified first appendix page via `--appendix-from N`.

Only on a requested write, repeat the same input with `--apply --expect TOKEN`. On uncertain outcome read `docs history --key KEY` before retrying. Never implicitly activate a historical version. Bind only a verified current main-text chunk to a matching topic.

For question sheets use `split` as a draft generator; manually verify numbering, material, answers and topic labels before `import-questions`. In a model-enabled profile, `index` previews missing vectors and `index --apply` sends study text to the configured loopback encoder. Keep the synthetic demonstration separate from personal content.
