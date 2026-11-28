# NexusAI

NexusAI 是一个面向个人学习的 RAG 平台。上传 PDF、DOCX、TXT 或 Markdown 到独立知识库，即可按资料提问、核对原文并生成文档总结。

- **知识库与文档** 支持多库、后台解析、状态跟踪、失败重试和原文预览。
- **智能问答** 支持多轮对话、流式输出、停止生成、重新生成、Markdown 和原文引用。
- **学习整理** 支持长文档分段总结、历史对话和深浅色主题。

## 快速开始

准备 Docker Compose，或使用已有的 Python 3.12、Node.js 22/24、MySQL、Redis、Qdrant。

1. 复制根目录与 `backend` 下的 `.env.example` 为对应的 `.env`。
2. 填写数据库连接、JWT 签名密钥，以及两组独立的 OpenAI-compatible 模型配置。
3. Docker 模式运行 `docker compose up -d --build`，浏览器访问 <http://127.0.0.1:8080>。Windows 原生模式使用下方启动说明。

使用第三方 AI 服务时，上传资料的文本会发送给 Embedding 服务商。LLM 服务商会收到问答所需片段、问题和相关对话历史，或总结所需的文档正文。请判断资料是否适合发送给所配置的服务。

## 文档

- [Windows 本地启动](docs/WINDOWS.md)
- [Docker 部署](docs/DOCKER.md)
- [系统架构](docs/ARCHITECTURE.md)
- [API 接口](docs/API.md)
- [开发进度与验证](docs/DEVELOPMENT_PROGRESS.md)
- [测试结果与已知限制](docs/TESTING.md)

## 技术栈

Vue 3、TypeScript、Vite、Tailwind CSS、Pinia、FastAPI、SQLAlchemy 2、MySQL、Redis、LangChain、Qdrant。
