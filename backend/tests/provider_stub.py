"""Loopback OpenAI-compatible test provider. Start it only for integration tests."""

import asyncio
import json
import time

from fastapi import FastAPI
from fastapi.responses import StreamingResponse

app = FastAPI()


@app.post("/v1/embeddings")
def embeddings(body: dict):
    texts = body["input"]
    if isinstance(texts, str):
        texts = [texts]
    return {
        "object": "list", "model": body["model"], "usage": {"total_tokens": 20, "prompt_tokens": 20},
        "data": [
            {"object": "embedding", "index": index,
             "embedding": [0.0, 1.0, 0.0] if "宇宙弦" in text else [1.0, 0.0, 0.0]}
            for index, text in enumerate(texts)
        ],
    }


@app.post("/v1/chat/completions")
def completion(body: dict):
    model = body["model"]
    base = {"id": "nexusai-loopback-test", "created": int(time.time()), "model": model}
    if not body.get("stream"):
        return {
            **base, "object": "chat.completion", "choices": [{
                "index": 0, "message": {"role": "assistant", "content": (
                    "## 文档概述\n这份测试资料讨论光合作用。\n"
                    "## 核心知识点\n光能转化为化学能。\n"
                    "## 重点内容\n叶绿体参与该过程。\n"
                    "## 学习建议\n通过概念图复习。"
                )}, "finish_reason": "stop",
            }], "usage": {"completion_tokens": 35, "prompt_tokens": 50, "total_tokens": 85},
        }

    async def chunks():
        question = json.loads(body["messages"][-1]["content"])["question"]
        slow = "慢速测试" in question
        if "安全渲染测试" in question:
            fragments = (
                "用代码表达概念【1】。\n\n",
                "```python\ndef study():\n    return True\n```\n\n",
                '<img alt="nexusTestMarkup">',
            )
        else:
            fragments = ("光合作用将光能", "转化为化学能【", "1】。\n\n", "可以结合叶绿体的位置复习【1】。")
        for index, text in enumerate(fragments):
            delta = {"content": text}
            if index == 0:
                delta["role"] = "assistant"
            frame = {
                **base, "object": "chat.completion.chunk",
                "choices": [{"index": 0, "finish_reason": None, "delta": delta}],
            }
            yield f"data: {json.dumps(frame, ensure_ascii=False)}\n\n"
            await asyncio.sleep(2.0 if slow else 0.11)
        frame = {**base, "object": "chat.completion.chunk", "choices": [{"index": 0, "finish_reason": "stop", "delta": {}}]}
        yield f"data: {json.dumps(frame)}\n\ndata: [DONE]\n\n"

    return StreamingResponse(chunks(), media_type="text/event-stream")
