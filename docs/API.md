# API

基础路径为 `/api/v1`，Swagger 为 `/api/docs`，OpenAPI JSON 为 `/api/openapi.json`。受保护接口接受 `Authorization: Bearer <JWT>`。资源 ID 为 UUID，输出时间为 UTC ISO 8601。列表通过 `page` 和 `page_size` 分页，默认 1 和 20，单页最多 100。

普通接口返回 `{"success":true,"data":…,"message":""}`。失败返回 `{"success":false,"data":null,"message":"错误说明","code":"error_code"}`。列表的 `data` 包含 `items`、`total`、`page` 和 `page_size`。Swagger 的 OAuth2 登录地址 `POST /auth/token` 使用标准表单和 OAuth2 token 响应。

## 用户与系统

| 方法与路径 | 输入 | 响应 |
| --- | --- | --- |
| GET `/health` | 无需登录 | `{status:"ok",instance}`，验证数据库及本地实例标识 |
| POST `/auth/register` | `email, display_name, password` | 201，公开资料 |
| POST `/auth/login` | `email, password` | `access_token, token_type, user` |
| GET `/auth/me` | | `id, email, display_name, created_at` |
| PATCH `/auth/me` | `display_name` | 公开资料 |
| POST `/auth/password` | `current_password, new_password` | 修改完成，撤销该用户当前会话 |
| POST `/auth/logout` | | 撤销当前会话 |
| GET `/settings` | | `llm_model, embedding_model, llm_configured, embedding_configured, max_upload_size_mb` |

登录凭据使用完整邮箱和密码。注册与登录统一去除邮箱首尾空白并转为小写。已注册的邮箱返回 HTTP 409 和错误码 `email_taken`，文案为“该邮箱已被注册”。

## 本地模型

| 方法与路径 | 输入 | 响应 |
| --- | --- | --- |
| GET `/models` | 可选 `refresh=true` | 连接状态、默认模型、当前用户的模型偏好及本地模型信息 |
| PATCH `/models/preference` | `model` | 验证本地模型可对话后保存偏好 |
| GET `/models/status` | 可选 `refresh=true` | 上述信息、Ollama 版本、运行中模型及当前用户最近的生成指标 |

模型记录包含 `name, parameter_size, size_bytes, chat, embedding, thinking`。`thinking` 为 `toggle`、`required`、`unsupported` 或 `unknown`。运行状态字段为 `name, memory_bytes, vram_bytes, context_tokens`。缺失的指标返回 `null`。

## 知识库与文档

| 方法与路径 | 输入 | 响应 |
| --- | --- | --- |
| GET `/knowledge-bases` | 分页 | 知识库列表 |
| POST `/knowledge-bases` | `name, description?` | 201，知识库 |
| GET `/knowledge-bases/{kb_id}` | | 知识库 |
| PATCH `/knowledge-bases/{kb_id}` | `name, description?` | 更新后的知识库 |
| DELETE `/knowledge-bases/{kb_id}` | | `{cleanup_pending:boolean}` |
| GET `/knowledge-bases/{kb_id}/documents` | 分页 | 文档列表 |
| POST `/knowledge-bases/{kb_id}/documents` | `multipart/form-data`，单个 `file` | 202，待处理文档 |
| GET `/documents/{document_id}` | | 文档元数据 |
| GET `/documents/{document_id}/preview` | 分页，每个 `page_size` 单位为 100 字符 | `text, offset, total_characters` |
| POST `/documents/{document_id}/retry` | | 202，将失败文档重新排队 |
| DELETE `/documents/{document_id}` | | `{cleanup_pending:boolean}` |
| GET `/documents/{document_id}/summary` | | `content, summarized_at`，未生成时为空 |
| POST `/documents/{document_id}/summary` | | SSE 总结结果 |

知识库包含 `id, name, description, file_count, completed_count, created_at, updated_at`。文档包含 `id, knowledge_base_id, filename, extension, size_bytes, status, error_message, chunk_count, summarized_at, created_at, updated_at`。状态为 `pending`、`processing`、`completed` 或 `failed`。

## 对话

| 方法与路径 | 输入 | 响应 |
| --- | --- | --- |
| GET `/conversations` | 分页 | 对话列表 |
| POST `/conversations` | `mode?, knowledge_base_id?, title?, model?` | 201，对话，包含模式和模型 |
| GET `/conversations/{conversation_id}` | | 对话 |
| PATCH `/conversations/{conversation_id}` | `title` | 更新后的对话 |
| DELETE `/conversations/{conversation_id}` | | 删除该对话与消息 |
| GET `/conversations/{conversation_id}/messages` | 分页 | 最新页优先，每页内按消息时间正序 |
| POST `/conversations/{conversation_id}/messages/stream` | `content` 1 至 2000 字符，可选 `thinking` 默认关闭 | SSE 回答 |
| POST `/conversations/{conversation_id}/regenerate` | 可选 `{thinking}` | SSE，用最近一轮问题重新生成 |
| POST `/conversations/{conversation_id}/messages/{message_id}/stop` | | 消息，活动生成进入 `stopping` |

`mode` 默认为 `rag`，需提供自己的知识库 ID。`general` 为普通对话，此时知识库留空。模式与模型在新建对话时确定。V1.0 对话通过增量迁移标记为 `rag`，当时未记录的模型字段留空。

消息增加 `model, thinking, thinking_enabled, metrics`。指标包含 `prompt_tokens, output_tokens, tokens_per_second, load_ms, model_ms, first_answer_ms, retrieval_ms, elapsed_ms`。状态包括 `generating`、`stopping`、`completed`、`failed`、`cancelled`。每条引用包含文档和切片 ID、页码、原文及相似度。

## SSE

通过 POST 建立连接，成功类型为 `text/event-stream`。每条事件由 `event:`、JSON `data:` 和空行组成，`:` 开头的心跳可忽略。

| 流 | 事件 | 数据 |
| --- | --- | --- |
| 问答 | `start` | `{question, answer}`，包含双方消息对象 |
| 问答 | `phase` | `{stage}`，`retrieving` 或 `waiting_model` |
| 问答 | `thinking` | `{text}`，独立的思考内容 |
| 问答 | `delta` | `{text}`，追加文本 |
| 问答 | `done` | `{message}`，以此为最终内容和引用。生成记录被删除时为 `null` |
| 总结 | `start` | `{sections_estimate}` |
| 总结 | `progress` | `{completed, total}`，分段进度 |
| 总结 | `done` | `{summary}`，失败时为 `null` |
| 两者 | `error` | `{code, message}`，随后收到 `done` |

建流前的鉴权、限流和配置错误以普通 HTTP 响应返回。状态码包括 401 未认证、404 资源不存在或无权访问、409 状态冲突、413 体积超限、415 类型不支持、422 字段无效、429 频控、503 模型或依赖配置不可用。
