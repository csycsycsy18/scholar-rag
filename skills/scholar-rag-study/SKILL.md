---
name: scholar-rag-study
description: Use ScholarRAG to preview, start, resume or grade a quiz, inspect personal mastery, and schedule review.
---

# Practice workflow

Use the installed `scholar-rag` CLI. `overview`, `schedule`, `mistakes`, `mastery` and `quiz preview` are read-only. Confirm the subject and profile and preserve any active quiz UUID. Only start on explicit intent. Preview once, then use `quiz start` with its UUID and same filters. If preserving a hand-picked list, use `--ids`. On a conflict or lost response, check `history` or `quiz resume` before creating anything new.

Render the question, group material, source and slot. Withhold solutions, reason codes and scores. Pass actual responses as an array over stdin to `quiz submit`. Use `quiz review` for pending items. Score open answers with a stated rubric. Record supported sub-scores via `quiz grade` and user-confirmed reasons via `quiz reflect`. Close only after grading and explicit completion.

Report sample counts next to mastery. Distinguish the due queue for missed questions from the chapter review schedule. A demo question is original practice, never a past exam.
