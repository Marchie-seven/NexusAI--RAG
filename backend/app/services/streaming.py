import asyncio
import json
import logging
from contextlib import aclosing, suppress
from time import monotonic

import anyio
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from app.core.errors import AppError
from app.rag.retrieval import INSUFFICIENT, InlineCitations, prompt, retrieve
from app.schemas.api import GenerationMetrics
from app.services.conversations import GENERATION_TIMEOUT, Generation, finish, is_active

logger = logging.getLogger("nexusai.stream")
KEEPALIVE = ": keep-alive\n\n"
GENERAL_SYSTEM = "你是 NexusAI 学习助手，用中文清楚回答当前问题。需要时用 Markdown 和代码块。"
THINKING_LIMIT = 16000


def event(name: str, data=None):
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return f"event: {name}\ndata: {payload}\n\n"


def response(events):
    return StreamingResponse(events, media_type="text/event-stream", headers={
        "Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no",
    })


async def tokens(app, generation, state):
    citations = None
    question = generation.question.content
    if generation.mode == "rag":
        yield "phase", {"stage": "retrieving"}
        started = monotonic()
        sources = await retrieve(app, generation.user_id, generation.kb_id, question, generation.history)
        state["retrieval_ms"] = round((monotonic() - started) * 1000, 2)
        prompt_messages, sources = prompt(question, generation.history, sources, app.settings.rag_input_chars)
        if not sources:
            yield "delta", {"text": INSUFFICIENT}
            return
        citations = state["inline"] = InlineCitations(sources)
        messages = [
            {"role": role, "content": message.content}
            for role, message in zip(("system", "user"), prompt_messages, strict=True)
        ]
    else:
        history = generation.history.copy()
        budget = app.settings.rag_input_chars or 2750
        remaining = budget - len(GENERAL_SYSTEM) - len(question)
        while history and (sum(len(turn["content"]) + 16 for turn in history) > remaining or history[0]["role"] != "user"):
            history.pop(0)
        messages = [{"role": "system", "content": GENERAL_SYSTEM}, *history, {"role": "user", "content": question}]

    yield "phase", {"stage": "waiting_model"}
    if app.ollama:
        _, show = await run_in_threadpool(app.ollama.chat_model, generation.model)
        state["model"] = generation.model
        async with aclosing(app.ollama.stream(generation.model, messages, generation.thinking, show)) as chunks:
            async for chunk in chunks:
                if chunk.enabled is not None:
                    state["thinking_enabled"] = chunk.enabled
                if chunk.thinking:
                    yield "thinking", {"text": chunk.thinking}
                if text := citations.append(chunk.content) if citations else chunk.content:
                    yield "delta", {"text": text}
                if chunk.metrics:
                    state["metrics"] = chunk.metrics
                    state["model"] = chunk.metrics.model or state["model"]
    else:
        from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

        types = {"system": SystemMessage, "user": HumanMessage, "assistant": AIMessage}
        state["model"] = generation.model
        model = app.providers.chat()
        async for fragment in model.astream([types[item["role"]](content=item["content"]) for item in messages]):
            if text := citations.append(fragment.text) if citations else fragment.text:
                yield "delta", {"text": text}
    if citations and (text := citations.append("", final=True)):
        yield "delta", {"text": text}


async def answer_events(app, generation: Generation):
    body = ""
    thinking = ""
    state = {}
    status, error, code = "cancelled", None, None
    iterator = tokens(app, generation, state)
    pending = None
    started = monotonic()
    last_check = started
    last_ping = started

    async def next_delta():
        with app.providers.tracing():
            return await anext(iterator)

    try:
        yield event("start", {
            "question": generation.question.model_dump(mode="json"),
            "answer": generation.answer.model_dump(mode="json"),
        })
        pending = asyncio.create_task(next_delta())
        while True:
            done, _ = await asyncio.wait([pending], timeout=0.65)
            now = monotonic()
            if now - started >= GENERATION_TIMEOUT:
                raise AppError(504, "generation_timeout", "生成回答超时，请重试")
            if now - last_check >= 0.6:
                last_check = now
                if not await run_in_threadpool(is_active, app, generation):
                    break
            if done:
                try:
                    kind, payload = pending.result()
                except StopAsyncIteration:
                    if not body.strip():
                        raise AppError(502, "empty_answer", "模型未返回最终答案，请重新生成")
                    status = "completed"
                    break
                if kind == "delta":
                    body += payload["text"]
                    if len(body) > 30000:
                        raise AppError(502, "response_too_long", "模型回答超过长度限制")
                elif kind == "thinking":
                    part = payload["text"][:THINKING_LIMIT - len(thinking)]
                    thinking += part
                    if not part:
                        pending = asyncio.create_task(next_delta())
                        continue
                    payload = {"text": part}
                yield event(kind, payload)
                pending = asyncio.create_task(next_delta())
                last_ping = now
            elif now - last_ping >= 10:
                last_ping = now
                yield KEEPALIVE
    except (GeneratorExit, asyncio.CancelledError):
        raise
    except AppError as exc:
        status, error, code = "failed", exc.message, exc.code
    except Exception as exc:
        logger.warning("Generation failed (%s)", type(exc).__name__)
        status, error, code = "failed", "模型调用失败，请检查 LLM 服务后重试", "llm_failed"
    finally:
        with anyio.CancelScope(shield=True):
            if pending is not None:
                pending.cancel()
                with suppress(asyncio.CancelledError, Exception):
                    await pending
            await iterator.aclose()
            sources = state["inline"].citations() if "inline" in state else []
            if generation.mode == "rag" and status == "completed" and not sources:
                body = INSUFFICIENT
            metrics = state.get("metrics") or GenerationMetrics(model=state.get("model"))
            metrics.elapsed_ms = round((monotonic() - started) * 1000, 2)
            metrics.retrieval_ms = state.get("retrieval_ms")
            saved = await run_in_threadpool(
                finish, app, generation, status, body, sources, error,
                state.get("model"), thinking, state.get("thinking_enabled"), metrics,
            )

    if error and saved is not None and saved.status == "failed":
        yield event("error", {"code": code, "message": error})
    yield event("done", {"message": saved.model_dump(mode="json") if saved else None})
