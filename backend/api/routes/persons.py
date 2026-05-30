"""
Person API Routes
Handles person creation, labeling faces, and auto-suggestions.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional, List

from core.database import get_db
from models.domain import Person, Face, Image
from services.vector_store import vector_store

router = APIRouter()


# --- Pydantic Schemas ---

class PersonCreate(BaseModel):
    name: str
    birth_year: Optional[int] = None
    notes: Optional[str] = None

class PersonUpdate(BaseModel):
    name: Optional[str] = None
    birth_year: Optional[int] = None
    notes: Optional[str] = None
    avatar_face_id: Optional[int] = None

class LabelFaceRequest(BaseModel):
    face_id: int
    person_id: int


# --- Routes ---

@router.get("/")
def list_persons(db: Session = Depends(get_db)):
    persons = db.query(Person).order_by(Person.name).all()
    results = []
    for p in persons:
        face_count = db.query(Face).filter(Face.person_id == p.id).count()
        avatar_face_id = p.avatar_face_id
        if avatar_face_id:
            valid_face = db.query(Face).filter(Face.id == avatar_face_id, Face.person_id == p.id).first()
            if not valid_face:
                avatar_face_id = None
        if not avatar_face_id:
            first_face = db.query(Face).filter(Face.person_id == p.id).first()
            avatar_face_id = first_face.id if first_face else None
            
        results.append({
            "id": p.id,
            "name": p.name,
            "birth_year": p.birth_year,
            "notes": p.notes,
            "face_count": face_count,
            "avatar_face_id": avatar_face_id,
            "created_at": str(p.created_at),
        })
    return {"persons": results, "total": len(results)}


@router.post("/")
def create_person(data: PersonCreate, db: Session = Depends(get_db)):
    """Create a new person entry."""
    person = Person(
        name=data.name,
        birth_year=data.birth_year,
        notes=data.notes,
    )
    db.add(person)
    db.commit()
    db.refresh(person)
    return {"message": "Person created", "person": {
        "id": person.id,
        "name": person.name,
        "birth_year": person.birth_year,
    }}


@router.put("/{person_id}")
def update_person(person_id: int, data: PersonUpdate, db: Session = Depends(get_db)):
    """Update person details."""
    person = db.query(Person).filter(Person.id == person_id).first()
    if not person:
        raise HTTPException(status_code=404, detail="Person not found")

    if data.name is not None:
        person.name = data.name
    if data.birth_year is not None:
        person.birth_year = data.birth_year
    if data.notes is not None:
        person.notes = data.notes
    if data.avatar_face_id is not None:
        person.avatar_face_id = data.avatar_face_id

    db.commit()
    db.refresh(person)
    return {"message": "Person updated", "person": {
        "id": person.id,
        "name": person.name,
        "birth_year": person.birth_year,
        "notes": person.notes,
        "avatar_face_id": person.avatar_face_id,
    }}


@router.post("/label")
def label_face(data: LabelFaceRequest, db: Session = Depends(get_db)):
    """Assign a person to a detected face (manual labeling) with auto-propagation."""
    face = db.query(Face).filter(Face.id == data.face_id).first()
    if not face:
        raise HTTPException(status_code=404, detail="Face not found")

    person = db.query(Person).filter(Person.id == data.person_id).first()
    if not person:
        raise HTTPException(status_code=404, detail="Person not found")

    face.person_id = data.person_id
    face.verified = True
    db.commit()

    # Update vector store payload
    if face.embedding_id:
        try:
            vector_store.update_person_id(face.embedding_id, data.person_id)
        except Exception as e:
            print(f"[Label] Warning: Could not update vector store: {e}")

    # --- AUTOMATIC LABEL PROPAGATION (LABEL AUTOMATION) ---
    # Automatically find extremely high-confidence unlabeled faces (similarity >= 0.75)
    # in past images and auto-label them as this same person.
    propagated_count = 0
    if face.embedding_id:
        try:
            embedding = vector_store.get_embedding(face.embedding_id)
            if embedding:
                # Search for similar faces with a high threshold to avoid misidentification
                matches = vector_store.search_similar(embedding, top_k=100, score_threshold=0.75)
                for match in matches:
                    matched_face_id = match.payload.get("face_id")
                    if matched_face_id and matched_face_id != face.id:
                        other_face = db.query(Face).filter(Face.id == matched_face_id).first()
                        if other_face and other_face.person_id is None:
                            other_face.person_id = data.person_id
                            other_face.verified = False  # Mark as auto-assigned, keeping it for quick review
                            db.commit()
                            if other_face.embedding_id:
                                vector_store.update_person_id(other_face.embedding_id, data.person_id)
                            propagated_count += 1
        except Exception as e:
            print(f"[Label Propagation] Error: {e}")

    message = f"Face #{data.face_id} labeled as '{person.name}'"
    if propagated_count > 0:
        message += f" and automatically labeled {propagated_count} matching faces in other images!"

    return {
        "message": message,
        "face_id": data.face_id,
        "person_id": data.person_id,
        "person_name": person.name,
        "propagated_count": propagated_count,
    }


@router.get("/{person_id}/suggestions")
def get_suggestions(person_id: int, top_k: int = 20, db: Session = Depends(get_db)):
    """
    Auto-suggest: After labeling one face, find all similar unlabeled faces.
    This is the core intelligence feature.
    """
    person = db.query(Person).filter(Person.id == person_id).first()
    if not person:
        raise HTTPException(status_code=404, detail="Person not found")

    # Get all verified faces for this person
    verified_faces = db.query(Face).filter(
        Face.person_id == person_id,
        Face.verified == True,
        Face.embedding_id.isnot(None),
    ).all()

    if not verified_faces:
        return {"message": "No verified faces with embeddings found for this person", "suggestions": []}

    # Search for similar faces using the first verified face's embedding
    # In production, you'd average multiple embeddings for better accuracy
    all_suggestions = []
    seen_face_ids = set()

    for vf in verified_faces:
        try:
            embedding = vector_store.get_embedding(vf.embedding_id)
            if not embedding:
                continue
            
            # Search for similar unlabeled faces
            similar = vector_store.search_similar(
                embedding=embedding,
                top_k=top_k,
                score_threshold=0.6,
            )
            
            for match in similar:
                face_id = match.payload.get("face_id")
                if face_id and face_id not in seen_face_ids:
                    # Check if this face is already labeled
                    face = db.query(Face).filter(Face.id == face_id).first()
                    if face and face.person_id is None:
                        seen_face_ids.add(face_id)
                        all_suggestions.append({
                            "face_id": face_id,
                            "image_id": match.payload.get("image_id"),
                            "similarity": round(match.score, 4),
                            "bbox": [face.x1, face.y1, face.x2, face.y2],
                        })
        except Exception as e:
            print(f"[Suggestions] Error: {e}")
            continue

    # Sort by similarity (highest first)
    all_suggestions.sort(key=lambda x: x["similarity"], reverse=True)

    return {
        "person_id": person_id,
        "person_name": person.name,
        "suggestions": all_suggestions[:top_k],
        "total": len(all_suggestions),
    }


@router.get("/{person_id}/faces")
def get_person_faces(person_id: int, db: Session = Depends(get_db)):
    """Get all faces assigned to a person."""
    person = db.query(Person).filter(Person.id == person_id).first()
    if not person:
        raise HTTPException(status_code=404, detail="Person not found")

    faces = db.query(Face).filter(Face.person_id == person_id).all()
    results = []
    for f in faces:
        image = db.query(Image).filter(Image.id == f.image_id).first()
        results.append({
            "face_id": f.id,
            "image_id": f.image_id,
            "image_path": image.file_path if image else None,
            "thumbnail": image.thumbnail_path if image else None,
            "bbox": [f.x1, f.y1, f.x2, f.y2],
            "confidence": f.confidence,
            "verified": f.verified,
        })

    return {
        "person": {"id": person.id, "name": person.name},
        "faces": results,
        "total": len(results),
    }


@router.get("/graph")
def get_relationship_graph(db: Session = Depends(get_db)):
    """Retrieve co-occurrence network data of labeled persons in the archive."""
    from sqlalchemy import text

    # Retrieve all persons
    persons = db.query(Person).all()

    # Count verified faces for sizing nodes
    nodes = []
    for p in persons:
        face_count = db.query(Face).filter(Face.person_id == p.id).count()
        nodes.append({
            "id": p.id,
            "name": p.name,
            "val": max(face_count, 1)  # Node size scale
        })

    # Calculate edges based on appearing in same image
    query = text("""
        SELECT f1.person_id, f2.person_id, COUNT(*) as weight
        FROM faces f1
        JOIN faces f2 ON f1.image_id = f2.image_id
        WHERE f1.person_id < f2.person_id 
          AND f1.person_id IS NOT NULL 
          AND f2.person_id IS NOT NULL
        GROUP BY f1.person_id, f2.person_id
    """)

    results = db.execute(query).fetchall()
    links = []
    for r in results:
        links.append({
            "source": r[0],
            "target": r[1],
            "weight": r[2]
        })

    return {"nodes": nodes, "links": links}


@router.delete("/{person_id}")
def delete_person(person_id: int, db: Session = Depends(get_db)):
    """Delete a person and unlabel all their associated faces."""
    person = db.query(Person).filter(Person.id == person_id).first()
    if not person:
        raise HTTPException(status_code=404, detail="Person not found")

    # Unlabel all faces assigned to this person
    faces = db.query(Face).filter(Face.person_id == person_id).all()
    for face in faces:
        face.person_id = None
        face.verified = False
        if face.embedding_id:
            try:
                vector_store.update_person_id(face.embedding_id, None)
            except Exception as e:
                print(f"[Delete Person] Warning: Could not update vector store: {e}")

    db.delete(person)
    db.commit()
    return {"message": f"Person '{person.name}' successfully deleted"}
