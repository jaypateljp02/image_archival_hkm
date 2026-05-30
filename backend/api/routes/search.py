"""
Search API Routes
Supports person search, metadata search, multi-person search, and combined queries.
"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_
from typing import Optional, List

from core.database import get_db
from models.domain import Image, Person, Face, Tag, image_tags

router = APIRouter()


@router.get("/similar-face")
def search_similar_face(
    face_id: int = Query(..., description="Face ID to find similar unlabeled faces"),
    top_k: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """Vector search: find faces similar to a given face (same-person discovery)."""
    from models.domain import Face
    from services.vector_store import vector_store

    face = db.query(Face).filter(Face.id == face_id).first()
    if not face or not face.embedding_id:
        return {"face_id": face_id, "matches": [], "total": 0}

    embedding = vector_store.get_embedding(face.embedding_id)
    if not embedding:
        return {"face_id": face_id, "matches": [], "total": 0}

    similar = vector_store.search_similar(embedding=embedding, top_k=top_k, score_threshold=0.55)
    matches = []
    for hit in similar:
        fid = hit.payload.get("face_id")
        if fid == face_id:
            continue
        match_face = db.query(Face).filter(Face.id == fid).first()
        if not match_face:
            continue
        person = None
        if match_face.person_id:
            p = db.query(Person).filter(Person.id == match_face.person_id).first()
            person = {"id": p.id, "name": p.name} if p else None
        matches.append({
            "face_id": fid,
            "image_id": hit.payload.get("image_id"),
            "similarity": round(hit.score, 4),
            "person": person,
            "bbox": [match_face.x1, match_face.y1, match_face.x2, match_face.y2],
        })

    return {"face_id": face_id, "matches": matches, "total": len(matches)}


@router.get("/person")
def search_by_person(
    name: str = Query(..., description="Person name to search"),
    db: Session = Depends(get_db),
):
    """Find all images containing a specific person."""
    persons = db.query(Person).filter(Person.name.ilike(f"%{name}%")).all()
    if not persons:
        return {"query": name, "images": [], "total": 0}

    person_ids = [p.id for p in persons]
    faces = db.query(Face).filter(Face.person_id.in_(person_ids)).all()
    image_ids = list(set(f.image_id for f in faces))

    images = db.query(Image).filter(Image.id.in_(image_ids)).all()
    results = _format_images(images, db)

    return {
        "query": name,
        "matched_persons": [{"id": p.id, "name": p.name} for p in persons],
        "images": results,
        "total": len(results),
    }


@router.get("/multi-person")
def search_multi_person(
    names: str = Query(..., description="Comma-separated person names (e.g. 'Rahul,Amit')"),
    db: Session = Depends(get_db),
):
    """Find images where multiple people appear together."""
    name_list = [n.strip() for n in names.split(",") if n.strip()]
    if not name_list:
        return {"query": names, "images": [], "total": 0}

    # Find person IDs for each name
    person_groups = []
    for name in name_list:
        persons = db.query(Person).filter(Person.name.ilike(f"%{name}%")).all()
        if persons:
            person_groups.append([p.id for p in persons])
        else:
            return {"query": names, "images": [], "total": 0, "message": f"Person '{name}' not found"}

    # Find images containing ALL requested persons
    # Start with images containing the first person
    image_sets = []
    for pids in person_groups:
        faces = db.query(Face).filter(Face.person_id.in_(pids)).all()
        img_ids = set(f.image_id for f in faces)
        image_sets.append(img_ids)

    # Intersection — images that contain ALL persons
    common_images = image_sets[0]
    for s in image_sets[1:]:
        common_images = common_images.intersection(s)

    images = db.query(Image).filter(Image.id.in_(list(common_images))).all()
    results = _format_images(images, db)

    return {
        "query": names,
        "images": results,
        "total": len(results),
    }


@router.get("/metadata")
def search_by_metadata(
    place: Optional[str] = None,
    event: Optional[str] = None,
    year: Optional[int] = None,
    year_from: Optional[int] = None,
    year_to: Optional[int] = None,
    description: Optional[str] = None,
    tag: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """Search images by metadata fields."""
    query = db.query(Image)

    if place:
        query = query.filter(Image.place.ilike(f"%{place}%"))
    if event:
        query = query.filter(Image.event.ilike(f"%{event}%"))
    if year:
        query = query.filter(Image.approx_year == year)
    if year_from:
        query = query.filter(Image.approx_year >= year_from)
    if year_to:
        query = query.filter(Image.approx_year <= year_to)
    if description:
        query = query.filter(Image.description.ilike(f"%{description}%"))
    if tag:
        query = query.join(image_tags).join(Tag).filter(Tag.tag_name.ilike(f"%{tag}%"))

    images = query.all()
    results = _format_images(images, db)

    return {"images": results, "total": len(results)}


@router.get("/combined")
def combined_search(
    q: str = Query(..., description="Free text query like 'Rahul wedding Pune 1980'"),
    db: Session = Depends(get_db),
):
    """
    Smart combined search. Parses a free-text query and searches across
    person names, places, events, descriptions, tags, and years.
    """
    tokens = q.strip().split()
    if not tokens:
        return {"query": q, "images": [], "total": 0}

    # Separate year tokens from text tokens
    year_tokens = []
    text_tokens = []
    for t in tokens:
        if t.isdigit() and 1800 <= int(t) <= 2100:
            year_tokens.append(int(t))
        else:
            text_tokens.append(t)

    # Search across all text fields
    image_scores = {}  # image_id -> relevance score

    # 1. Person name matches
    for token in text_tokens:
        persons = db.query(Person).filter(Person.name.ilike(f"%{token}%")).all()
        for p in persons:
            faces = db.query(Face).filter(Face.person_id == p.id).all()
            for f in faces:
                image_scores[f.image_id] = image_scores.get(f.image_id, 0) + 3  # High weight

    # 2. Metadata matches
    for token in text_tokens:
        # Place
        imgs = db.query(Image).filter(Image.place.ilike(f"%{token}%")).all()
        for img in imgs:
            image_scores[img.id] = image_scores.get(img.id, 0) + 2

        # Event
        imgs = db.query(Image).filter(Image.event.ilike(f"%{token}%")).all()
        for img in imgs:
            image_scores[img.id] = image_scores.get(img.id, 0) + 2

        # Description
        imgs = db.query(Image).filter(Image.description.ilike(f"%{token}%")).all()
        for img in imgs:
            image_scores[img.id] = image_scores.get(img.id, 0) + 1

        # Tags
        tags = db.query(Tag).filter(Tag.tag_name.ilike(f"%{token}%")).all()
        for tg in tags:
            for img in tg.images:
                image_scores[img.id] = image_scores.get(img.id, 0) + 1

    # 3. Year matches
    for year in year_tokens:
        imgs = db.query(Image).filter(Image.approx_year == year).all()
        for img in imgs:
            image_scores[img.id] = image_scores.get(img.id, 0) + 2

    # Sort by relevance score
    sorted_ids = sorted(image_scores.keys(), key=lambda x: image_scores[x], reverse=True)

    images = db.query(Image).filter(Image.id.in_(sorted_ids)).all()
    # Re-sort by score
    image_map = {img.id: img for img in images}
    sorted_images = [image_map[iid] for iid in sorted_ids if iid in image_map]

    results = _format_images(sorted_images, db)

    return {
        "query": q,
        "images": results,
        "total": len(results),
    }


def _format_images(images: list, db: Session) -> list:
    """Helper to format image results with face and tag info."""
    results = []
    for img in images:
        faces = db.query(Face).filter(Face.image_id == img.id).all()
        face_list = []
        for f in faces:
            person = None
            if f.person_id:
                p = db.query(Person).filter(Person.id == f.person_id).first()
                person = {"id": p.id, "name": p.name} if p else None
            face_list.append({
                "face_id": f.id,
                "person": person,
                "bbox": [f.x1, f.y1, f.x2, f.y2],
                "confidence": f.confidence,
                "verified": f.verified,
            })

        tags = [t.tag_name for t in img.tags]

        results.append({
            "id": img.id,
            "file_path": img.file_path,
            "thumbnail": img.thumbnail_path,
            "approx_year": img.approx_year,
            "event": img.event,
            "place": img.place,
            "description": img.description,
            "tags": tags,
            "faces": face_list,
            "upload_date": str(img.upload_date) if img.upload_date else None,
        })
    return results
