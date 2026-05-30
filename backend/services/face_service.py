"""
Face detection and 512-d embeddings — InsightFace only (buffalo_l).

Models auto-download when FaceAnalysis prepares; root is PROJECT_ROOT/models.
"""
import os
from typing import List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image

from core.config import settings

MODELS_DIR = settings.MODELS_DIR


class InsightFaceOnlyService:
    """InsightFace FaceAnalysis — detection + ArcFace-class embeddings."""

    def __init__(self):
        self._app = None
        self._error: Optional[str] = None

    def _ensure_ready(self):
        if self._app is not None:
            return
        if self._error:
            raise RuntimeError(self._error)

        try:
            from insightface.app import FaceAnalysis
        except ImportError as exc:
            self._error = (
                "InsightFace is not installed. Run from project root:\n"
                "  backend\\venv\\Scripts\\python.exe scripts\\install_insightface.py\n"
                "Or: pip install insightface onnxruntime (needs MSVC Build Tools on Windows "
                "unless you use the script's pre-built wheel)."
            )
            raise RuntimeError(self._error) from exc

        try:
            providers = (
                ["CUDAExecutionProvider", "CPUExecutionProvider"]
                if settings.USE_GPU
                else ["CPUExecutionProvider"]
            )
            os.makedirs(MODELS_DIR, exist_ok=True)
            self._app = FaceAnalysis(
                name=settings.INSIGHTFACE_MODEL,
                root=MODELS_DIR,
                providers=providers,
            )
            ctx_id = 0 if settings.USE_GPU else -1
            self._app.prepare(ctx_id=ctx_id, det_size=(640, 640))
            print(f"[InsightFace] Model '{settings.INSIGHTFACE_MODEL}' ready")
        except Exception as exc:
            self._error = f"InsightFace failed to load: {exc}"
            raise RuntimeError(self._error) from exc

    def is_ready(self) -> bool:
        try:
            self._ensure_ready()
            return True
        except RuntimeError:
            return False

    def status(self) -> dict:
        try:
            self._ensure_ready()
            return {
                "ready": True,
                "backend": "insightface",
                "model": settings.INSIGHTFACE_MODEL,
                "gpu": settings.USE_GPU,
            }
        except RuntimeError as exc:
            return {"ready": False, "error": str(exc)}

    def analyze_image(self, image_path: str) -> List[dict]:
        self._ensure_ready()
        img = cv2.imread(image_path)
        if img is None:
            return []

        results = []
        for face in self._app.get(img):
            confidence = float(face.det_score)
            if confidence < settings.MIN_FACE_CONFIDENCE:
                continue
            x1, y1, x2, y2 = face.bbox.astype(int).tolist()
            h, w = img.shape[:2]
            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(w, x2), min(h, y2)
            if x2 <= x1 or y2 <= y1 or face.normed_embedding is None:
                continue
            emb = face.normed_embedding
            emb = (emb / np.linalg.norm(emb)).astype(np.float32).tolist()
            results.append({
                "x1": int(x1),
                "y1": int(y1),
                "x2": int(x2),
                "y2": int(y2),
                "confidence": round(confidence, 4),
                "embedding": emb,
            })
        return results


def crop_face(
    image_path: str, x1: int, y1: int, x2: int, y2: int, save_path: str
) -> Optional[str]:
    img = cv2.imread(image_path)
    if img is None:
        return None
    os.makedirs(os.path.dirname(save_path) or ".", exist_ok=True)
    cv2.imwrite(save_path, img[y1:y2, x1:x2])
    return save_path


def generate_thumbnail(
    image_path: str, save_path: str, size: Tuple[int, int] = (300, 300)
) -> Optional[str]:
    try:
        img = Image.open(image_path)
        img.thumbnail(size, Image.Resampling.LANCZOS)
        os.makedirs(os.path.dirname(save_path) or ".", exist_ok=True)
        img.save(save_path, quality=85)
        return save_path
    except Exception as exc:
        print(f"[Thumbnail] Error: {exc}")
        return None


insightface_service = InsightFaceOnlyService()
