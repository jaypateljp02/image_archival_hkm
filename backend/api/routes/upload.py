"""
Upload API — image storage, duplicate detection, InsightFace processing.
Sync by default; optional Celery queue for batch workloads.
"""
from fastapi import APIRouter, File, UploadFile, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List
import shutil
import os
import uuid
from pathlib import Path
from datetime import datetime

from core.database import get_db
from core.config import settings
from models.domain import Image
from services.duplicate import (
    sha256_file,
    compute_phash,
    find_exact_duplicate,
    find_near_duplicate,
)
from services.image_processor import (
    ingest_image_record,
    process_faces_for_image,
    finalize_image_processing,
    mark_image_failed,
)
from services.face_service import insightface_service
from worker.tasks import process_image_task

router = APIRouter()


@router.get("/health")
def upload_health():
    return {"ai": insightface_service.status(), "async_enabled": settings.USE_ASYNC_PROCESSING}


@router.get("/task/{task_id}")
def get_task_status(task_id: str):
    from worker.celery_app import celery_app

    result = celery_app.AsyncResult(task_id)
    return {
        "task_id": task_id,
        "state": result.state,
        "ready": result.ready(),
        "result": result.result if result.ready() else None,
    }


def _save_upload_file(file: UploadFile, ext: str) -> tuple[str, str]:
    now = datetime.now()
    year_month_dir = os.path.join(settings.IMAGES_DIR, str(now.year), f"{now.month:02d}")
    os.makedirs(year_month_dir, exist_ok=True)
    temp_filename = f"temp_{uuid.uuid4().hex}{ext}"
    temp_path = os.path.join(year_month_dir, temp_filename)
    with open(temp_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    # Bake EXIF orientation so InsightFace and the browser use the same coordinate space
    try:
        from PIL import Image, ImageOps
        with Image.open(temp_path) as img:
            exif = img.getexif()
            if exif:
                orientation = exif.get(0x0112)
                if orientation and orientation != 1:
                    img_fixed = ImageOps.exif_transpose(img)
                    if img_fixed.mode in ('RGBA', 'P') and ext in ('.jpg', '.jpeg'):
                        img_fixed = img_fixed.convert('RGB')
                    
                    # Save WITHOUT EXIF to ensure the browser doesn't apply any leftover rotation tags
                    img_fixed.save(temp_path, quality=100)
    except Exception as e:
        print(f"EXIF rotation fix failed: {e}")

    return year_month_dir, temp_path


@router.post("/single")
async def upload_single_image(
    file: UploadFile = File(...),
    async_process: bool = Query(False, description="Queue background AI processing"),
    db: Session = Depends(get_db),
):
    allowed_extensions = {".jpg", ".jpeg", ".png", ".tiff", ".tif", ".bmp"}
    ext = Path(file.filename).suffix.lower()
    if ext not in allowed_extensions:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type: {ext}. Allowed: {', '.join(allowed_extensions)}",
        )

    year_month_dir, temp_path = _save_upload_file(file, ext)
    file_hash = sha256_file(temp_path)
    phash = compute_phash(temp_path)

    existing = find_exact_duplicate(db, file_hash)
    if existing:
        os.remove(temp_path)
        raise HTTPException(status_code=409, detail="Duplicate image already exists in archive.")

    near = find_near_duplicate(db, phash) if phash else None
    if near:
        os.remove(temp_path)
        raise HTTPException(
            status_code=409,
            detail=f"Near-duplicate of image id={near.id} (perceptual hash match).",
        )

    final_filename = f"{file_hash[:12]}_{file.filename}"
    final_path = os.path.join(year_month_dir, final_filename)
    os.rename(temp_path, final_path)

    image = ingest_image_record(db, final_path, file_hash, file.filename)
    if phash:
        image.phash = phash
        db.commit()

    use_async = async_process or settings.USE_ASYNC_PROCESSING
    if use_async:
        try:
            task = process_image_task.delay(image.id, final_path, ext)
        except Exception as exc:
            mark_image_failed(db, image.id, str(exc))
            raise HTTPException(
                status_code=503,
                detail="Background processing unavailable. Start Redis and Celery worker.",
            ) from exc
        return {
            "status": "queued",
            "task_id": task.id,
            "image_id": image.id,
            "message": "Image saved; AI processing queued",
        }

    try:
        face_payload = process_faces_for_image(db, image, final_path, ext)
        return finalize_image_processing(db, image, face_payload)
    except RuntimeError as exc:
        mark_image_failed(db, image.id, str(exc))
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/batch")
async def upload_batch(
    files: List[UploadFile] = File(...),
    async_process: bool = Query(False),
    db: Session = Depends(get_db),
):
    results = []
    for file in files:
        try:
            result = await upload_single_image(
                file=file, async_process=async_process, db=db
            )
            results.append({"filename": file.filename, "status": "success", "data": result})
        except HTTPException as e:
            results.append({"filename": file.filename, "status": "error", "detail": e.detail})
        except Exception as e:
            results.append({"filename": file.filename, "status": "error", "detail": str(e)})

    success_count = sum(1 for r in results if r["status"] == "success")
    return {
        "total": len(files),
        "success": success_count,
        "failed": len(files) - success_count,
        "results": results,
    }
