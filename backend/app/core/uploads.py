from starlette.formparsers import MultiPartException
from starlette.exceptions import HTTPException

from app.core.errors import failure
from app.services.uploads import FILE_LIMIT_ERROR


class RequestLimit:
    def __init__(self, app, max_bytes: int):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in ("POST", "PATCH"):
            return await self.app(scope, receive, send)
        path = scope["path"].rstrip("/")
        if not path.startswith("/api/v1/"):
            return await self.app(scope, receive, send)
        is_upload = path.startswith("/api/v1/knowledge-bases/") and path.endswith("/documents")
        limit = self.max_bytes if is_upload else 64 * 1024
        raw_length = dict(scope["headers"]).get(b"content-length", b"")
        if raw_length.isdigit() and (len(raw_length) >= 20 or int(raw_length) > limit):
            error = failure(413, "file_size", FILE_LIMIT_ERROR) if is_upload else failure(413, "body_size", "请求体过大")
            return await error(scope, receive, send)
        size = 0

        async def limited_receive():
            nonlocal size
            incoming = await receive()
            if incoming["type"] == "http.request":
                size += len(incoming.get("body", b""))
                if size > limit:
                    if is_upload:
                        raise MultiPartException(FILE_LIMIT_ERROR)
                    raise HTTPException(status_code=413)
            return incoming

        return await self.app(scope, limited_receive, send)
