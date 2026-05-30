import os
from typing import Optional
from pydantic_settings import BaseSettings
from pathlib import Path

PROJECT_ROOT = str(Path(__file__).resolve().parent.parent.parent)


class Settings(BaseSettings):
    PROJECT_NAME: str = "HDA Image Intelligence System"
    API_V1_STR: str = "/api/v1"
    ENV: str = "development"

    # PostgreSQL (production) — set DATABASE_URL in .env
    DATABASE_URL: str = f"sqlite:///{os.path.join(PROJECT_ROOT, 'storage', 'hda_archive.db')}"

    # Qdrant — local files or remote server
    QDRANT_MODE: str = "local"  # local | server
    QDRANT_LOCAL_PATH: str = os.path.join(PROJECT_ROOT, "storage", "qdrant_data")
    QDRANT_URL: str = "http://localhost:6333"
    QDRANT_API_KEY: Optional[str] = None

    # Storage
    STORAGE_PATH: str = os.path.join(PROJECT_ROOT, "storage")
    IMAGES_DIR: str = os.path.join(PROJECT_ROOT, "storage", "images")
    THUMBNAILS_DIR: str = os.path.join(PROJECT_ROOT, "storage", "thumbnails")
    FACE_CROPS_DIR: str = os.path.join(PROJECT_ROOT, "storage", "face_crops")
    LOGS_DIR: str = os.path.join(PROJECT_ROOT, "logs")
    MODELS_DIR: str = os.path.join(PROJECT_ROOT, "models")

    # InsightFace
    INSIGHTFACE_MODEL: str = "buffalo_l"
    MIN_FACE_CONFIDENCE: float = 0.5
    USE_GPU: bool = False

    # Duplicate detection
    USE_PERCEPTUAL_HASH: bool = True
    PHASH_HAMMING_THRESHOLD: int = 5

    # Celery + Redis (batch / background AI)
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/1"
    USE_ASYNC_PROCESSING: bool = False

    # Clustering
    CLUSTER_SIMILARITY_THRESHOLD: float = 0.55
    CLUSTER_MIN_FACES: int = 2

    class Config:
        env_file = os.path.join(PROJECT_ROOT, ".env")
        extra = "ignore"


settings = Settings()
