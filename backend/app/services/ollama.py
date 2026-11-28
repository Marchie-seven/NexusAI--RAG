import json
import threading
from collections.abc import AsyncIterator
from dataclasses import dataclass
from time import monotonic
from typing import Literal

import httpx

from app.core.config import Settings
from app.core.errors import AppError
from app.schemas.api import GenerationMetrics, LocalModel

ThinkMode = Literal["toggle", "required", "unsupported", "unknown"]


def think_mode(show: dict) -> ThinkMode:
    values = (show.get("thinking") or {}).get("values") or []
    can_enable = any(x is True or isinstance(x, str) for x in values)
    can_disable = any(x is False for x in values)
    if can_enable:
        return "toggle" if can_disable else "required"
    if can_disable or "thinking" not in (show.get("capabilities") or []):
        return "unsupported"
    return "unknown"


def think_option(show: dict, requested: bool):
    mode = think_mode(show)
    if mode in ("unsupported", "unknown"):
        return None
    if mode == "toggle" and not requested:
        return False
    metadata = show["thinking"]
    default = metadata.get("default")
    levels = [value for value in metadata["values"] if isinstance(value, str)]
    if default is True or isinstance(default, str) and default in levels:
        return default
    if levels:
        return levels[0]
    return True


def optional_int(value):
    return value if type(value) is int and value >= 0 else None


def milliseconds(frame, key):
    value = optional_int(frame.get(key))
    return round(value / 1_000_000, 2) if value is not None else None


@dataclass
class ModelChunk:
    content: str = ""
    thinking: str = ""
    enabled: bool | None = None
    metrics: GenerationMetrics | None = None


