from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    app_name: str = "NexusAI"
    app_env: Literal["development", "production", "test"] = "development"
    database_url: SecretStr
    redis_url: SecretStr = SecretStr("redis://127.0.0.1:6379/0")
    qdrant_url: str = "http://127.0.0.1:6333"
    qdrant_api_key: SecretStr = SecretStr("")
    qdrant_collection: str = "nexusai_chunks_v1"
    jwt_secret_key: SecretStr = Field(min_length=32)
    jwt_expire_minutes: int = Field(720, ge=5, le=43200)
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    llm_base_url: str = ""
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = ""
    llm_reasoning_effort: str = ""
    llm_max_output_tokens: int = Field(1200, ge=128, le=3000)
    model_timeout_seconds: int = Field(45, ge=5, le=120)
    model_local_only: bool = False
    ollama_base_url: str = ""
    ollama_context_tokens: int = Field(4096, ge=2048, le=32768)
    ollama_keep_alive: str = Field("3m", pattern=r"^(0|[1-9][0-9]{0,2}[sm])$")
    embedding_base_url: str = ""
    embedding_api_key: SecretStr = SecretStr("")
    embedding_model: str = ""
    embedding_dimension: int = Field(1536, ge=1, le=65536)
    embedding_send_dimensions: bool = False

    rag_chunk_size: int = Field(800, ge=100, le=1600)
    rag_chunk_overlap: int = Field(150, ge=0)
    rag_top_k: int = Field(5, ge=1, le=10)
    rag_score_threshold: float = Field(0.35, ge=0, le=1)
    rag_history_turns: int = Field(4, ge=0, le=8)
    rag_input_chars: int | None = Field(None, ge=2600, le=32000)
    summary_input_chars: int = Field(8500, ge=2000, le=16000)
    summary_intermediate_tokens: int = Field(440, ge=128, le=3000)
    ai_requests_per_minute: int = Field(12, ge=1, le=120)
    auth_requests_per_minute: int = Field(25, ge=1, le=1000)
    max_upload_size_mb: int = Field(20, ge=1, le=100)
    max_extracted_chars: int = Field(1_200_000, ge=1000, le=2_000_000)
    max_pdf_pages: int = Field(600, ge=1, le=2000)
    max_document_chunks: int = Field(2500, ge=10, le=10000)
    upload_dir: Path = Path("./uploads")
    worker_lease_seconds: int = Field(900, ge=120, le=3600)

    @model_validator(mode="after")
    def validate_settings(self):
        if self.rag_chunk_overlap >= self.rag_chunk_size:
            raise ValueError("RAG_CHUNK_OVERLAP 必须小于 RAG_CHUNK_SIZE")
        if "*" in self.cors_origins:
            raise ValueError("请为 CORS_ORIGINS 指定具体来源")
        if self.ollama_base_url:
            url = urlsplit(self.ollama_base_url)
            if (url.scheme != "http" or url.hostname not in {"127.0.0.1", "::1"}
                    or url.username is not None or url.path not in {"", "/"} or url.query or url.fragment):
                raise ValueError("OLLAMA_BASE_URL 要求无路径的本机 HTTP 回环地址")
        if self.model_local_only:
            for address in (self.llm_base_url, self.embedding_base_url):
                if not address:
                    continue
                url = urlsplit(address)
                if (
                    url.scheme not in {"http", "https"} or url.hostname not in {"127.0.0.1", "::1"}
                    or url.username is not None or url.query or url.fragment
                ):
                    raise ValueError("MODEL_LOCAL_ONLY 要求模型地址使用本机回环 IP")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
