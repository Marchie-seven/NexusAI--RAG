# Docker 部署

需要可运行 Linux 容器的 Docker 与 Compose V2。Windows 上建议在 D 盘项目目录操作。应用的 MySQL、Redis、Qdrant 和上传目录通过绑定挂载保存在 `.data`，可通过 `NEXUS_DATA_DIR` 指向其他数据目录。Docker 的镜像、构建缓存和虚拟磁盘由 Docker 自身管理，如需迁移请使用已有 Docker 安装的存储设置。

## 配置

```powershell
Copy-Item .env.example .env
Copy-Item backend/.env.example backend/.env
```

根目录 `.env` 填写 `MYSQL_PASSWORD`、`MYSQL_ROOT_PASSWORD` 和需要的宿主端口，例如 8080。建议使用随机十六进制字符串，方便在 Compose 和 URL 之间复用。后端 `backend/.env` 填写下列对应配置。

```env
DATABASE_URL=mysql+pymysql://nexusai:URL_ENCODED_MYSQL_PASSWORD@mysql:3306/nexusai?charset=utf8mb4
JWT_SECRET_KEY=REPLACE_WITH_A_RANDOM_SECRET_AT_LEAST_32_CHARACTERS
```

将示例中的 JWT 值换成自己的随机密钥。分别填写 `LLM_*`、`EMBEDDING_*` 和正确的 `EMBEDDING_DIMENSION`。Compose 设置内部 Redis、Qdrant、上传目录和同源 CORS 策略。使用 Docker 主机上的本地兼容模型时，Windows Docker Desktop 容器可配置 `host.docker.internal`，并确保目标服务接受该连接。

## 启动与维护

```powershell
docker compose config --quiet
docker compose up -d --build
docker compose ps
docker compose logs --tail 80 migrate api worker
```

访问 <http://127.0.0.1:8080>，Swagger 位于 <http://127.0.0.1:8080/api/docs>。迁移完成后 API 和工作进程才会启动。Nginx 提供静态页面、同源 API 代理和 SSE 转发。

部署到公网时，在前置网关配置 TLS，并保持 SSE 禁用缓冲。定期备份 MySQL、Qdrant 和上传目录。停止服务使用 `docker compose down`。在切换 Embedding 模型时，创建新集合并重新上传资料，已有向量按旧模型留在原集合。
