# 资料和题库入库

## 文档预览与版本

先用单独的 `SCHOLAR_HOME`，或按[部署手册](deployment.md)选择开发 profile。以下示例在仓库根目录运行，使用已安装的 CLI。在新的空白库用 `init`；已初始化的库可跳过。

~~~sh
scholar-rag init
scholar-rag ingest src/scholar_rag/resources/math.md --subject math --key study/math
~~~

先检查返回的 token、subject、digest 和状态。用户要求写入时，在相同参数后追加 `--apply --expect TOKEN`。如果输入或版本已变化，重新预览。CLI 不会仅因查阅文件而提交数据。

~~~sh
scholar-rag docs history --key study/math
scholar-rag docs search "积分区域" --subject math --key study/math --limit 2
scholar-rag docs diff --key study/math 1 2
scholar-rag docs search "积分区域" --key study/math --revision 1
~~~

最后两步分别需要已存在的两个版本和有效历史版本。回退需要明确的目标版本与最新 generation，例如 `docs activate --key study/math --revision 1 --generation 2 --apply`。同一文档键不能悄悄改成另一科。更新版正文未重新核对前，旧绑定不会生效。

- Markdown 和 TXT 按 UTF-8 读取，保留标题和行范围。PDF 使用 PDFium 按页提取。页码从 1 开始，行号按提取文本累计。正文分块保留原文和定位，标题或长度触发新块。
- 使用文件夹路径可递归预览。`--key` 作为路径前缀，隐藏文件忽略，链接文件或带链接的子目录拒绝。每批最多 50 份、25 MB，单文件 20 MB，抽取文本 2 MB，每行最多 3,000 字符。
- Markdown 从 `# 附录` 或 `# Appendix` 开始的后续块归附录。单份 PDF 可用 `--appendix-from N` 从第 N 页开始隔离。默认检索仅正文。附录只通过 `docs search ... --appendix` 读取，不允许绑定。
- 扫描件在没有可提取文字时停止。只有显式 `--ocr en-US` 才会在 Windows 尝试系统 OCR，需要可用语言包和允许执行的本地脚本。未配置 OCR 时可先人工转录。不要盲信多栏文本、公式和表格的提取顺序。
- 导入后，神经模式需要执行 `index` 预览及 `index --apply` 补齐向量。查看模型名、维度和 `to_encode`。重复导入不替换旧版或自动重新计算已有向量。

## 结构化问题

参考[完整 JSONL 示例](../src/scholar_rag/resources/questions.jsonl)。每行一个对象，也可用 JSON 数组。预览与提交均走 `import-questions PATH`。只有附加 `--apply --expect TOKEN` 才会写入。以下是另一个合成示例。

~~~json
{
  "subject": "cs",
  "year": 2025,
  "number": 1,
  "kind": "single",
  "stem": "访问栈中最近压入的元素，应该从哪里操作？",
  "choices": {"A": "栈顶", "B": "栈底"},
  "answer": "A",
  "solution": "后进先出。",
  "topics": ["数据结构/栈"],
  "method": "按压入顺序逆向检查",
  "possible": 2,
  "source": "Original example"
}
~~~

`subject` 支持 cs、english、math、politics。`year`、`number` 与科目共同生成 ID，已有 ID 的内容冲突会拒绝覆盖。`kind` 支持 single、multiple、boolean、manual。多选题的正确答案至少两项。手工评分题允许没有标准答案。`topics` 第一个是主考点，后续为辅助考点。用斜线表示层级。

共享材料的题目同时提供 `material_id`、`material`，同科目、同年份、同材料 ID 的正文必须一致。历史内容设置 `historical` 为 true。`caption` 用于图示文字描述，不应包含答案。不要把解题提示混入学生可见的 stem。

## PDF 草稿与裁图

`scholar-rag split PAPER.pdf --answers ANSWERS.pdf --subject math --year 2025 --count 2` 读取规则排版的连续题号及选项，输出包含 question、题页和答案页的草稿。它不写数据库。复杂排版仍需复核。填写 topics、修正分值、补全共享材料与裁切范围后，只导入各项的 question 对象。核对题图、解答页与序号，防止把下一题答案裁进题干。

如需取图，先把 PDF 作为文档导入，再给题目设置 regions。每个区域包含已导入的 digest、page、role 和 box。role 是 question、material 或 solution。box 采用旋转后画面左上角为原点的归一化坐标 `[left,top,right,bottom]`。`search --images` 在本机缓存目录生成 PNG。解答区域需要显式 `--solution`。**答案册可能含答案，避免在开考时检索或展示答案册的文档块。**

## 章节证据

`topics --subject math` 获取路径，`docs search` 获取当前摘要和 seq。核对当前正文后才调用 `docs bind --subject math --topic PATH --key KEY --digest DIGEST --seq N --apply`。该命令校验科目和当前版本。相同关系可重复提交。`prepare` 返回章节证据，`direct=false` 表示仅上级范围参考。
