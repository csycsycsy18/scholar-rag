---
name: scholar-rag-search
description: Use this adapter when the user asks ScholarRAG to find questions by topic, ID, passage or similarity. Handles Chinese and English terms.
---

# Find a question

Use the installed `scholar-rag` CLI with the user's selected profile. Consult `doctor` and `status` to distinguish a configured model from a ready index. Explicitly label the bundled demo as synthetic. If a private collection has not been set up, give setup guidance and never present samples as authentic papers.

~~~text
scholar-rag search "滑动窗口" --subject cs --limit 3
scholar-rag search --subject english --qid english-2024-001
scholar-rag search --subject english --related english-2024-001 --distinct
~~~

Specify the subject from the request. Use exact ID for exact lookups. When a source region exists, use `--images` only if the user wants local renders. Include shared material once. Withhold answers, solutions and topic hints in an exercise; use `--solution` explicitly for review. Report fallback notices. The query does not create a quiz.
