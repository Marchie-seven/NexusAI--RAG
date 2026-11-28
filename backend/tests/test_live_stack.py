"""Opt-in integration through HTTP, Redis and a real Qdrant server."""

import os
import time
from uuid import uuid4

import httpx
import pytest
from qdrant_client import QdrantClient, models
from redis import Redis

from test_workflows import TEXT, account, ask, conversation, data, events, kb, upload

LIVE_URL = os.getenv("NEXUS_LIVE_URL")

pytestmark = pytest.mark.skipif(not LIVE_URL, reason="requires an isolated running NexusAI test stack")


def test_real_stack_ingestion_cache_chat_and_vector_cleanup():
    collection = os.environ["NEXUS_LIVE_COLLECTION"]
    vectors = QdrantClient(url=os.environ["NEXUS_LIVE_QDRANT"], check_compatibility=False)
    redis = Redis.from_url(os.environ["NEXUS_LIVE_REDIS"], decode_responses=True)
    prefix = "integration-" + uuid4().hex[:12]
    with httpx.Client(base_url=LIVE_URL, timeout=30) as client:
        headers, user = account(client, prefix)
        kb_path = "/api/v1/knowledge-bases"
        assert data(client.get(kb_path, headers=headers))["total"] == 0
        cache_key = f"nexusai:knowledge:v1:{user['id']}:"
        assert len(list(redis.scan_iter(cache_key + "*"))) == 1
        base = kb(client, headers, "联调知识库")
        chat = None
        try:
            assert data(client.get(kb_path, headers=headers))["total"] == 1
            assert len(list(redis.scan_iter(cache_key + "*"))) == 2
            file = data(upload(client, headers, base, "integration.txt"))
            path = "/api/v1/documents/" + file["id"]
            end = time.monotonic() + 25
            status = "pending"
            while time.monotonic() < end:
                item = data(client.get(path, headers=headers))
                status = item["status"]
                if status in ("completed", "failed"):
                    break
                time.sleep(0.35)
            assert status == "completed", item
            scope = models.Filter(must=[
                models.FieldCondition(key="user_id", match=models.MatchValue(value=user["id"])),
                models.FieldCondition(key="knowledge_base_id", match=models.MatchValue(value=base["id"])),
                models.FieldCondition(key="document_id", match=models.MatchValue(value=file["id"])),
            ])
            assert vectors.count(collection, count_filter=scope, exact=True).count > 0

            chat = conversation(client, headers, base)
            received = events(ask(client, headers, chat))
            answer = received[-1][1]["message"]
            assert answer["status"] == "completed"
            assert answer["citations"][0]["filename"] == "integration.txt"
            assert TEXT in answer["citations"][0]["excerpt"]
            insufficient = events(ask(client, headers, chat, "宇宙弦是什么？"))
            assert "资料不足" in insufficient[-1][1]["message"]["content"]
            summary_path = path + "/summary"
            summary = events(client.post(summary_path, headers=headers))[-1][1]["summary"]
            assert summary["content"] and summary["summarized_at"]
            assert data(client.get(summary_path, headers=headers)) == summary
            assert not data(client.delete(path, headers=headers))["cleanup_pending"]
            assert vectors.count(collection, count_filter=scope, exact=True).count == 0
            assert data(client.get(kb_path, headers=headers))["items"][0]["file_count"] == 0
        finally:
            if chat:
                client.delete("/api/v1/conversations/" + chat["id"], headers=headers)
            client.delete(kb_path + "/" + base["id"], headers=headers)
            redis.close()
            vectors.close()
