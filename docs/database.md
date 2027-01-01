# 数据库设计与恢复

## 隔离范围

| profile | 目标 | 初始化条件 |
|---|---|---|
| demo | `SCHOLAR_HOME` 下的 `demo.sqlite3` | 应用标识匹配或空库。常规查询只读，不创建文件。 |
| dev | 本机 55431 端口，`scholar_rag_dev` | 独立开发容器、专用密码、显式 `init` 或 `demo`。 |
| test | 本机 55432 端口，`scholar_rag_test` | 仅演示测试。通过隔离脚本使用随机口令和临时存储。 |

PostgreSQL 只连接回环地址与限定的库名。驱动为 psycopg 3，应用表位于 `scholar`，向量扩展在 public。初次初始化需要在**新的本机开发实例**上有创建扩展和 schema 的权限。没有远程生产模式。示例容器的管理员角色仅供本机测试，不适合作为生产权限设计。

~~~mermaid
erDiagram
    SOURCES ||--o{ CHUNKS : contains
    SOURCES ||--o{ REVISIONS : reused
    REVISIONS ||--o{ VERSION_EVENTS : selected
    VERSION_EVENTS ||--o| HEADS : current
    CHUNKS ||--o{ OUTLINE_LINKS : evidence
    TOPICS ||--o{ OUTLINE_LINKS : binds
    TOPICS ||--o{ LINKS : classifies
    QUESTIONS ||--o{ LINKS : indexed
    QUESTIONS ||--o{ REGIONS : crops
    MATERIALS o|--o{ QUESTIONS : shared
    QUESTIONS ||--o{ ITEMS : selected
    QUIZZES ||--o{ ITEMS : includes
    ITEMS ||--o| ATTEMPTS : answers
    VECTORS ||--o{ REPRESENTATIONS : reused
    TOPICS ||--o{ REVIEW_EVENTS : schedules
~~~

## 迁移与事务

[迁移源文件](../src/scholar_rag/migrations) 随 wheel 分发。`init` 在事务中依次执行并登记各文件摘要，拒绝改写已应用版本。五个迁移分别处理正文与版本、题库、向量、测验、提交顺序。模板中的 `{{bytes}}` 和 `{{vector}}` 由驱动转换，请用 CLI 初始化。

SQLite 写入用 `BEGIN IMMEDIATE` 串行化。PostgreSQL 的读取使用只读可重复读快照，写入通过事务级咨询锁协调。题目分值、题位、文档键、主副考点顺序和版本关系同时受程序校验与数据库约束保护。同一时刻多次提交按明确的提交顺序聚合，不用随机 UUID 推断先后。旧版本没有记录提交顺序时，迁移按原时间和 ID 确定性排序，无法恢复丢失的先后信息。

## 向量与版本

向量缓存按模型名、维度和规范化输入签名复用。通道绑定和向量分离，新资料重用相同文本，旧版本可指定修订查询。请为不同模型权重选择不同的本地模型标签。推理在写事务之外进行，提交前复查目录和索引计划。在其他进程完成提交后，过期计划会被拒绝。

资料原件以摘要共享，内容修订号与切换序号分别记录。从 A 到 B 再到 A 会增加两次 generation，因此旧预览不能覆盖后续编辑。查询只引用生效版本的知识点关系，指定历史版本只影响本次阅读。

## 遇到中断

1. 不确定是否提交时，先检查 `status`、`docs history` 或 `quiz review`。不要自动换 ID。
2. 重新导入同一份资料前先预览。回到已有版本要显式给出新近的 generation。该操作改变生效指针并保留历史。
3. 迁移出错保留原文件，在副本上核对 schema_revisions 和迁移文件。不要删除版本记录绕过检查。
4. 停止所有写入后再使用数据库自身的备份工具。SQLite、数据库卷、原始导出和备份均可能包含明文个人数据，请放在仓库之外。
