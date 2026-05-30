"""
HDA Image Intelligence System — FastAPI Entry Point
"""
import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from core.config import settings
from core.database import Base, engine
from core.schema_upgrade import upgrade_schema, auto_correct_database_paths
import models.domain  # noqa: F401 — register tables

for dir_path in [
    settings.IMAGES_DIR,
    settings.THUMBNAILS_DIR,
    settings.FACE_CROPS_DIR,
    settings.MODELS_DIR,
    settings.LOGS_DIR,
    settings.STORAGE_PATH,
]:
    os.makedirs(dir_path, exist_ok=True)

Base.metadata.create_all(bind=engine)
upgrade_schema()
auto_correct_database_paths()

app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Archive image intelligence: InsightFace, Qdrant, person labeling, search, clustering.",
    version="2.0.0",
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    docs_url="/docs",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:5174",
        "http://localhost:3005",
        "http://localhost:3010",
        "http://localhost:3000",
        "http://127.0.0.1:3010",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:3005",
        "app://.",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static/thumbnails", StaticFiles(directory=settings.THUMBNAILS_DIR), name="thumbnails")
app.mount("/static/face_crops", StaticFiles(directory=settings.FACE_CROPS_DIR), name="face_crops")


@app.get("/")
def root():
    from services.face_service import insightface_service

    return {
        "app": settings.PROJECT_NAME,
        "version": "2.0.0",
        "docs": "/docs",
        "status": "running",
        "ai": insightface_service.status(),
        "database": "postgresql" if settings.DATABASE_URL.startswith("postgresql") else "sqlite",
        "qdrant_mode": settings.QDRANT_MODE,
        "async_processing": settings.USE_ASYNC_PROCESSING,
    }


from api.routes import upload, images, persons, search, clustering

app.include_router(upload.router, prefix=f"{settings.API_V1_STR}/upload", tags=["Upload"])
app.include_router(images.router, prefix=f"{settings.API_V1_STR}/images", tags=["Images"])
app.include_router(persons.router, prefix=f"{settings.API_V1_STR}/persons", tags=["Persons"])
app.include_router(search.router, prefix=f"{settings.API_V1_STR}/search", tags=["Search"])
app.include_router(clustering.router, prefix=f"{settings.API_V1_STR}/clustering", tags=["Clustering"])
