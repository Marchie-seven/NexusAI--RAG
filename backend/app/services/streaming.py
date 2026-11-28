import asyncio
import json
import logging
from contextlib import suppress
from time import monotonic

import anyio
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from app.core.errors import AppError
from app.rag.retrieval import INSUFFICIENT, InlineCitations, prompt, retrieve
from app.services.conversations import GENERATION_TIMEOUT, Generation, finish, is_active

logger = logging.getLogger("nexusai.stream")
KEEPALIVE = ": keep-alive\n\n"


def event(name: str, data=None):
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return f"event: {name}\ndata: {payload}\n\n"


def response(events):
    return StreamingResponse(events, media_type="text/event-stream", headers={
        "Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no",
    })


async def tokens(app, generation, state):
    sources = await retrieve(app, generation.user_id, generation.kb_id, generation.question.content, generation.history)
    messages, sources = prompt(generation.question.content, generation.history, sources, app.settings.rag_input_chars)
    if not sources:
        yield INSUFFICIENT
        return
    citations = state["inline"] = InlineCitations(sources)
    model = app.providers.chat()
    async for fragment in model.astream(messages):
        if text := citations.append(fragment.text):
            yield text
    if text := citations.append("", final=True):
        yield text


async def answer_events(app, generation: Generation):
    body = ""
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
                    delta = pending.result()
                except StopAsyncIteration:
                    status = "completed"
                    break
                if not delta:
                    pending = asyncio.create_task(next_delta())
                    continue
                body += delta
                if len(body) > 30000:
                    raise AppError(502, "response_too_long", "模型回答超过长度限制")
                yield event("delta", {"text": delta})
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
            if status == "completed" and not sources:
                body = INSUFFICIENT
            saved = await run_in_threadpool(finish, app, generation, status, body, sources, error)

    if error and saved is not None and saved.status == "failed":
        yield event("error", {"code": code, "message": error})
    yield event("done", {"message": saved.model_dump(mode="json") if saved else None})
