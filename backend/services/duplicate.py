"""Duplicate detection: SHA-256 (exact) and perceptual hash (near-duplicate)."""
import hashlib
from typing import Optional

import imagehash
from PIL import Image
from sqlalchemy.orm import Session

from core.config import settings
from models.domain import Image


def sha256_file(filepath: str) -> str:
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        for block in iter(lambda: f.read(4096), b""):
            h.update(block)
    return h.hexdigest()


def compute_phash(filepath: str) -> Optional[str]:
    try:
        img = Image.open(filepath)
        return str(imagehash.phash(img))
    except Exception:
        return None


def find_exact_duplicate(db: Session, file_hash: str) -> Optional[Image]:
    return db.query(Image).filter(Image.hash == file_hash).first()


def find_near_duplicate(db: Session, phash: str) -> Optional[Image]:
    if not settings.USE_PERCEPTUAL_HASH or not phash:
        return None
    candidates = db.query(Image).filter(Image.phash.isnot(None)).all()
    target = imagehash.hex_to_hash(phash)
    for img in candidates:
        try:
            candidate = imagehash.hex_to_hash(img.phash)
            if target - candidate <= settings.PHASH_HAMMING_THRESHOLD:
                return img
        except Exception:
            continue
    return None
