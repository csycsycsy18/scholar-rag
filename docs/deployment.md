# 安装、运行和验证

## 1. 轻量模式

使用 Python 3.12 和 uv。从仓库根目录执行。以下安装只在仓库的 .venv 中安装声明的库。只读检查安装后的命令可用 `doctor`，它不连接外部服务。

~~~sh
uv sync --locked --python 3.12 --no-python-downloads
uv run --no-sync python scripts/verify_installation.py
uv run --no-sync python examples/basic_search.py
~~~

若环境中有多个解释器，用受信任的 Python 可执行文件路径替代 3.12。也可以运行 `pwsh -File scripts/setup.ps1 -Install`，或 `sh scripts/setup.sh --install`。脚本要求有现成的 Python 3.12。发布包只需标准库即可使用 SQLite、关键词检索和练习。`uv sync` 默认另装开发依赖，`--no-dev` 可跳过。

## 2. 存储和参数

- `demo` 是本机 SQLite。`SCHOLAR_HOME` 选择数据根目录，也保存渲染图。不同学习者、测试数据和真实资料应使用不同目录。切勿把数据根目录放在待公开的源码里。
- `--config PATH` 或 `SCHOLAR_CONFIG` 指定 TOML，示例见 [configs](../configs)。`--profile` 优先于 TOML。程序不自动读取 .env，不从个人技能目录寻找模型或凭据。
- `dev` 和 `test` 只连本机的限定 PostgreSQL 目标。运行测试不需要常驻开发服务。不要复用其他业务的数据库名、角色、端口或卷。

## 3. 可选 PostgreSQL

安装可选组件，使用已经运行的 Docker。测试脚本会按固定镜像摘要启动一个新的回环测试容器，随机口令仅用于该实例，数据保存在 tmpfs。只停止脚本自身创建的容器。确保端口 55432 空闲。

~~~sh
uv sync --locked --all-extras --python 3.12 --no-python-downloads
docker compose --profile dev --profile test config --quiet
uv run --no-sync python scripts/check_postgres.py --run-container
~~~

如需持久化开发服务，在**当前进程**通过受信任的密码管理器设置 `SCHOLAR_DEV_PASSWORD`。不要把真实值写入 Compose 文件、仓库或示例命令。确认 55431 空闲，在项目目录执行以下命令。

~~~sh
docker compose --profile dev up -d --wait dev
uv run --no-sync scholar-rag --profile dev init
uv run --no-sync scholar-rag --profile dev demo
uv run --no-sync scholar-rag --profile dev status
docker compose --profile dev stop dev
~~~

`demo` 只用于空白或已加载相同演示的数据集。导入个人资料时省略这一步。停止开发服务会保留独立数据卷，后续启动使用创建时的密码。此容器供本机开发使用。不要挂载其他数据库文件，也不要向公网开放端口。

## 4. 可选神经检索

1. 安装 neural 组件，或按上文使用 `--all-extras`。请自行确认可使用的模型、带宽和存储空间。下列下载动作都是显式操作。
2. 使用已在本机运行的 Ollama，默认模型标签为 `qwen3-embedding:4b-q8_0`，维度 2560。`ollama list` 可查看模型。缺少权重且决定下载时执行 `ollama pull qwen3-embedding:4b-q8_0`。用其他模型时同时核对维度和标签。
3. 交叉编码器使用 [BGE reranker v2 m3 的固定 ONNX 版本](https://huggingface.co/onnx-community/bge-reranker-v2-m3-ONNX/tree/6f5ff65298512715a1e669753bc754d2bc8f367b)。将 `SCHOLAR_RERANK_DIR` 指向含 `model_int8.onnx` 和 `tokenizer.json` 的目录。脚本默认只核对 SHA-256。要下载到一个尚不存在的目录，才附加 `--download`。不会替换现有目录。
4. [完整版示例配置](../configs/example.toml) 指向开发容器。使用 SQLite 时，优先通过 `--profile demo` 显式覆盖配置。全局选项写在子命令前。

~~~powershell
$env:SCHOLAR_RERANK_DIR = Join-Path $HOME 'models/scholar-bge'
uv run --no-sync python scripts/download_models.py $env:SCHOLAR_RERANK_DIR
$cfg = @('--config','configs/example.toml','--profile','demo')
uv run --no-sync scholar-rag @cfg demo
uv run --no-sync scholar-rag @cfg index
uv run --no-sync scholar-rag @cfg index --apply
uv run --no-sync scholar-rag @cfg --strict search '回退 N 帧' --subject cs --explain
~~~

编制索引会把选中的文本发往本机回环编码服务。先确认该服务可信且未转发私人资料。`index --apply` 可重放。检查返回的 `route`、`reranker` 与 `notices`，并使用 `--strict` 做真实模型验收。模型配置放在本机，不随仓库提交。

## 5. 复测与构建

~~~sh
uv run --no-sync python -m pytest -q tests/unit tests/e2e tests/integration/test_pdf.py
uv run --no-sync ruff check src tests scripts benchmarks examples
uv run --no-sync mypy src
uv run --no-sync python scripts/privacy.py
uv build --wheel
~~~

真实模型测试需在当前进程另设 `SCHOLAR_TEST_NEURAL=1`、`SCHOLAR_RERANK_DIR` 并启用本地模型服务，再执行 `uv run --no-sync python -m pytest -q tests/integration/test_neural.py`。此时再运行隔离容器脚本还会验证模型和 pgvector 的联合路径。未显式启用的重型测试会跳过，不能计作通过。

正常命令退出码 0，校验失败或不支持的参数通常返回 2。数据库写入结果不确定时先读状态。遇到来源解析或模型缺失，请检查文件、语言包、运行目录和配置，不要自动改动本人使用中的其他服务。
