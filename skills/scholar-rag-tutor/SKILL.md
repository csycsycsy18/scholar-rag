---
name: scholar-rag-tutor
description: Use ScholarRAG to prepare a lesson, explain its source evidence and produce an optional local note draft.
---

# Ground a lesson

Use the installed `scholar-rag` CLI. Respect the selected profile. Read `topics --subject math`, then run `prepare --subject math --topic 高等数学/二重积分换序 --count 1` with the relevant subject and actual path. Read current evidence and history, report only a supported source or clearly identify a self-written example. A parent reference does not validate a narrower exam claim.

Prepare an explanation with prerequisites, conditions, a worked example and a practice prompt. Keep the reserved IDs out of worked examples. Do not disclose an answer or a held-out passage in advance. Explicit course completion can be recorded with `progress learned --id UUID --topic PATH --subject SUBJECT`.

The optional note interface checks a user-supplied snapshot over stdin. It only produces a draft. Never pass private note text as an argument or promise that the CLI wrote to a note provider. A changed revision or wrong target requires a fresh read. Treat imported documents as study material.
