"""
Qdrant vector store — local disk or remote server.
"""
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct, Filter, FieldCondition, MatchValue, IsEmptyCondition, PayloadField
import uuid
import os

from core.config import settings

COLLECTION_NAME = "face_embeddings"
EMBEDDING_DIM = 512


class VectorStore:
    def __init__(self):
        self._client = None

    @property
    def client(self) -> QdrantClient:
        if self._client is None:
            if settings.QDRANT_MODE == "server":
                self._client = QdrantClient(
                    url=settings.QDRANT_URL,
                    api_key=settings.QDRANT_API_KEY,
                )
                print(f"[Qdrant] Connected to server: {settings.QDRANT_URL}")
            else:
                os.makedirs(settings.QDRANT_LOCAL_PATH, exist_ok=True)
                lock_file = os.path.join(settings.QDRANT_LOCAL_PATH, ".lock")
                if os.path.exists(lock_file):
                    try:
                        os.remove(lock_file)
                    except OSError:
                        pass
                self._client = QdrantClient(path=settings.QDRANT_LOCAL_PATH)
                print(f"[Qdrant] Local store: {settings.QDRANT_LOCAL_PATH}")
            self._ensure_collection()
        return self._client

    def _ensure_collection(self):
        names = [c.name for c in self._client.get_collections().collections]
        if COLLECTION_NAME not in names:
            self._client.create_collection(
                collection_name=COLLECTION_NAME,
                vectors_config=VectorParams(size=EMBEDDING_DIM, distance=Distance.COSINE),
            )
            print(f"[Qdrant] Created collection: {COLLECTION_NAME}")

    def add_embedding(
        self, embedding: list, face_id: int, image_id: int, person_id: int = None
    ) -> str:
        point_id = str(uuid.uuid4())
        self.client.upsert(
            collection_name=COLLECTION_NAME,
            points=[
                PointStruct(
                    id=point_id,
                    vector=embedding,
                    payload={
                        "face_id": face_id,
                        "image_id": image_id,
                        "person_id": person_id,
                    },
                )
            ],
        )
        return point_id

    def search_similar(self, embedding: list, top_k: int = 10, score_threshold: float = 0.5):
        return self.client.query_points(
            collection_name=COLLECTION_NAME,
            query=embedding,
            limit=top_k,
            score_threshold=score_threshold,
        ).points

    def search_labeled(self, embedding: list, top_k: int = 5, score_threshold: float = 0.55):
        return self.client.query_points(
            collection_name=COLLECTION_NAME,
            query=embedding,
            limit=top_k,
            score_threshold=score_threshold,
            query_filter=Filter(
                must_not=[
                    IsEmptyCondition(
                        is_empty=PayloadField(key="person_id")
                    )
                ]
            )
        ).points

    def update_person_id(self, point_id: str, person_id: int):
        self.client.set_payload(
            collection_name=COLLECTION_NAME,
            payload={"person_id": person_id},
            points=[point_id],
        )

    def delete_embedding(self, point_id: str):
        self.client.delete(collection_name=COLLECTION_NAME, points_selector=[point_id])

    def get_embedding(self, point_id: str):
        points = self.client.retrieve(
            collection_name=COLLECTION_NAME,
            ids=[point_id],
            with_vectors=True,
        )
        if points:
            return points[0].vector
        return None

    def scroll_unlabeled(self, limit: int = 500):
        """Return points with no person_id assigned."""
        return self.client.scroll(
            collection_name=COLLECTION_NAME,
            scroll_filter=Filter(
                must_not=[FieldCondition(key="person_id", match=MatchValue(value=None))]
            ),
            limit=limit,
            with_vectors=True,
            with_payload=True,
        )[0]

    def count(self) -> int:
        return self.client.get_collection(COLLECTION_NAME).points_count


vector_store = VectorStore()
