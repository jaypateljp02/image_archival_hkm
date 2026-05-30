"""
Image Management API Routes
Handles metadata updates, image listing, face details, and tag management.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional, List
import os

from core.database import get_db
from models.domain import Image, Face, Tag, image_tags

router = APIRouter()


# --- Schemas ---

class ImageMetadataUpdate(BaseModel):
    approx_year: Optional[int] = None
    event: Optional[str] = None
    place: Optional[str] = None
    description: Optional[str] = None
    notes: Optional[str] = None
    tags: Optional[List[str]] = None


class BulkMetadataUpdate(BaseModel):
    image_ids: List[int]
    event: Optional[str] = None
    place: Optional[str] = None
    approx_year: Optional[int] = None
    description: Optional[str] = None
    add_tags: Optional[List[str]] = None
    remove_tags: Optional[List[str]] = None


# --- Routes ---

@router.get("/")
def list_images(
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """List all images with pagination."""
    total = db.query(Image).count()
    offset = (page - 1) * per_page
    images = db.query(Image).order_by(Image.created_at.desc()).offset(offset).limit(per_page).all()

    results = []
    for img in images:
        faces = db.query(Face).filter(Face.image_id == img.id).all()
        face_count = len(faces)
        people_names = list(set([f.person.name for f in faces if f.person]))
        tags = [t.tag_name for t in img.tags]
        results.append({
            "id": img.id,
            "file_path": img.file_path,
            "thumbnail": img.thumbnail_path,
            "hash": img.hash,
            "approx_year": img.approx_year,
            "event": img.event,
            "place": img.place,
            "description": img.description,
            "notes": img.notes,
            "tags": tags,
            "face_count": face_count,
            "people_names": people_names,
            "upload_date": str(img.upload_date) if img.upload_date else None,
        })

    return {
        "images": results,
        "total": total,
        "page": page,
        "per_page": per_page,
        "total_pages": (total + per_page - 1) // per_page,
    }


@router.get("/{image_id}")
def get_image_detail(image_id: int, db: Session = Depends(get_db)):
    """Get full detail for a single image including all faces."""
    image = db.query(Image).filter(Image.id == image_id).first()
    if not image:
        raise HTTPException(status_code=404, detail="Image not found")

    faces = db.query(Face).filter(Face.image_id == image_id).all()
    face_list = []
    for f in faces:
        person = None
        if f.person_id:
            from models.domain import Person
            p = db.query(Person).filter(Person.id == f.person_id).first()
            person = {"id": p.id, "name": p.name} if p else None
        face_list.append({
            "face_id": f.id,
            "person": person,
            "bbox": [f.x1, f.y1, f.x2, f.y2],
            "confidence": f.confidence,
            "verified": f.verified,
            "embedding_id": f.embedding_id,
        })

    tags = [t.tag_name for t in image.tags]

    return {
        "id": image.id,
        "file_path": image.file_path,
        "thumbnail": image.thumbnail_path,
        "hash": image.hash,
        "approx_year": image.approx_year,
        "event": image.event,
        "place": image.place,
        "description": image.description,
        "notes": image.notes,
        "tags": tags,
        "faces": face_list,
        "upload_date": str(image.upload_date) if image.upload_date else None,
        "created_at": str(image.created_at) if image.created_at else None,
    }


@router.put("/{image_id}/metadata")
def update_metadata(image_id: int, data: ImageMetadataUpdate, db: Session = Depends(get_db)):
    """Update image metadata (year, event, place, description, tags)."""
    image = db.query(Image).filter(Image.id == image_id).first()
    if not image:
        raise HTTPException(status_code=404, detail="Image not found")

    if data.approx_year is not None:
        image.approx_year = data.approx_year
    if data.event is not None:
        image.event = data.event
    if data.place is not None:
        image.place = data.place
    if data.description is not None:
        image.description = data.description
    if data.notes is not None:
        image.notes = data.notes

    # Handle tags
    if data.tags is not None:
        image.tags.clear()
        for tag_name in data.tags:
            tag = db.query(Tag).filter(Tag.tag_name == tag_name).first()
            if not tag:
                tag = Tag(tag_name=tag_name)
                db.add(tag)
                db.flush()
            image.tags.append(tag)

    db.commit()
    db.refresh(image)

    return {
        "message": "Metadata updated",
        "image_id": image.id,
        "approx_year": image.approx_year,
        "event": image.event,
        "place": image.place,
        "description": image.description,
        "notes": image.notes,
        "tags": [t.tag_name for t in image.tags],
    }


@router.post("/bulk-metadata")
def bulk_update_metadata(payload: BulkMetadataUpdate, db: Session = Depends(get_db)):
    """Update metadata fields or tags for a list of images in one batch."""
    images = db.query(Image).filter(Image.id.in_(payload.image_ids)).all()
    for img in images:
        if payload.event is not None:
            img.event = payload.event
        if payload.place is not None:
            img.place = payload.place
        if payload.approx_year is not None:
            img.approx_year = payload.approx_year
        if payload.description is not None:
            img.description = payload.description

        # Manage tags
        if payload.add_tags:
            for tag_name in payload.add_tags:
                tag = db.query(Tag).filter(Tag.tag_name == tag_name).first()
                if not tag:
                    tag = Tag(tag_name=tag_name)
                    db.add(tag)
                    db.flush()
                if tag not in img.tags:
                    img.tags.append(tag)

        if payload.remove_tags:
            for tag_name in payload.remove_tags:
                tag = db.query(Tag).filter(Tag.tag_name == tag_name).first()
                if tag and tag in img.tags:
                    img.tags.remove(tag)

    db.commit()
    return {"status": "success", "updated_count": len(images)}


@router.get("/{image_id}/file")
def serve_image_file(image_id: int, db: Session = Depends(get_db)):
    """Serve the actual image file."""
    image = db.query(Image).filter(Image.id == image_id).first()
    if not image:
        raise HTTPException(status_code=404, detail="Image not found")
    if not os.path.exists(image.file_path):
        raise HTTPException(status_code=404, detail="File not found on disk")
    return FileResponse(image.file_path)


@router.get("/{image_id}/thumbnail")
def serve_thumbnail(image_id: int, db: Session = Depends(get_db)):
    """Serve the thumbnail file."""
    image = db.query(Image).filter(Image.id == image_id).first()
    if not image:
        raise HTTPException(status_code=404, detail="Image not found")
    if not image.thumbnail_path or not os.path.exists(image.thumbnail_path):
        raise HTTPException(status_code=404, detail="Thumbnail not found")
    return FileResponse(image.thumbnail_path)


@router.get("/face-crop/{face_id}")
def serve_face_crop(face_id: int, db: Session = Depends(get_db)):
    """Serve the cropped face image using the face coordinates directly, or a saved crop file!"""
    import glob
    from core.config import settings
    from services.face_service import crop_face

    face = db.query(Face).filter(Face.id == face_id).first()
    if not face:
        raise HTTPException(status_code=404, detail="Face not found")

    # Find which index (i) this face represents on the image (ordered by Face ID)
    all_image_faces = db.query(Face).filter(Face.image_id == face.image_id).order_by(Face.id).all()
    index_on_image = -1
    for idx, f in enumerate(all_image_faces):
        if f.id == face_id:
            index_on_image = idx
            break

    if index_on_image == -1:
        raise HTTPException(status_code=404, detail="Face index not found")

    # Look for face_{face.image_id}_{index_on_image}.* in face_crops directory
    pattern = os.path.join(settings.FACE_CROPS_DIR, f"face_{face.image_id}_{index_on_image}.*")
    files = glob.glob(pattern)
    if files and os.path.exists(files[0]):
        return FileResponse(files[0])

    # If not found, crop dynamically from settings.IMAGES_DIR!
    image = db.query(Image).filter(Image.id == face.image_id).first()
    if image and os.path.exists(image.file_path):
        ext = os.path.splitext(image.file_path)[1].lower() or ".jpg"
        crop_filename = f"face_{face.image_id}_{index_on_image}{ext}"
        crop_path = os.path.join(settings.FACE_CROPS_DIR, crop_filename)
        crop_face(image.file_path, face.x1, face.y1, face.x2, face.y2, crop_path)
        if os.path.exists(crop_path):
            return FileResponse(crop_path)

    raise HTTPException(status_code=404, detail="Crop file not found")


@router.post("/face/{face_id}/enhance")
def enhance_face(face_id: int, db: Session = Depends(get_db)):
    """Apply premium local AI-inspired image restoration (bilateral denoising + sharpening + super-resolution) on the face crop."""
    import cv2
    import numpy as np
    import glob
    from core.config import settings

    face = db.query(Face).filter(Face.id == face_id).first()
    if not face:
        raise HTTPException(status_code=404, detail="Face not found")

    # Find the index of the face
    all_image_faces = db.query(Face).filter(Face.image_id == face.image_id).order_by(Face.id).all()
    index_on_image = -1
    for idx, f in enumerate(all_image_faces):
        if f.id == face_id:
            index_on_image = idx
            break

    if index_on_image == -1:
        raise HTTPException(status_code=404, detail="Face index not found")

    # Look for face_{face.image_id}_{index_on_image}.* in face_crops directory
    pattern = os.path.join(settings.FACE_CROPS_DIR, f"face_{face.image_id}_{index_on_image}.*")
    files = glob.glob(pattern)
    crop_path = None
    if files and os.path.exists(files[0]):
        crop_path = files[0]
    else:
        # Generate it first
        image = db.query(Image).filter(Image.id == face.image_id).first()
        if image and os.path.exists(image.file_path):
            from services.face_service import crop_face
            ext = os.path.splitext(image.file_path)[1].lower() or ".jpg"
            crop_filename = f"face_{face.image_id}_{index_on_image}{ext}"
            crop_path = os.path.join(settings.FACE_CROPS_DIR, crop_filename)
            crop_face(image.file_path, face.x1, face.y1, face.x2, face.y2, crop_path)

    if not crop_path or not os.path.exists(crop_path):
        raise HTTPException(status_code=404, detail="Face crop file not found and cannot be created")

    # Read the face crop
    img = cv2.imread(crop_path)
    if img is None:
        raise HTTPException(status_code=500, detail="Cannot read face crop image")

    # --- PORTABLE FACIAL RESTORATION ---
    # 1. Upscale the image 2x using bicubic interpolation
    h, w = img.shape[:2]
    img_large = cv2.resize(img, (w * 2, h * 2), interpolation=cv2.INTER_CUBIC)

    # 2. Apply Bilateral Denoising (smoothens skin while preserving structural edges)
    denoised = cv2.bilateralFilter(img_large, d=9, sigmaColor=75, sigmaSpace=75)

    # 3. Apply Unsharp Masking (sharpening eyes, hair, and facial contours)
    gaussian = cv2.GaussianBlur(denoised, (0, 0), 2.0)
    sharpened = cv2.addWeighted(denoised, 1.5, gaussian, -0.5, 0)

    # Save enhanced crop back
    cv2.imwrite(crop_path, sharpened)

    return {
        "status": "success",
        "message": "Face enhanced and restored successfully",
        "face_id": face_id,
        "enhanced_path": crop_path
    }


@router.delete("/{image_id}")
def delete_image(image_id: int, db: Session = Depends(get_db)):
    """Delete an image and all associated faces/embeddings."""
    image = db.query(Image).filter(Image.id == image_id).first()
    if not image:
        raise HTTPException(status_code=404, detail="Image not found")

    # Delete embeddings from vector store and explicit DB faces
    faces = db.query(Face).filter(Face.image_id == image_id).all()
    for f in faces:
        if f.embedding_id:
            try:
                from services.vector_store import vector_store
                vector_store.delete_embedding(f.embedding_id)
            except Exception as e:
                print(f"[Delete] Warning: Could not remove embedding: {e}")
        db.delete(f)
        
    # Delete face crop files
    import glob
    from core.config import settings
    crop_pattern = os.path.join(settings.FACE_CROPS_DIR, f"face_{image_id}_*.*")
    for cp in glob.glob(crop_pattern):
        try:
            os.remove(cp)
        except Exception:
            pass

    # Clear tag relationships to avoid constraint issues
    image.tags.clear()

    # Delete main files from disk
    for path in [image.file_path, image.thumbnail_path]:
        if path and os.path.exists(path):
            try:
                os.remove(path)
            except Exception:
                pass

    # Delete from database
    db.delete(image)
    db.commit()

    return {"message": f"Image {image_id} deleted", "id": image_id}


@router.get("/stats/dashboard")
def dashboard_stats(db: Session = Depends(get_db)):
    """Get dashboard statistics."""
    from models.domain import Person
    total_images = db.query(Image).count()
    total_faces = db.query(Face).count()
    total_persons = db.query(Person).count()
    labeled_faces = db.query(Face).filter(Face.person_id.isnot(None)).count()
    unlabeled_faces = total_faces - labeled_faces
    verified_faces = db.query(Face).filter(Face.verified == True).count()
    total_tags = db.query(Tag).count()

    return {
        "total_images": total_images,
        "total_faces": total_faces,
        "total_persons": total_persons,
        "labeled_faces": labeled_faces,
        "unlabeled_faces": unlabeled_faces,
        "verified_faces": verified_faces,
        "total_tags": total_tags,
    }
