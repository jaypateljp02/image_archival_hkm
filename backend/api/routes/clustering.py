"""
Person clustering API — auto-group unlabeled faces.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import List
from sqlalchemy.orm import Session

from core.database import get_db
from services.clustering_service import get_unlabeled_clusters, assign_cluster_to_person

router = APIRouter()


class AssignClusterRequest(BaseModel):
    face_ids: List[int]
    person_id: int
    verified: bool = True


@router.get("/unlabeled")
def list_unlabeled_clusters(db: Session = Depends(get_db)):
    """Return suggested face clusters for unknown people."""
    return get_unlabeled_clusters(db)


@router.post("/assign")
def assign_cluster(data: AssignClusterRequest, db: Session = Depends(get_db)):
    """Label an entire cluster as one person."""
    try:
        return assign_cluster_to_person(
            db, data.face_ids, data.person_id, data.verified
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
