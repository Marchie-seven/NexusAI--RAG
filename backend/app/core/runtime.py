from pathlib import Path

from app.core.cache import Cache
from app.core.config import Settings
from app.core.database import make_database
from app.rag.providers import Providers
from app.rag.vectors import VectorStore
from app.services.ollama import Ollama


class Runtime:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.engine, self.sessions = make_database(settings)
        self.cache = Cache(settings.redis_url.get_secret_value())
        self.providers = Providers(settings)
        self.ollama = Ollama(settings) if settings.ollama_base_url else None
        self.vectors = VectorStore(settings)
        self.upload_dir = Path(settings.upload_dir).resolve()

    async def close(self):
        if self.ollama:
            await self.ollama.close()
        await self.providers.close()
        self.cache.client.close()
        self.vectors.close()
        self.engine.dispose()
