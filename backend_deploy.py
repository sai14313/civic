import importlib
import os
import sys
from pathlib import Path

from sqlalchemy import create_engine


PROJECT_ROOT = Path(__file__).resolve().parent
BACKEND_SOURCE = PROJECT_ROOT / "civicconnect"
if not (BACKEND_SOURCE / "backend" / "main.py").is_file():
    raise RuntimeError("CivicConnect FastAPI source was not found.")
sys.path.insert(0, str(BACKEND_SOURCE))

database = importlib.import_module("backend.db.database")
auth = importlib.import_module("backend.routers.auth")


def _configure_database() -> None:
    database_url = os.environ.get("DATABASE_URL", "").strip()
    if not database_url:
        raise RuntimeError("DATABASE_URL must be configured for deployment.")

    if database_url.startswith("postgres://"):
        database_url = "postgresql+psycopg://" + database_url[len("postgres://"):]
    elif database_url.startswith("postgresql://"):
        database_url = "postgresql+psycopg://" + database_url[len("postgresql://"):]

    connect_args = (
        {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    )
    new_engine = create_engine(
        database_url,
        connect_args=connect_args,
        pool_pre_ping=True,
    )
    database.engine.dispose()
    database.DATABASE_URL = database_url
    database.engine = new_engine
    database.SessionLocal.configure(bind=new_engine)


def _configure_jwt_secret() -> None:
    secret = os.environ.get("CIVICCONNECT_JWT_SECRET", "")
    if len(secret.encode("utf-8")) < 32:
        raise RuntimeError(
            "CIVICCONNECT_JWT_SECRET must contain at least 32 bytes."
        )
    auth.SECRET_KEY = secret


def _configure_persistent_uploads() -> None:
    configured_dir = os.environ.get("CIVICCONNECT_UPLOADS_DIR", "").strip()
    if not configured_dir:
        raise RuntimeError(
            "CIVICCONNECT_UPLOADS_DIR must point to persistent upload storage."
        )

    persistent_dir = Path(configured_dir).expanduser().resolve()
    persistent_dir.mkdir(parents=True, exist_ok=True)
    source_upload_dir = PROJECT_ROOT / "uploads"

    if source_upload_dir.resolve() == persistent_dir:
        source_upload_dir.mkdir(parents=True, exist_ok=True)
        return

    if source_upload_dir.is_symlink():
        if source_upload_dir.resolve() != persistent_dir:
            raise RuntimeError(
                "The uploads symlink does not match CIVICCONNECT_UPLOADS_DIR."
            )
        return

    if source_upload_dir.exists():
        if not source_upload_dir.is_dir() or any(source_upload_dir.iterdir()):
            raise RuntimeError(
                "The existing uploads directory is not empty; move its files to "
                "persistent storage before deployment."
            )
        source_upload_dir.rmdir()

    source_upload_dir.symlink_to(persistent_dir, target_is_directory=True)


_configure_jwt_secret()
_configure_database()
_configure_persistent_uploads()

app = importlib.import_module("backend.main").app
