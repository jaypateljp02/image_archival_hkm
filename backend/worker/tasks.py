"""Background AI processing tasks (Celery)."""
from worker.celery_app import celery_app
from core.database import SessionLocal
from models.domain import Image
from services.image_processor import (
    process_faces_for_image,
    finalize_image_processing,
    mark_image_failed,
)


@celery_app.task(bind=True, name="worker.tasks.process_image")
def process_image_task(self, image_id: int, image_path: str, ext: str):
    db = SessionLocal()
    try:
        image = db.query(Image).filter(Image.id == image_id).first()
        if not image:
            return {"status": "error", "detail": "Image not found"}

        face_payload = process_faces_for_image(db, image, image_path, ext)
        result = finalize_image_processing(db, image, face_payload)
        return {"status": "success", **result}
    except Exception as exc:
        mark_image_failed(db, image_id, str(exc))
        raise self.retry(exc=exc, countdown=10, max_retries=2)
    finally:
        db.close()