class Ollama:
    def __init__(self, settings: Settings, transport=None, async_transport=None):
        self.settings = settings
        self.sync = httpx.Client(
            base_url=settings.ollama_base_url, timeout=4, trust_env=False,
            follow_redirects=False, transport=transport,
        )
        self.async_client = httpx.AsyncClient(
            base_url=settings.ollama_base_url,
            timeout=httpx.Timeout(settings.model_timeout_seconds, connect=4),
            trust_env=False, follow_redirects=False, transport=async_transport,
        )
        self.lock = threading.Lock()
        self.cached_at = float("-inf")
        self.catalog: list[LocalModel] = []
        self.metadata: dict[str, tuple[str, dict]] = {}

    async def close(self):
        self.sync.close()
        await self.async_client.aclose()

    @staticmethod
    def _status(response: httpx.Response):
        if response.status_code == 404:
            raise AppError(404, "model_not_found", "Ollama 找不到此模型，请刷新本地模型列表")
        if not response.is_success:
            raise AppError(502, "model_load_failed", "Ollama 无法加载或运行所选模型，请检查服务日志及可用内存")

    def _request(self, method, path, **kwargs):
        try:
            response = self.sync.request(method, path, **kwargs)
            self._status(response)
            return response.json()
        except httpx.RequestError as exc:
            raise AppError(503, "ollama_unavailable", "无法连接本机 Ollama，请检查服务") from exc
        except ValueError as exc:
            raise AppError(502, "ollama_response", "Ollama 返回了无法识别的信息") from exc

    def list_models(self, refresh=False) -> list[LocalModel]:
        with self.lock:
            age = monotonic() - self.cached_at
            if age < (3 if refresh else 60):
                return self.catalog
            entries = self._request("GET", "/api/tags").get("models") or []
            catalog, metadata = [], {}
            for entry in entries:
                name = entry.get("name") or entry.get("model")
                if (not isinstance(name, str) or not name or len(name) > 180 or name.endswith((":cloud", "-cloud"))
                        or entry.get("remote_host") or entry.get("remote_model")):
                    continue
                digest = entry.get("digest") or ""
                saved_digest, show = self.metadata.get(name, ("", {}))
                if refresh or not digest or digest != saved_digest or not show:
                    try:
                        show = self._request("POST", "/api/show", json={"model": name})
                    except AppError as exc:
                        if exc.code != "model_not_found":
                            raise
                        continue
                if show.get("remote_host") or show.get("remote_model"):
                    continue
                details = entry.get("details") or show.get("details") or {}
                capabilities = show.get("capabilities") or []
                embedding = "embedding" in capabilities or name == self.settings.embedding_model
                chat = "completion" in capabilities and name != self.settings.embedding_model
                catalog.append(LocalModel(
                    name=name, parameter_size=details.get("parameter_size"), size_bytes=optional_int(entry.get("size")),
                    chat=chat, embedding=embedding, thinking=think_mode(show) if chat else "unsupported",
                ))
                metadata[name] = (digest, show)
            self.catalog, self.metadata, self.cached_at = catalog, metadata, monotonic()
            return catalog

    def chat_model(self, name: str) -> tuple[LocalModel, dict]:
        with self.lock:
            stale = monotonic() - self.cached_at >= 60
        self.list_models()
        with self.lock:
            model = next((item for item in self.catalog if item.name == name), None)
            metadata = self.metadata.get(name)
        if model is None and not stale:
            self.list_models(refresh=True)
            with self.lock:
                model = next((item for item in self.catalog if item.name == name), None)
                metadata = self.metadata.get(name)
        if model is None or metadata is None:
            raise AppError(404, "model_not_found", "所选模型未安装，请刷新模型列表")
        if not model.chat:
            raise AppError(422, "model_not_chat", "该模型无法用于对话")
        return model, metadata[1]

    def status(self):
        version = self._request("GET", "/api/version").get("version")
        active = self._request("GET", "/api/ps").get("models") or []
        return version, active

    async def stream(self, name: str, messages: list[dict], requested: bool, show: dict) -> AsyncIterator[ModelChunk]:
        option = think_option(show, requested)
        payload = {
            "model": name, "messages": messages, "stream": True,
            "keep_alive": self.settings.ollama_keep_alive,
            "options": {"num_ctx": self.settings.ollama_context_tokens,
                        "num_predict": self.settings.llm_max_output_tokens, "temperature": 0.2},
        }
        if option is not None:
            payload["think"] = option
        first = None
        started = monotonic()
        try:
            async with self.async_client.stream("POST", "/api/chat", json=payload) as response:
                self._status(response)
                yield ModelChunk(enabled=bool(option) if option is not None else None)
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    frame = json.loads(line)
                    if "error" in frame:
                        raise AppError(502, "model_load_failed", "Ollama 生成中断，请检查模型及运行日志")
                    message = frame.get("message") or {}
                    content = message.get("content") or ""
                    thinking = message.get("thinking") or ""
                    if content and first is None:
                        first = round((monotonic() - started) * 1000, 2)
                    if content or thinking:
                        yield ModelChunk(content=content, thinking=thinking)
                    if frame.get("done") is True:
                        output = optional_int(frame.get("eval_count"))
                        evaluation = milliseconds(frame, "eval_duration")
                        yield ModelChunk(metrics=GenerationMetrics(
                            model=frame.get("model") or name, prompt_tokens=optional_int(frame.get("prompt_eval_count")),
                            output_tokens=output, load_ms=milliseconds(frame, "load_duration"),
                            model_ms=milliseconds(frame, "total_duration"), first_answer_ms=first,
                            tokens_per_second=round(1000 * output / evaluation, 2)
                            if output is not None and evaluation else None,
                        ))
                        return
        except httpx.TimeoutException as exc:
            raise AppError(504, "model_timeout", "Ollama 模型等待超时，请稍后重试") from exc
        except httpx.RequestError as exc:
            raise AppError(503, "ollama_unavailable", "无法连接本机 Ollama，请检查服务") from exc
        except ValueError as exc:
            raise AppError(502, "ollama_response", "Ollama 返回了无法识别的数据") from exc
        raise AppError(502, "ollama_incomplete", "Ollama 流提前结束，请重新生成")
