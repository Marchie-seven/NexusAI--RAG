# Windows 本地启动

使用已有的 Python 3.12、Node.js 22.12+ 或 24、MySQL、Redis、Qdrant。服务数据、项目环境和缓存可以放在 D 盘。命令从 NexusAI 根目录执行，示例使用 PowerShell。

## 准备项目依赖

```powershell
New-Item -ItemType Directory -Force .cache, .tmp, .data | Out-Null
$env:PIP_CACHE_DIR = Join-Path $PWD '.cache\pip'
$env:npm_config_cache = Join-Path $PWD '.cache\npm'
$env:TEMP = Join-Path $PWD '.tmp'
$env:TMP = $env:TEMP

# 可用 Python 3.12 路径替换 python 命令
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
npm.cmd --prefix frontend ci
Copy-Item -Path backend\.env.example -Destination backend\.env
```

项目已有可用的 `.venv` 时，跳过创建步骤。若 Python 由 uv 创建且没有 pip，可以使用 `uv pip sync backend\requirements-dev.txt --python .venv\Scripts\python.exe`。便携运行时和 uv 缓存可以指向项目下的 `.tools` 和 `.cache`。

## 准备服务

在已有 MySQL 中创建项目专用数据库和账号，并授权该账号访问其数据库。用 URI 形式写入 `backend/.env` 的 `DATABASE_URL`。账户密码中的 `@`、`#` 和空格等字符需要 URL 编码。启动 Redis 与 Qdrant，填写实际地址。配置至少 32 个字符的随机 `JWT_SECRET_KEY`。

在有创建权限的 MySQL 会话中执行以下语句。先把示例密码替换为自己的密码。

```sql
CREATE DATABASE nexusai CHARACTER SET utf8mb4;
CREATE USER 'nexusai'@'localhost' IDENTIFIED BY 'REPLACE_WITH_YOUR_PASSWORD';
GRANT ALL PRIVILEGES ON nexusai.* TO 'nexusai'@'localhost';
```

使用可用的 `redis-cli ping` 和 `Invoke-RestMethod http://127.0.0.1:6333/readyz` 检查本机依赖。在 Windows 上运行便携 Qdrant 时，可以在 `.data/qdrant` 中启动并将 `QDRANT__SERVICE__HOST` 设为 `127.0.0.1`，让默认存储目录留在 D 盘项目下。

`LLM_*` 与 `EMBEDDING_*` 指向各自支持 OpenAI 协议的基础地址，通常以 `/v1` 结尾。按模型实际输出填写 `EMBEDDING_DIMENSION`。第三方服务可能计费，启用前请检查服务商价格和资料处理方式。

将 `UPLOAD_DIR` 设置为项目目录内的绝对路径或保留默认的 `backend/uploads`。应用与工作进程使用相同配置。

## 启动

每条命令使用独立终端。先迁移，再启动 API、文档工作进程和前端。

```powershell
.\scripts\windows-dev.ps1 -Role Migrate
.\scripts\windows-dev.ps1 -Role Api
.\scripts\windows-dev.ps1 -Role Worker
.\scripts\windows-dev.ps1 -Role Web
```

访问 <http://127.0.0.1:5173>。接口文档位于 <http://127.0.0.1:8000/api/docs>。脚本可用 `-ApiPort` 和 `-WebPort` 修改端口。端口冲突时先用 `Get-NetTCPConnection -LocalPort 8000 -State Listen` 检查进程，或为 API 和 Web 使用同一个新的 `-ApiPort`。

## 验证

```powershell
.\scripts\windows-dev.ps1 -Role Test
npm.cmd --prefix frontend run typecheck
npm.cmd --prefix frontend run build
```

生产构建输出在 `frontend/dist`。浏览器测试和模型验证步骤见 [测试文档](TESTING.md)。

## 本地 Ollama

已安装的 Ollama 可通过 `http://127.0.0.1:11434/v1` 为 NexusAI 提供对话和向量化。配置入口为 `backend/.env`。

```env
MODEL_LOCAL_ONLY=true
LLM_BASE_URL=http://127.0.0.1:11434/v1
LLM_API_KEY=ollama
LLM_MODEL=qwen3:4b
EMBEDDING_BASE_URL=http://127.0.0.1:11434/v1
EMBEDDING_API_KEY=ollama
EMBEDDING_MODEL=bge-m3:latest
EMBEDDING_DIMENSION=1024
QDRANT_COLLECTION=nexusai_bge_m3_1024_v1
MODEL_TIMEOUT_SECONDS=120
RAG_INPUT_CHARS=2750
SUMMARY_INPUT_CHARS=2300
SUMMARY_INTERMEDIATE_TOKENS=1000
```

本地模式只接受回环 IP 的模型地址，模型请求直接连接 Ollama，并关闭模型调用的 LangSmith 跟踪。上述字符预算按实测 4096 token 的运行上下文设置。问答优先保留检索排名靠前的原文，总结按预算分段。

如果 Ollama 的 `/api/show` 只报告 `think=true`，当前模型权重要求内部思考。保留 `LLM_REASONING_EFFORT` 为空，让服务把推理与最终答复分开。NexusAI 展示最终答复。支持关闭思考的模型才适用 `LLM_REASONING_EFFORT=none`。 [Ollama 思考控制](https://docs.ollama.com/capabilities/thinking)
