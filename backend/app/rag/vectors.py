import math
import threading

from qdrant_client import QdrantClient, models

from app.core.config import Settings
from app.core.errors import AppError


class VectorStore:
    def __init__(self, settings: Settings, client: QdrantClient | None = None):
        self.settings = settings
        self.collection = settings.qdrant_collection
        self.client = client
        self._lock = threading.Lock()
        self._initialized = False

    def connection(self) -> QdrantClient:
        if self.client is None:
            with self._lock:
                if self.client is None:
                    self.client = QdrantClient(
                        url=self.settings.qdrant_url,
                        api_key=self.settings.qdrant_api_key.get_secret_value() or None,
                        timeout=5,
                        check_compatibility=False,
                    )
        return self.client

    def close(self):
        if self.client is not None:
            self.client.close()

    def ensure_collection(self):
        if self._initialized:
            return
        client = self.connection()
        with self._lock:
            if self._initialized:
                return
            if not client.collection_exists(self.collection):
                try:
                    client.create_collection(
                        self.collection,
                        vectors_config=models.VectorParams(
                            size=self.settings.embedding_dimension, distance=models.Distance.COSINE
                        ),
                    )
                except Exception:
                    if not client.collection_exists(self.collection):
                        raise
            info = client.get_collection(self.collection)
            params = info.config.params.vectors
            if (
                not isinstance(params, models.VectorParams)
                or params.size != self.settings.embedding_dimension
                or params.distance != models.Distance.COSINE
            ):
                raise AppError(503, "vector_dimension", "Qdrant 集合的向量维度或距离配置不匹配，请检查服务端配置")
            for field in ("user_id", "knowledge_base_id", "document_id"):
                client.create_payload_index(
                    self.collection, field, models.PayloadSchemaType.KEYWORD, wait=True
                )
            self._initialized = True

    def validate_vector(self, vector: list[float]):
        if len(vector) != self.settings.embedding_dimension:
            raise AppError(503, "vector_dimension", "Embedding 输出维度与 EMBEDDING_DIMENSION 不一致")
        if not all(math.isfinite(value) for value in vector) or not any(vector):
            raise AppError(503, "invalid_vector", "Embedding 服务返回了不可用的向量")

    @staticmethod
    def scope(user_id: str, kb_id: str, document_id: str | None = None) -> models.Filter:
        fields = {"user_id": user_id, "knowledge_base_id": kb_id}
        if document_id:
            fields["document_id"] = document_id
        return models.Filter(must=[
            models.FieldCondition(key=key, match=models.MatchValue(value=value))
            for key, value in fields.items()
        ])

    def search(self, user_id: str, kb_id: str, query: list[float], completed_ids: list[str] | None = None):
        self.validate_vector(query)
        self.ensure_collection()
        query_filter = self.scope(user_id, kb_id)
        if completed_ids is not None:
            query_filter.must.append(models.FieldCondition(
                key="document_id", match=models.MatchAny(any=completed_ids),
            ))
        return self.connection().query_points(
            self.collection,
            query=query,
            query_filter=query_filter,
            limit=self.settings.rag_top_k,
            score_threshold=self.settings.rag_score_threshold,
            with_payload=False,
        ).points

    def upsert(self, points: list[models.PointStruct]):
        for point in points:
            self.validate_vector(point.vector)
        self.ensure_collection()
        self.connection().upsert(self.collection, points, wait=True)

    def delete(self, user_id: str, kb_id: str, document_id: str | None):
        client = self.connection()
        if client.collection_exists(self.collection):
            client.delete(
                self.collection,
                points_selector=models.FilterSelector(filter=self.scope(user_id, kb_id, document_id)),
                wait=True,
            )
