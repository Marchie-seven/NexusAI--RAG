import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

logger = logging.getLogger("nexusai")


class AppError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def failure(status: int, code: str, message: str, headers=None):
    return JSONResponse(
        status_code=status,
        content={"success": False, "data": None, "message": message, "code": code},
        headers=headers,
    )


def install_error_handlers(app: FastAPI):
    @app.exception_handler(AppError)
    async def app_error(_request: Request, error: AppError):
        headers = {"WWW-Authenticate": "Bearer"} if error.status == 401 else None
        return failure(error.status, error.code, error.message, headers)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, error: RequestValidationError):
        fields = [".".join(map(str, item["loc"][1:])) for item in error.errors()[:5]]
        return failure(422, "validation_error", "请求字段缺失或格式无效：" + "、".join(fields))

    @app.exception_handler(HTTPException)
    async def http_error(_request: Request, error: HTTPException):
        messages = {400: "请求格式无效", 404: "接口不存在", 405: "请求方法不受支持", 413: "请求体过大"}
        return failure(error.status_code, "http_error", messages.get(error.status_code, "请求失败"), error.headers)


class SafeErrors:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        started = completed = False

        async def track(message):
            nonlocal started, completed
            if message["type"] == "http.response.start":
                started = True
            elif message["type"] == "http.response.body" and not message.get("more_body"):
                completed = True
            await send(message)

        try:
            await self.app(scope, receive, track)
        except Exception as exc:
            logger.error("Unhandled request error (%s)", type(exc).__name__)
            if not started:
                await failure(500, "server_error", "服务器暂时无法处理请求，请稍后重试")(scope, receive, send)
            elif not completed:
                await send({"type": "http.response.body", "body": b"", "more_body": False})
