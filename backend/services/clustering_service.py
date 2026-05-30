"""
Auto-cluster unlabeled faces by embedding similarity.
"""
from collections import defaultdict
from typing import Dict, List

from sqlalchemy.orm import Session

from core.config import settings
from core.database import SessionLocal
from models.domain import Face, Image, Person
from services.vector_store import vector_store


def _build_clusters(face_ids: List[int], embeddings: Dict[int, list], threshold: float) -> List[List[int]]:
    parent = {fid: fid for fid in face_ids}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    id_set = set(face_ids)
    for fid, emb in embeddings.items():
        hits = vector_store.search_similar(embedding=emb, top_k=30, score_threshold=threshold)
        for hit in hits:
            other = hit.payload.get("face_id")
            if other in id_set and other != fid:
                union(fid, other)

    groups: Dict[int, List[int]] = defaultdict(list)
    for fid in face_ids:
        groups[find(fid)].append(fid)
    return [g for g in groups.values() if len(g) >= settings.CLUSTER_MIN_FACES]


def get_unlabeled_clusters(db: Session = None) -> dict:
    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True

    try:
        unlabeled_faces = (
            db.query(Face)
            .filter(Face.person_id.is_(None), Face.embedding_id.isnot(None))
            .all()
        )
        if not unlabeled_faces:
            return {"clusters": [], "total_clusters": 0}

        embeddings: Dict[int, list] = {}
        for face in unlabeled_faces:
            vec = vector_store.get_embedding(face.embedding_id)
            if vec:
                embeddings[face.id] = vec

        raw_clusters = _build_clusters(
            list(embeddings.keys()),
            embeddings,
            settings.CLUSTER_SIMILARITY_THRESHOLD,
        )

        clusters_out = []
        for idx, member_ids in enumerate(raw_clusters, start=1):
            members = []
            for fid in member_ids:
                face = db.query(Face).filter(Face.id == fid).first()
                if not face:
                    continue
                image = db.query(Image).filter(Image.id == face.image_id).first()
                members.append({
                    "face_id": face.id,
                    "image_id": face.image_id,
                    "thumbnail": image.thumbnail_path if image else None,
                    "bbox": [face.x1, face.y1, face.x2, face.y2],
                    "confidence": face.confidence,
                })
            clusters_out.append({
                "cluster_id": f"cluster_{idx}",
                "face_count": len(members),
                "suggested_name": f"Unknown Person {idx}",
                "faces": members,
            })

        return {
            "clusters": clusters_out,
            "total_clusters": len(clusters_out),
            "threshold": settings.CLUSTER_SIMILARITY_THRESHOLD,
        }
    finally:
        if close_db:
            db.close()


def assign_cluster_to_person(
    db: Session,
    face_ids: List[int],
    person_id: int,
    verified: bool = True,
) -> dict:
    person = db.query(Person).filter(Person.id == person_id).first()
    if not person:
        raise ValueError("Person not found")

    labeled = 0
    for fid in face_ids:
        face = db.query(Face).filter(Face.id == fid).first()
        if not face:
            continue
        face.person_id = person_id
        face.verified = verified
        if face.embedding_id:
            vector_store.update_person_id(face.embedding_id, person_id)
        labeled += 1
    db.commit()
    return {"person_id": person_id, "person_name": person.name, "faces_labeled": labeled}
