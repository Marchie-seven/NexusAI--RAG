import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
from threading import Event

import httpx

from app.services.ollama import Ollama
from test_workflows import ROOT, account, ask, data, events, kb, upload
from app.services.ingestion import process_document


class LocalModelDouble:
    def __init__(self):
        self.calls = []
        self.offline = False
        self.fail_load = False
        self.slow = False
        self.started = Event()

    def __call__(self, request):
        if self.offline:
            raise httpx.ConnectError("offline", request=request)
        path = request.url.path
        if path == "/api/tags":
            return httpx.Response(200, json={"models": [
                {"name": name, "digest": name, "size": index * 1024, "details": {"parameter_size": "4B"}}
                for index, name in enumerate(("first:latest", "second:latest", "embed:latest", "other:cloud"), 1)
            ]})
        if path == "/api/show":
            name = json.loads(request.content)["model"]
            caps = ["embedding"] if name == "embed:latest" else ["completion", "thinking"]
            flags = [True, False] if name == "first:latest" else [True]
            return httpx.Response(200, json={"capabilities": caps, "thinking": {"values": flags}})
        if path == "/api/version":
            return httpx.Response(200, json={"version": "test-provider"})
        if path == "/api/ps":
            return httpx.Response(200, json={"models": [{"name": "first:latest", "size": 1024, "size_vram": 768}]})
        assert path == "/api/chat"
        body = json.loads(request.content)
        self.calls.append(body)
        if self.fail_load:
            return httpx.Response(500, json={"error": "test model cannot load"})
        if self.slow:
            signal = self.started

            class SlowChat(httpx.AsyncByteStream):
                async def __aiter__(self):
                    yield json.dumps({"message": {"thinking": "思考片段"}}).encode() + b"\n"
                    signal.set()
                    await asyncio.sleep(15)

            return httpx.Response(200, stream=SlowChat())
        rendered = []
        if body["think"]:
            rendered.append({"message": {"thinking": "独立思考字段"}})
        model = body["model"]
        answer = "基于资料的回答【1】" if "sources" in body["messages"][-1]["content"] else "普通回答"
        rendered.append({"message": {"content": answer}})
        rendered.append({"done": True, "model": model, "prompt_eval_count": 72, "eval_count": 32,
                         "eval_duration": 2_000_000_000, "total_duration": 2_100_000_000})
        return httpx.Response(200, content="\n".join(json.dumps(frame) for frame in rendered))


def install(app_client):
    client, runtime, _ = app_client
    runtime.settings.ollama_base_url = "http://127.0.0.1:11434"
    runtime.settings.llm_model = "first:latest"
    runtime.settings.embedding_model = "embed:latest"
    provider = LocalModelDouble()
    transport = httpx.MockTransport(provider)
    runtime.ollama = Ollama(runtime.settings, transport=transport, async_transport=transport)
    return client, runtime, provider


def create(client, headers, model="first:latest", **extra):
    return client.post(ROOT + "/conversations", headers=headers, json={"mode": "general", "model": model, **extra})


def answer(client, headers, chat, thinking=False):
    return events(client.post(ROOT + f"/conversations/{chat['id']}/messages/stream", headers=headers,
                              json={"content": "请回答", "thinking": thinking}))


