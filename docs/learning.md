# 个人练习与复习

## 一次完整的隔离体验

在仓库根目录完成轻量安装后，可先运行 `uv run --no-sync python examples/personalized_quiz.py`。它用临时库、合成答案和回滚事务演示错题迁移，不碰已有练习记录。

如果希望保留一次演示练习，以下 PowerShell 代码把记录写入新建的演示目录，示例结束后恢复当前进程的原有设置。正式场景只能提交本人主动提供的作答。

~~~powershell
$before = $env:SCHOLAR_HOME
$env:SCHOLAR_HOME = Join-Path ([IO.Path]::GetTempPath()) ("scholar-demo-" + [guid]::NewGuid())
$cli = ".\.venv\Scripts\scholar-rag.exe"
try {
    & $cli demo
    $preview = & $cli quiz preview --subject cs --ids cs-2024-005 | ConvertFrom-Json
    $id = $preview.id
    & $cli quiz start --subject cs --ids cs-2024-005 --id $id
    '[{"slot":1,"answer":"A","seconds":45}]' | & $cli quiz submit --subject cs --id $id
    & $cli quiz review --subject cs --id $id
    & $cli mistakes --subject cs
    & $cli quiz preview --subject cs --mode weak
    & $cli quiz close --subject cs --id $id
    Write-Output $env:SCHOLAR_HOME
} finally {
    $env:SCHOLAR_HOME = $before
}
~~~

第一次答错后应出现活动错题，薄弱点迁移会推荐同考点的新题。`quiz preview`、`prepare` 和 `search` 不记录成绩。预览 ID 决定同分时的稳定选择，不预占题目。如果并行会话改变可选池，请用 `--ids` 固定希望保留的试题。

## 出题与评分

- 每组单一科目。支持 `adaptive`、`new`、`weak`、`review`。到期复习用 `--mode review --due-only`。指定材料用 `--group 2024/Text1`。历史题默认不加入自动新题，显式选题或复习历史错题时可以看到。
- 开始后用原测验 ID 续做。待答和待批题不进入新的普通题组。用 `history --subject cs` 找回 ID，再用 `quiz resume` 继续。已提交记录不能换内容重试；重做须新开一组。
- 题位 slot 从 1 开始。JSON 由 UTF-8 标准输入传入，每批可答部分题。多选不计顺序，拒绝重复选项；漏选、多选和混合错误单独标记。主观答案进入 pending，暂不影响掌握度。
- 用 `quiz review` 核对题位与实际作答。`quiz grade` 接收 earned、steps、comment、reason 和可选的 credits。分项之和必须等于本题得分。credits 的键只能用本题关联的路径，值为 0 到 1 的比例。`quiz reflect` 可以补充有依据的具体错因。需要评阅的题未批完时不能关闭。
- 已保存的作答内容和反馈是个人数据。仅在可信环境查看 `quiz review` 输出。传输走 stdin 不能防止终端历史、剪贴板或录屏泄露。

## 两个时间尺度

1. **按题纠错**。失分 24 小时后到期。首次重做满分后进入巩固，72 小时后到期。连续两次满分后结清，再失分重新激活。`mistakes --resolved` 会包含已结清记录。自适应模式优先安排约四成到期题，再考虑薄弱点迁移和多样性。
2. **章节间隔**。`progress learned` 和 `progress reviewed` 使用显式的主题路径和新事件 UUID。`schedule` 结合这些事件和主考点成绩按 UTC 自然日计算。同日取最弱证据，至多升一次。间隔依次为 1、2、4、7、16、30 天。低分缩短间隔。没有定时任务。

掌握度按每题最近一次已评分作答计算，主考点权重 1，辅助点共享 0.5，祖先按题封顶。0 题为 unknown，少于 3 道为 insufficient。其余按 60% 和 85% 分档。建议结合覆盖率观察，不能据此预测考试分数。

## 笔记草稿

若宿主需要对接 Notion，先在当前进程显式配置 `SCHOLAR_NOTION_CS`、`SCHOLAR_NOTION_MATH`、`SCHOLAR_NOTION_ENGLISH` 或 `SCHOLAR_NOTION_POLITICS` 为相应私有目标。默认没有绑定。`note-digest` 从标准输入接收 JSON 字符串并返回原文的 original_hash。明确完成后，重新读取同一页面，执行 `note-draft --subject cs --completed`。通过 stdin 提供 JSON 对象，字段为 page、truncated、unknown、edited、latest_edited、original_hash、body、old、new。

程序核对页标识、编辑时间、内容指纹、完整性及唯一锚点。仅生成本地改动草案，返回 `published=false`。实际写入、并发复核、恢复原段和写后检查由具备权限的宿主负责。仓库不存储页面绑定、真实笔记或平台令牌。
