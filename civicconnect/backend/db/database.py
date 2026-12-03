"""
CivicConnect - Database Configuration
SQLite database setup for the civic issue reporting system.
"""

import os
from pathlib import Path

from sqlalchemy import create_engine, func, inspect, text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

# Database URL - anchored to project root so backend works from any working directory
_DEFAULT_DB_PATH = (Path(__file__).resolve().parents[3] / "civicconnect.db").resolve()
DATABASE_URL = (
    os.environ.get("DATABASE_URL", "").strip()
    or f"sqlite:///{_DEFAULT_DB_PATH.as_posix()}"
)

# Create engine
engine = create_engine(
    DATABASE_URL, 
    connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
)

# Create session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Base class for models
Base = declarative_base()


def get_db():
    """
    Dependency to get database session.
    Yields a session and ensures it's closed after use.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """
    Initialize the database by creating all tables.
    Called when the application starts.
    """
    from . import models
    from ..utils.departments import ensure_department_catalog
    from ..utils.generators import update_issue_priority
    # Create all tables
    models.Base.metadata.create_all(bind=engine)
    issue_columns = {
        column["name"] for column in inspect(engine).get_columns("issues")
    }
    new_issue_columns = {
        "creator_role": "VARCHAR(20) NOT NULL DEFAULT 'citizen'",
        "image_validation_status": "VARCHAR(80)",
        "image_authenticity_status": "VARCHAR(20)",
        "image_duplicate_type": "VARCHAR(20)",
        "image_sha256": "VARCHAR(64)",
        "image_phash": "VARCHAR(16)",
        "image_id": "VARCHAR(32)",
        "image_visual_signature": "TEXT",
    }
    fingerprint_columns = {
        column["name"]
        for column in inspect(engine).get_columns("image_fingerprints")
    }
    with engine.begin() as connection:
        for column_name, column_definition in new_issue_columns.items():
            if column_name not in issue_columns:
                connection.execute(
                    text(
                        f"ALTER TABLE issues ADD COLUMN {column_name} "
                        f"{column_definition}"
                    )
                )
        if "creator_role" not in issue_columns:
            connection.execute(
                text(
                    "UPDATE issues SET creator_role = COALESCE("
                    "(SELECT role FROM users WHERE users.id = issues.creator_id), "
                    "'citizen')"
                )
            )
        if "authenticity_status" not in fingerprint_columns:
            connection.execute(
                text(
                    "ALTER TABLE image_fingerprints ADD COLUMN "
                    "authenticity_status VARCHAR(20) NOT NULL DEFAULT 'unknown'"
                )
            )
        if "visual_signature" not in fingerprint_columns:
            connection.execute(
                text("ALTER TABLE image_fingerprints ADD COLUMN visual_signature TEXT")
            )
        connection.execute(
            text("CREATE INDEX IF NOT EXISTS ix_issues_image_id ON issues (image_id)")
        )
        connection.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_issues_image_id "
                "ON issues (image_id)"
            )
        )

    db = SessionLocal()
    try:
        ensure_department_catalog(db)
        support_counts = dict(
            db.query(
                models.IssueSupport.issue_id,
                func.count(models.IssueSupport.id),
            )
            .group_by(models.IssueSupport.issue_id)
            .all()
        )
        for issue in db.query(models.Issue).all():
            actual_support_count = support_counts.get(issue.id, 0)
            if issue.support_count != actual_support_count:
                update_issue_priority(issue, actual_support_count)
        db.commit()
    finally:
        db.close()
    print("Database initialized successfully.")
