"""Lightweight SQLite column upgrades (no Alembic required for dev)."""
from sqlalchemy import inspect, text

from core.database import engine
from core.config import settings


def upgrade_schema():
    if not settings.DATABASE_URL.startswith("sqlite"):
        return

    with engine.connect() as conn:
        cols = {c["name"] for c in inspect(engine).get_columns("images")}
        if "processing_status" not in cols:
            conn.execute(
                text("ALTER TABLE images ADD COLUMN processing_status VARCHAR DEFAULT 'completed'")
            )
        if "phash" not in cols:
            conn.execute(text("ALTER TABLE images ADD COLUMN phash VARCHAR"))
            
        # Upgrade Persons table
        person_cols = {c["name"] for c in inspect(engine).get_columns("persons")}
        if "avatar_face_id" not in person_cols:
            conn.execute(text("ALTER TABLE persons ADD COLUMN avatar_face_id INTEGER"))

        conn.commit()


def auto_correct_database_paths():
    """
    Detects if the project root has changed since the last run,
    and automatically heals absolute paths stored in the SQLite database.
    """
    import os
    from sqlalchemy import text
    from core.database import engine
    from core.config import settings

    print("[Path Healer] Checking database paths for portability...")
    try:
        with engine.connect() as conn:
            # Query all images
            result = conn.execute(text("SELECT id, file_path, thumbnail_path FROM images")).fetchall()
            if not result:
                print("[Path Healer] No images in database yet.")
                return

            updated_count = 0
            for row in result:
                img_id, file_path, thumbnail_path = row
                needs_update = False
                new_file_path = file_path
                new_thumb_path = thumbnail_path

                # 1. Correct main file path
                if file_path:
                    file_path_norm = file_path.replace("\\", "/")
                    if "storage/images/" in file_path_norm:
                        rel_part = file_path_norm.split("storage/images/", 1)[1]
                        expected_path = os.path.join(settings.IMAGES_DIR, rel_part.replace("/", os.sep))
                        if file_path != expected_path:
                            new_file_path = expected_path
                            needs_update = True

                # 2. Correct thumbnail path
                if thumbnail_path:
                    thumb_path_norm = thumbnail_path.replace("\\", "/")
                    if "storage/thumbnails/" in thumb_path_norm:
                        rel_part = thumb_path_norm.split("storage/thumbnails/", 1)[1]
                        expected_path = os.path.join(settings.THUMBNAILS_DIR, rel_part.replace("/", os.sep))
                        if thumbnail_path != expected_path:
                            new_thumb_path = expected_path
                            needs_update = True

                if needs_update:
                    conn.execute(
                        text("UPDATE images SET file_path = :file_path, thumbnail_path = :thumb_path WHERE id = :id"),
                        {"file_path": new_file_path, "thumb_path": new_thumb_path, "id": img_id}
                    )
                    updated_count += 1

            if updated_count > 0:
                conn.commit()
                print(f"[Path Healer] Successfully updated {updated_count} image paths to match current laptop ({settings.PROJECT_ROOT}).")
            else:
                print("[Path Healer] All database paths are fully correct and match the current environment.")
    except Exception as e:
        print(f"[Path Healer] Error during path auto-correction: {e}")

