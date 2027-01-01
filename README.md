# ScholarRAG

[**v1.0.0**](https://github.com/csycsycsy18/scholar-rag/releases/tag/v1.0.0)　·　Python 3.12–3.14　·　[MIT](LICENSE)

**从一条口语化问题，找到能核对原文、能完整作答、也能安排复习的练习。**

[English](README.en.md) · [架构与边界](docs/architecture.md) · [检索实验](benchmarks/reports/README.md) · [接入自己的数据](docs/ingestion.md) · [隐私约定](SECURITY.md)

ScholarRAG 是一个个人学习用 Python 工具包和 JSON 命令行。它把讲义的某个版本、某个知识点、相应的题目和作答证据串在一起。它支持计算机综合、英语二、数学二、政治四类学习场景。

例如，学生说“我总是搞混 GBN 和选择重传”。系统能找到发送窗口和序号空间的相关题，给出讲义依据，留出另一道题供练习。交卷后，系统用实际失分记录决定下一次先练什么。

| 无模型演示 | 完整模式 | 可选对话入口 |
|---|---|---|
| SQLite、中文与英文 BM25、资料版本、练习和复习 | PostgreSQL + pgvector、本机 Ollama、加权 RRF、BGE ONNX CPU 重排 | 仓库内四个独立 Skill，由宿主根据检索证据组织教学 |

演示包含 **48 道原创练习、4 份讲义、32 条标注查询**。组号 2024 是合成标识。这里没有历年原卷、个人笔记、答卷、数据库导出或模型权重。

## 五分钟体验

准备 Python 3.12 和 [uv](https://docs.astral.sh/uv/)。在仓库根目录执行。第一条命令在仓库创建虚拟环境并安装锁定依赖；后面的命令不需要模型、数据库服务或网络。

~~~sh
uv sync --locked --python 3.12 --no-python-downloads
uv run --no-sync scholar-rag doctor
uv run --no-sync scholar-rag demo
uv run --no-sync scholar-rag search GBN --subject cs --limit 1
uv run --no-sync scholar-rag docs search "积分区域" --subject math --limit 1
uv run --no-sync scholar-rag prepare --subject cs --topic "滑动窗口" --count 1
uv run --no-sync scholar-rag quiz preview --subject english --group 2024/Text1
~~~

第一次 `demo` 预期加入 48 题和 4 份资料，第二次加入 0 题。`GBN` 应找回 `cs-2024-005`。下方截取默认结果的几个字段。

~~~json
{
  "route": "bm25",
  "reranker": "off",
  "notices": ["lexical-only"],
  "items": [
    {
      "qid": "cs-2024-005",
      "stem": "某回退 N 帧协议的序号为 3 位，接收窗口为 1。发送窗口最多容纳多少帧？",
      "kind": "single"
    }
  ]
}
~~~

默认数据库保存在用户目录 `.local/share/scholar-rag/demo.sqlite3`。可用 `SCHOLAR_HOME` 指定单独目录。想只在临时目录中体验，直接执行 `uv run --no-sync python scripts/verify_installation.py`。它在项目外检查示例、检索和预览，退出后释放临时数据。

## 系统如何工作

~~~mermaid
flowchart LR
  A[讲义与题目] --> B[分段与版本核验]
  B --> C[(SQLite 或 PostgreSQL)]
  Q[自然语言查询] --> L[BM25 与别名]
  Q --> V[本地分路向量]
  C --> L
  C --> V
  L --> R[加权 RRF]
  V --> R
  R --> X[可选 BGE 重排]
  X --> E[原题与章节证据]
  E --> T[课程上下文]
  T --> P[明确开考]
  P --> H[作答与复习]
  H --> T
~~~

- **保留证据。** 版本、页码、行号和材料组随结果返回。章节绑定随当前文档指针切换，附录仅在显式查询时返回。
- **按字段检索。** 综合描述、题干、考点、方法、共享材料、图示说明和可选解析各自召回。数字分数和文本分区保存。图示通道使用文字描述，查看图形时仍回取原页。
- **让预览保持只读。** 备课时排除留出的练习及同篇材料。仅明确 `quiz start` 后创建题组。答案和评分通过标准输入提交。重复请求可以核对原 ID。
- **区分证据强度。** 开放题等待评阅。只用已评分作答估计掌握程度，区分未练习、样本不足和确实薄弱。重复刷一道题不会增加不同题目覆盖数。

## 公开样例实测

每科 8 个问题，在本科目的 12 道合成练习内找回指定目标。所有模式使用同一组查询。Hit@K 表示前 K 条中至少有一个标注目标。

| 模式 | Hit@1 | Hit@3 | Hit@5 | MRR@20 |
|---|---:|---:|---:|---:|
| BM25 | 22/32 | 26/32 | 26/32 | 0.74479 |
| 综合向量 | **29/32** | **32/32** | **32/32** | **0.95313** |
| 多路融合 | 26/32 | 29/32 | 30/32 | 0.87091 |
| 融合与 BGE 重排 | 28/32 | 31/32 | **32/32** | 0.92813 |

这组小样本中，重排改善了多路初排，单向量仍获得最多的首位命中。英语同一篇文章的两道小题容易相互干扰。查看[查询集](benchmarks/datasets/synthetic.jsonl)、[逐条排名](benchmarks/reports/synthetic-v1.json)和[评测口径与历史对照](benchmarks/reports/README.md)。这些结果不能用来推断教学增益。

## 使用与扩展

| 目标 | 入口 |
|---|---|
| 完整模型、数据库、隔离测试和打包 | [部署手册](docs/deployment.md) |
| 文档预览、导入、试卷拆题和原图 | [入库与版本](docs/ingestion.md) |
| 加权融合、候选截断和降级 | [检索详解](docs/retrieval.md) |
| 题库、版本、向量、作答表的关系 | [数据库与事务](docs/database.md) |
| 开考、交卷、分项评分与复习 | [学习工作流](docs/learning.md) |
| Python 调用 | [基础查题](examples/basic_search.py) · [文档入库](examples/document_import.py) · [个性化测验](examples/personalized_quiz.py) |
| Codex 适配 | [检索](skills/scholar-rag-search/SKILL.md) · [备课](skills/scholar-rag-tutor/SKILL.md) · [入库](skills/scholar-rag-ingest/SKILL.md) · [复习](skills/scholar-rag-study/SKILL.md) |

当前面向单人使用。核心包返回检索证据和教学上下文，解释生成由宿主助手完成。程序不自动安装用户级技能，也不向笔记平台发布内容。贡献前请阅读 [CONTRIBUTING](CONTRIBUTING.md)。

## 许可

仓库内本项目代码、文档和原创演示数据按 [MIT](LICENSE) 授权。依赖和外部模型遵循各自许可。使用者自行导入的文档、习题和记录不因使用本工具而改变授权。