def test_general_thinking_stream_history_and_catalog(app_client):
    client, runtime, provider = install(app_client)
    headers, _ = account(client)
    runtime.settings.embedding_api_key = type(runtime.settings.embedding_api_key)("")
    models = data(client.get(ROOT + "/models?refresh=true", headers=headers))
    assert models["connected"]
    assert [(m["name"], m["chat"]) for m in models["models"]] == [
        ("first:latest", True), ("second:latest", True), ("embed:latest", False)
    ]
    assert models["models"][0]["thinking"] == "toggle"
    assert models["models"][1]["thinking"] == "required"
    assert create(client, headers, model="embed:latest").status_code == 422
    assert create(client, headers, model="missing:latest").status_code == 404

    chat = data(create(client, headers))
    first = answer(client, headers, chat)
    assert [event for event, _ in first] == ["start", "phase", "delta", "done"]
    assert first[-1][1]["message"]["thinking_enabled"] is False
    assert first[-1][1]["message"]["citations"] == []
    second = answer(client, headers, chat, thinking=True)
    assert provider.calls[0]["think"] is False and provider.calls[1]["think"] is True
    assert provider.calls[1]["messages"][2] == {"role": "assistant", "content": "普通回答"}
    message = second[-1][1]["message"]
    assert message["thinking"] == "独立思考字段" and message["content"] == "普通回答"
    assert message["model"] == "first:latest" and message["metrics"]["tokens_per_second"] == 16
    assert second[-1][1]["message"] == data(client.get(
        ROOT + f"/conversations/{chat['id']}/messages", headers=headers
    ))["items"][-1]
    assert data(client.get(ROOT + "/models/status", headers=headers))["running"][0]["vram_bytes"] == 768


def test_model_selection_switch_mode_and_error_paths(app_client):
    client, runtime, provider = install(app_client)
    headers, _ = account(client)
    other, _ = account(client, "other-model-user")
    data(client.patch(ROOT + "/models/preference", headers=headers, json={"model": "second:latest"}))
    assert data(client.get(ROOT + "/models", headers=headers))["preferred_model"] == "second:latest"
    assert data(client.get(ROOT + "/models", headers=other))["preferred_model"] is None

    general = data(client.post(ROOT + "/conversations", headers=headers, json={"mode": "general"}))
    assert general["model"] == "second:latest"
    result = answer(client, headers, general)
    assert provider.calls[-1]["model"] == "second:latest" and provider.calls[-1]["think"] is True
    assert result[-1][1]["message"]["model"] == "second:latest"
    base = kb(client, headers)
    assert create(client, headers, knowledge_base_id=base["id"]).status_code == 422
    assert client.post(ROOT + "/conversations", headers=headers, json={"mode": "rag"}).status_code == 422
    data(upload(client, headers, base))
    assert process_document(runtime)
    rag = data(client.post(ROOT + "/conversations", headers=headers, json={
        "mode": "rag", "knowledge_base_id": base["id"], "model": "first:latest",
    }))
    answer_path = events(ask(client, headers, rag))
    assert answer_path[-1][1]["message"]["citations"]
    assert provider.calls[-1]["model"] == "first:latest" and len(provider.calls[-1]["messages"]) == 2
    assert data(client.get(ROOT + "/models/status", headers=other))["last_generation"] is None

    provider.fail_load = True
    failed = answer(client, headers, general)
    assert failed[-2][1]["code"] == "model_load_failed"
    assert failed[-1][1]["message"]["status"] == "failed"
    provider.fail_load, provider.offline = False, True
    failed = answer(client, headers, general)
    assert failed[-2][1]["code"] == "ollama_unavailable"
    assert data(client.get(ROOT + "/models/status", headers=headers))["connected"] is False


def test_native_stop_and_regenerate_keeps_thinking_separate(app_client):
    client, _, provider = install(app_client)
    headers, _ = account(client)
    chat = data(create(client, headers))
    prefix = ROOT + f"/conversations/{chat['id']}"
    provider.slow = True
    with ThreadPoolExecutor(max_workers=1) as executor:
        running = executor.submit(answer, client, headers, chat, True)
        assert provider.started.wait(5)
        message = data(client.get(prefix + "/messages", headers=headers))["items"][-1]
        data(client.post(prefix + f"/messages/{message['id']}/stop", headers=headers))
        cancelled = running.result(timeout=5)[-1][1]["message"]
    assert cancelled["status"] == "cancelled" and not cancelled["content"]
    assert cancelled["thinking"] == "思考片段"

    provider.slow = False
    regenerated = events(client.post(prefix + "/regenerate", headers=headers, json={"thinking": False}))
    message = regenerated[-1][1]["message"]
    assert message["id"] == cancelled["id"] and message["status"] == "completed"
    assert message["content"] == "普通回答" and not message["thinking"]
