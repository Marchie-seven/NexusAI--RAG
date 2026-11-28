# NexusAI V1.1

NexusAI 是一个面向个人学习的 RAG 平台。上传 PDF、DOCX、TXT 或 Markdown 到独立知识库，即可按资料提问、核对原文并生成文档总结。

- **知识库与文档** 支持多库、后台解析、状态跟踪、失败重试和原文预览。
- **两种对话** 普通对话直接使用本地模型。知识库问答基于检索结果生成，并提供原文引用。
- **本地模型** 查看 Ollama 已安装模型、选择对话模型和保存偏好。支持开关的模型可控制思考模式，思考内容独立折叠显示。
- **模型管理** 查看加载状态、内存与显存、生成耗时、Token 数量及速度。
- **学习整理** 支持长文档分段总结、历史对话和深浅色主题。

## 快速开始

Windows 使用已有的 Python 3.12、Node.js 22/24、MySQL、Redis、Qdrant 和 Ollama。配置好 `backend/.env` 后，双击 `start.bat`，浏览器会打开 <http://127.0.0.1:5173>。运行 `stop.bat` 可关闭本项目启动的进程。首次配置和外部进程的复用规则见 [Windows 本地启动](docs/WINDOWS.md)。

使用第三方 AI 服务时，上传资料的文本会发送给 Embedding 服务商。LLM 服务商会收到问答所需片段、问题和相关对话历史，或总结所需的文档正文。请判断资料是否适合发送给所配置的服务。

## 文档

- [Windows 本地启动](docs/WINDOWS.md)
- [Docker 部署](docs/DOCKER.md)
- [系统架构](docs/ARCHITECTURE.md)
- [API 接口](docs/API.md)
- [V1.1 发布与回归记录](docs/V1.1.md)
- [开发进度与验证](docs/DEVELOPMENT_PROGRESS.md)
- [测试结果与已知限制](docs/TESTING.md)

## 技术栈

Vue 3、TypeScript、Vite、Tailwind CSS、Pinia、FastAPI、SQLAlchemy 2、MySQL、Redis、LangChain、Qdrant。
