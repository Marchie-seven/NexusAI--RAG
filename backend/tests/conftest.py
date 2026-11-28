import os
from dataclasses import dataclass, field
from threading import Event

import fakeredis
import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, AIMessageChunk
from qdrant_client import QdrantClient

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("JWT_SECRET_KEY", "this-is-a-test-only-jwt-secret-at-least-32-bytes")

from app.core.config import Settings
from app.core.runtime import Runtime
from app.main import create_app
from app.models import Base
from app.rag.vectors import VectorStore


@dataclass
class ModelDouble:
    stream_fragments: list[str] = field(default_factory=lambda: ["光合作用利用光能【", "1】。无效编号【998】", "。"])
    errors: set[str] = field(default_factory=set)
    prompts: list = field(default_factory=list)
    embedded: list[str] = field(default_factory=list)
    summaries: list = field(default_factory=list)
    pause: bool = False
    started: Event = field(default_factory=Event)

    def embedding(self):
        return self

    def chat(self):
        return self

    def embed_documents(self, texts):
        if "documents" in self.errors:
            raise RuntimeError("private test exception")
        self.embedded.extend(texts)
        return [[1.0, 0.0, 0.0] for _ in texts]

    async def aembed_query(self, query):
        if "embedding" in self.errors:
            raise RuntimeError("private test exception")
        return [0.0, 1.0, 0.0] if "宇宙弦" in query else [1.0, 0.0, 0.0]

    async def astream(self, messages):
        import asyncio

        self.prompts.append(messages)
        if "llm" in self.errors:
            raise RuntimeError("private test exception")
        for fragment in self.stream_fragments:
            yield AIMessageChunk(content=fragment)
            self.started.set()
            if self.pause:
                await asyncio.sleep(20)

    def bind(self, **_kwargs):
        return self

    async def ainvoke(self, messages):
        self.summaries.append(messages)
        return AIMessage(content="## 文档概述\n光合作用\n## 核心知识点\n叶绿体\n## 重点内容\n光能\n## 学习建议\n复习过程")


@pytest.fixture()
def app_client(tmp_path, monkeypatch):
    settings = Settings(
        _env_file=None,
        app_env="test",
        database_url="sqlite:///" + (tmp_path / "test.sqlite3").as_posix(),
        jwt_secret_key="this-is-a-test-only-jwt-secret-at-least-32-bytes",
        upload_dir=tmp_path / "uploads",
        llm_base_url="http://127.0.0.1:9/v1", llm_api_key="test-only-key", llm_model="test-chat",
        embedding_base_url="http://127.0.0.1:9/v1", embedding_api_key="test-only-key",
        embedding_model="test-embedding", embedding_dimension=3,
        max_upload_size_mb=1,
        rag_chunk_size=120, rag_chunk_overlap=20,
        summary_input_chars=2000,
    )
    runtime = Runtime(settings)
    Base.metadata.create_all(runtime.engine)
    runtime.cache.client = fakeredis.FakeRedis(decode_responses=True)
    runtime.vectors = VectorStore(settings, QdrantClient(":memory:"))
    model = ModelDouble()
    monkeypatch.setattr(runtime.providers, "embedding", model.embedding)
    monkeypatch.setattr(runtime.providers, "chat", model.chat)
    with TestClient(create_app(settings, runtime)) as client:
        yield client, runtime, model
