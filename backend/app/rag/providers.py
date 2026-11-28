from contextlib import nullcontext

import httpx
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from langsmith import tracing_context
from pydantic import SecretStr

from app.core.config import Settings
from app.core.errors import AppError


class Providers:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._transport = {}
        if settings.model_local_only:
            self._transport = {
                "http_client": httpx.Client(trust_env=False, follow_redirects=False, timeout=settings.model_timeout_seconds),
                "http_async_client": httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=settings.model_timeout_seconds),
                "openai_proxy": "",
            }

    async def close(self):
        if self._transport:
            self._transport["http_client"].close()
            await self._transport["http_async_client"].aclose()

    def tracing(self):
        return tracing_context(enabled=False) if self.settings.model_local_only else nullcontext()

    @property
    def missing_llm(self) -> list[str]:
        settings = self.settings
        return [name for name, value in (
            ("LLM_BASE_URL", settings.llm_base_url),
            ("LLM_API_KEY", settings.llm_api_key.get_secret_value()),
            ("LLM_MODEL", settings.llm_model),
        ) if not value.strip()]

    @property
    def missing_embedding(self) -> list[str]:
        settings = self.settings
        return [name for name, value in (
            ("EMBEDDING_BASE_URL", settings.embedding_base_url),
            ("EMBEDDING_API_KEY", settings.embedding_api_key.get_secret_value()),
            ("EMBEDDING_MODEL", settings.embedding_model),
        ) if not value.strip()]

    def require(self, *, llm=False, embedding=False):
        missing = (self.missing_llm if llm else []) + (self.missing_embedding if embedding else [])
        if missing:
            raise AppError(503, "model_unconfigured", "模型服务缺少配置：" + "、".join(missing))

    def embedding(self):
        self.require(embedding=True)
        settings = self.settings
        return OpenAIEmbeddings(
            base_url=settings.embedding_base_url,
            api_key=SecretStr(settings.embedding_api_key.get_secret_value()),
            model=settings.embedding_model,
            dimensions=settings.embedding_dimension if settings.embedding_send_dimensions else None,
            check_embedding_ctx_length=False,
            chunk_size=32,
            request_timeout=settings.model_timeout_seconds,
            max_retries=0,
            **self._transport,
        )

    def chat(self):
        self.require(llm=True)
        settings = self.settings
        return ChatOpenAI(
            base_url=settings.llm_base_url,
            api_key=SecretStr(settings.llm_api_key.get_secret_value()),
            model=settings.llm_model,
            reasoning_effort=settings.llm_reasoning_effort or None,
            max_tokens=settings.llm_max_output_tokens,
            timeout=settings.model_timeout_seconds,
            max_retries=0,
            use_responses_api=False,
            temperature=0.2,
            **self._transport,
        )
