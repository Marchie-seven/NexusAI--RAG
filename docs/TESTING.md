# 测试结果与已知限制

验证日期为 2026 年 11 月 28 日。工作目录、依赖环境、缓存和测试数据均在 D 盘项目下。

## V1.1 回归

当前版本的后端、Windows 一键启停、Edge 和真实模型测试记录，以及上线前后的数据校验和性能样本，见 [V1.1 发布与回归记录](V1.1.md)。

## V1.0 验证记录

| 检查 | 结果 |
| --- | --- |
| 后端 Pytest | **12 项通过**。包含 11 项自动化业务测试和 1 项启用真实存储的集成测试 |
| 数据库迁移 | SQLite 和独立 MySQL 实例均执行 `alembic upgrade head` 与 `alembic check`，无模型漂移 |
| 实际服务联调 | MySQL 26.7.0、Redis 5.0.14.1、Qdrant 1.16.3 和独立文档工作进程通过。模型协议由本机测试服务提供 |
| 前端类型检查 | `npm run typecheck` 通过 |
| 前端生产构建 | `npm run build` 通过，生成 `frontend/dist` |
| 浏览器测试 | 使用 Microsoft Edge 打开生产构建，桌面和 390 px 移动视口的端到端流程均通过 |
| 依赖验证 | Python 依赖一致性检查通过，锁定的 npm 依赖可离线安装。后端生产依赖的 PyPI 审计、前端 npm 审计均未报告已知问题 |
| 部署配置 | Docker Compose 官方 Schema 校验通过，已核验固定镜像标签。当前环境未运行 Docker 构建或容器启动 |

业务测试覆盖注册、登录、退出、密码和资料修改、未登录访问、跨用户访问、跨知识库检索、知识库创建与删除、四类文件解析、扫描版提示、上传类型及大小拒绝、重新解析、向量维度不符、缓存版本失效、SSE、停止生成、重新生成、历史持久化、长文档总结、删除后的向量清理、清理重试、模型失败、缺少 API Key、资料不足与限流。

真实服务测试使用 API 上传并轮询处理状态，直接核对 Redis 缓存版本与 Qdrant 数据。浏览器测试覆盖注册登录、知识库、点击与拖拽上传、预览、总结、流式问答、复制、引用、停止与重新生成、代码高亮、HTML 清理、历史重命名与删除、主题切换和个人中心。

## 复现验证

基础测试从项目根目录执行。实际存储集成用例仅在显式设置 `NEXUS_LIVE_URL` 后运行。

```powershell
.\scripts\windows-dev.ps1 -Role Test
npm.cmd --prefix frontend run typecheck
npm.cmd --prefix frontend run build
```

要复现端到端测试，请准备独立的 MySQL、Redis、Qdrant 和上传目录。启动本机模型协议测试服务，只为该测试栈使用下面的地址。

```powershell
Push-Location backend
& ..\.venv\Scripts\python.exe -m uvicorn provider_stub:app --app-dir tests --host 127.0.0.1 --port 18091 --no-access-log
```

将测试 API 和 worker 的 `LLM_BASE_URL`、`EMBEDDING_BASE_URL` 指向 `http://127.0.0.1:18091/v1`，两组密钥使用任意非空测试字符串。使用 `EMBEDDING_DIMENSION=3` 和专用的 `QDRANT_COLLECTION=nexusai_integration`。API 和 worker 按 Windows 启动说明启动，API 可选 18080 端口。

```powershell
$env:NEXUS_LIVE_URL = 'http://127.0.0.1:18080'
$env:NEXUS_LIVE_QDRANT = 'http://127.0.0.1:13333'
$env:NEXUS_LIVE_REDIS = 'redis://127.0.0.1:16379/0'
$env:NEXUS_LIVE_COLLECTION = 'nexusai_integration'
.\scripts\windows-dev.ps1 -Role Test
```

将地址替换为隔离测试栈的实际端口。浏览器测试需要已安装的 Edge，或通过 `NEXUS_BROWSER_PATH` 指定 Chromium 可执行文件。用一个终端启动前端预览，再用另一个终端运行浏览器测试。

```powershell
$env:NEXUS_API_TARGET = 'http://127.0.0.1:18080'
npm.cmd --prefix frontend run preview -- --port 4173 --strictPort
```

```powershell
npm.cmd --prefix frontend run test:e2e
```

## 已知限制

- 扫描版 PDF 需要先做 OCR。加密 PDF 需要先解密，超长资料可按提示拆分。
- 更换 Embedding 模型时需要新集合与重新索引，即使向量尺寸相同，也应避免混用不同模型的向量。
- 语义检索和回答质量取决于模型与资料。引用能追溯到原文，重要结论仍需核对。
- 删除文档后，历史消息仍可查看当时存入消息的原文快照。删除对应历史对话可以清除这些快照。
- 此次使用本机 OpenAI-compatible 测试服务验证了协议。实际模型供应商需要由用户填写密钥后验证，过程中可能产生费用。Docker 容器启动还需要可用的 Docker 引擎，验证命令见 [部署说明](DOCKER.md)。
