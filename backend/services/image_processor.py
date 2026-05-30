"""
Shared image ingest: thumbnail, face detect/embed, DB + Qdrant.
Used by sync upload routes and Celery workers.
"""
import os
from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session

from core.config import settings
from models.domain import Image, Face
from services.face_service import insightface_service as face_ai, crop_face, generate_thumbnail
from services.vector_store import vector_store


def process_faces_for_image(
    db: Session,
    image: Image,
    image_path: str,
    ext: str,
) -> dict:
    """Run InsightFace on a stored image and persist faces + vectors."""
    if not face_ai.is_ready():
        raise RuntimeError(
            "AI models not loaded. Run: python scripts/download_models.py"
        )

    detected = face_ai.analyze_image(image_path)
    face_results = []

    for i, face_data in enumerate(detected):
        x1, y1, x2, y2 = face_data["x1"], face_data["y1"], face_data["x2"], face_data["y2"]
        confidence = face_data["confidence"]
        embedding = face_data.get("embedding")

        crop_filename = f"face_{image.id}_{i}{ext}"
        crop_path = os.path.join(settings.FACE_CROPS_DIR, crop_filename)
        crop_face(image_path, x1, y1, x2, y2, crop_path)

        new_face = Face(
            image_id=image.id,
            x1=x1,
            y1=y1,
            x2=x2,
            y2=y2,
            confidence=confidence,
            verified=False,
        )
        db.add(new_face)
        db.commit()
        db.refresh(new_face)

        embedding_id = None
        auto_person_id = None
        
        if embedding:
            # --- AUTO IDENTIFICATION LOGIC ---
            # Search for very similar faces that are already labeled
            matches = vector_store.search_labeled(embedding, top_k=5, score_threshold=0.55)
            for match in matches:
                matched_person_id = match.payload.get("person_id")
                if matched_person_id:
                    auto_person_id = matched_person_id
                    new_face.person_id = auto_person_id
                    # We don't mark as 'verified' automatically, keeping it for manual review
                    # but the person name will show up in the UI.
                    db.commit()
                    break

            embedding_id = vector_store.add_embedding(
                embedding=embedding,
                face_id=new_face.id,
                image_id=image.id,
                person_id=auto_person_id,
            )
            new_face.embedding_id = embedding_id
            db.commit()

        face_results.append({
            "face_id": new_face.id,
            "bbox": [x1, y1, x2, y2],
            "confidence": confidence,
            "person_id": auto_person_id,
            "embedding_stored": embedding_id is not None,
        })

    return {
        "faces_detected": len(face_results),
        "faces": face_results,
    }


def ingest_image_record(
    db: Session,
    final_path: str,
    file_hash: str,
    original_filename: str,
) -> Image:
    """Create DB row + thumbnail for an image already on disk."""
    ext = Path(original_filename).suffix.lower() or ".jpg"
    thumb_filename = f"thumb_{file_hash[:12]}{ext}"
    thumb_path = os.path.join(settings.THUMBNAILS_DIR, thumb_filename)
    generate_thumbnail(final_path, thumb_path)

    image = Image(
        file_path=final_path,
        thumbnail_path=thumb_path,
        hash=file_hash,
        processing_status="processing",
    )
    db.add(image)
    db.commit()
    db.refresh(image)
    return image


def finalize_image_processing(db: Session, image: Image, face_payload: dict) -> dict:
    image.processing_status = "completed"
    db.commit()
    return {
        "message": "Image uploaded and processed successfully",
        "image": {
            "id": image.id,
            "file_path": image.file_path,
            "thumbnail": image.thumbnail_path,
            "hash": image.hash,
            "processing_status": image.processing_status,
        },
        **face_payload,
    }


def mark_image_failed(db: Session, image_id: int, error: str):
    image = db.query(Image).filter(Image.id == image_id).first()
    if image:
        image.processing_status = "failed"
        image.notes = (image.notes or "") + f"\n[processing error] {error}"
        db.commit()
