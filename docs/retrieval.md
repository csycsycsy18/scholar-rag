# 检索与排序

## 从意图到候选

`search --qid` 走精确定位。`--related` 使用已有题目为种子，排除种子和同年份、同编号的材料组。普通检索先按科目、题型、知识点或年份过滤，再对剩余内容计算排名。`--distinct` 每个共享语篇只保留一个结果。

[词法实现](../src/scholar_rag/retrieval/lexical.py) 用 NFKC 归一化、中文双字切分、英文术语、停用词及别名抽取词项。GBN、回退 N 帧和回退Ｎ帧可以匹配。BM25 的 k1 为 1.2，b 为 0.75。学科词表只扩展稀疏查询及重排问题，查询嵌入保留原始表述。

[分路输入](../src/scholar_rag/embedding/index.py) 包含综合文本、题干与选项、考点、材料、方法、图示说明和可选解析。没有对应内容的通道为空。综合向量不含答案和解析。`--solution` 才允许使用解析通道。图示说明经文字向量编码，图像像素不进入模型。

## 两步排序

加权倒数排名以每一路的排名贡献 `weight / (constant + rank)`。同分共享名次，BM25 零分不贡献。相似度与材料正文分开保存，避免 material 数值覆盖同名原文。

| 参数 | 计算机综合 | 公共课 |
|---|---|---|
| 名次截断 / 常数 | 40 / 12 | 60 / 40 |
| 综合向量、BM25 | 1.0、0.7 | 1.65、1.15 |
| 题干、考点 | 0.9、0.7 | 1.0、1.15 |
| 材料、方法 | 由综合描述等提供 | 0.65、0.35 |
| 可选解析 | 0.55 | 0.50 |
| 图示意图 | 0.85 | 0.85 |

文档检索使用独立 BM25 和正文余弦两路，每路最多 50 个名次，常数 60。默认排除附录。

BGE 只重排前 20 个候选，按候选长度分批，每批至多 4 个。计算机题将交叉编码器的分值减去 0.55 倍初始名次的自然对数，依赖图片的占位选项保留初排名次。其余科目使用 BGE、融合初排与综合向量名次再融合。参数是本版本工程选择，未训练打分器。

## 诊断

~~~sh
scholar-rag search "滑动窗口" --subject cs --mode bm25 --explain
scholar-rag --config neural.toml --strict search "滑动窗口" --subject cs --mode combined
scholar-rag --config neural.toml --strict search "滑动窗口" --subject cs --mode rrf
scholar-rag --config neural.toml --strict search "滑动窗口" --subject cs --mode hybrid --explain
~~~

先用 `status` 看索引是否完整。`index` 预览，`index --apply` 计算缺失向量。数据变化与索引是分开的两次显式操作。`--strict` 在模型或必要主通道不可用时拒绝静默替换。普通混合请求可退回词法排名或初排，检查 `route`、`notices` 和 `reranker`。单通道请求需要对应的实际向量。

当目标题没有进入候选，重排无法补回。优先检查学科、材料、别名、通道缺失和候选深度。以同一批数据进行对照，评测见[结果与限制](../benchmarks/reports/README.md)。
