# 检索评测 / Retrieval evaluation

公开演示使用 [32 个查询](../datasets/synthetic.jsonl) 和 [48 道自编题](../../src/scholar_rag/resources/questions.jsonl)。每科 12 题、8 个查询。每次只查指定科目，单次候选最多 12 条。少量查询接受多个标注目标。两套资料均为开发回归用例，未进行独立盲评。

## 可复现实验

以 [逐条排名](synthetic-v1.json) 为准。Qwen3 Embedding 4B Q8_0 在本机经 Ollama 推理，输出 2,560 维。48 题和 41 个资料块合计 290 个检索通道记录，内容复用后实际编码 281 个输入。章节正文和附录在查询时隔离。BGE reranker v2 m3 使用 INT8 ONNX CPU 模型。完整命令在仓库根目录运行。

~~~sh
uv sync --locked --all-extras
uv run --locked python benchmarks/evaluate.py
# Provide local Ollama and set SCHOLAR_RERANK_DIR before enabling neural modes.
uv run --locked --all-extras python benchmarks/evaluate.py --neural --output replay.json
~~~

`--output` 要求路径不存在，避免用重跑覆盖证据。脚本每次在独立临时 SQLite 初始化演示数据。仓库未包含模型。JSON 保存语料、查询集指纹及每路逐查询排名，便于复算。不同模型版本或同分排序会产生偏差。

| 方案 | Hit@1 | Hit@3 | Hit@5 | MRR@20 | nDCG@5 |
|---|---:|---:|---:|---:|---:|
| BM25 | 22/32 | 26/32 | 26/32 | 0.74479 | 0.75977 |
| 综合向量 | 29/32 | 32/32 | 32/32 | 0.95313 | 0.96540 |
| 加权 RRF | 26/32 | 29/32 | 30/32 | 0.87091 | 0.88102 |
| RRF + BGE 与初排名次 | 28/32 | 31/32 | 32/32 | 0.92813 | 0.94373 |

**观察**　重排让初排的首位命中增加 2 条，但仍少于单向量 1 条。短查询“根式的差要怎么化简”误取了配方法，英语同篇两小题也会互相竞争。候选池很小，Hit@5 较容易饱和。该回归集的结果不能直接外推到新题或实际学习效果。

Hit@K 表示前 K 位至少一次命中。Recall@K 按每个查询覆盖的标注目标比例求平均。MRR@20 取首个相关结果的排名倒数，超过 20 名作零。nDCG@5 采用二元相关性及对数折扣。报告记录检索表现，不评估生成、批改或教学增益。

## 历史对照，单独报告

早期 408 实现曾对 658 题执行 48 条固定查询，标注 59 个相关目标，不限定子科目与年份。双路 RRF 首位 32/48，加入交叉编码器与排名保护后 45/48，按字段拆分的多向量版本 46/48。后两版前五命中均为 48/48，但平均 Recall@5 为 99.48%。一道含多个目标的查询没有找全所有相关题。

历史试卷、题号映射及标签未发布。上述数字来自旧实现的验收记录，没有在此仓库重放。公开实现采用独立的 IDs、资料和通道配置，尤其在答题前排除解析通道。请勿把两个评测集拼接为一个准确率。

## English summary

The public set contains 32 labeled queries across four subjects. The single dense route led at rank one (29 hits), compared with 28 after fusion and re-ranking. Use `synthetic-v1.json` to inspect the rankings. Results from the previous personal corpus above are historical context only. They cannot be reproduced with these examples.
