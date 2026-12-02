"""
CivicConnect - SQLAlchemy Models
Defines all database tables and their relationships.

This file contains the ORM models for the database schema.
"""

from sqlalchemy import Boolean, Column, Float, ForeignKey, Index, Integer, String, Text, DateTime, UniqueConstraint
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
from .database import Base


def utc_now():
    return datetime.now(timezone.utc)


# User roles enumeration
class UserRole(str):
    """Roles available in the system."""
    CITIZEN = "citizen"
    ADMIN = "admin"


# User Model
class User(Base):
    """User model for authentication and authorization."""
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    email = Column(String(100), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    phone = Column(String(20), nullable=True)
    address = Column(String(200), nullable=True)
    role = Column(String(20), nullable=False, default=UserRole.CITIZEN)
    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    # Relationships
    complaints = relationship("Issue", foreign_keys="Issue.creator_id", back_populates="creator")
    support_votes = relationship("IssueSupport", foreign_keys="IssueSupport.user_id", back_populates="user")
    feedback = relationship("CitizenFeedback", foreign_keys="CitizenFeedback.user_id", back_populates="user")
    notifications = relationship("Notification", foreign_keys="Notification.user_id", back_populates="user")
    assigned_issues = relationship(
        "Issue", foreign_keys="Issue.assigned_admin", back_populates="admin"
    )

    def __repr__(self):
        return f"<User(id={self.id}, email={self.email}, role={self.role})>"


# Department Model
class Department(Base):
    """Department model for government departments."""
    __tablename__ = "departments"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50), unique=True, nullable=False)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utc_now)

    # Relationships
    issues = relationship("Issue", back_populates="department")
    notifications = relationship("Notification", foreign_keys="Notification.department_id", back_populates="department")

    def __repr__(self):
        return f"<Department(id={self.id}, name={self.name})>"

# Issue Model - Stores civic issue reports
class Issue(Base):
    """Issue model for civic complaint reports."""
    __tablename__ = "issues"

    id = Column(Integer, primary_key=True, index=True)
    complaint_id = Column(String(20), unique=True, index=True, nullable=False)
    creator_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    category = Column(String(50), nullable=False)
    title = Column(String(150), nullable=False)
    description = Column(Text, nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    location_name = Column(String(100), nullable=True)
    address = Column(String(200), nullable=True)
    priority_score = Column(Float, nullable=False, default=0)
    priority_level = Column(String(20), nullable=False, default="Low")
    severity = Column(String(20), nullable=False, default="Medium")
    current_status = Column(String(20), nullable=False, default="Reported")
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=True)
    assigned_admin = Column(Integer, ForeignKey("users.id"), nullable=True)
    photo_path = Column(String(255), nullable=True)
    image_id = Column(String(32), nullable=True, unique=True, index=True)
    creator_role = Column(String(20), nullable=False, default=UserRole.CITIZEN)
    image_validation_status = Column(String(80), nullable=True)
    image_authenticity_status = Column(String(20), nullable=True)
    image_duplicate_type = Column(String(20), nullable=True)
    image_sha256 = Column(String(64), nullable=True)
    image_phash = Column(String(16), nullable=True)
    image_visual_signature = Column(Text, nullable=True)
    ai_suggestion = Column(String(50), nullable=True)
    ai_confidence = Column(String(10), nullable=True)
    duplicate_flag = Column(Boolean, default=False)
    duplicate_of = Column(Integer, ForeignKey("issues.id"), nullable=True)
    support_count = Column(Integer, default=0)
    views_count = Column(Integer, default=0)
    reported_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    # Relationships
    creator = relationship("User", foreign_keys=[creator_id], back_populates="complaints")
    department = relationship("Department", back_populates="issues")
    admin = relationship(
        "User", foreign_keys=[assigned_admin], back_populates="assigned_issues"
    )
    supports = relationship("IssueSupport", back_populates="issue", cascade="all, delete-orphan")
    updates = relationship("IssueUpdate", back_populates="issue", cascade="all, delete-orphan")
    feedback = relationship("CitizenFeedback", back_populates="issue", cascade="all, delete-orphan")
    duplicates = relationship(
        "Issue", foreign_keys=[duplicate_of], back_populates="original_issue"
    )
    original_issue = relationship(
        "Issue",
        foreign_keys=[duplicate_of],
        remote_side=[id],
        back_populates="duplicates",
    )

    def __repr__(self):
        return f"<Issue(id={self.id}, complaint_id={self.complaint_id}, title={self.title})>"


class ImageFingerprint(Base):
    """Fingerprint of a validated image upload for exact and perceptual duplicate checks."""

    __tablename__ = "image_fingerprints"

    id = Column(Integer, primary_key=True, index=True)
    sha256 = Column(String(64), unique=True, index=True, nullable=False)
    phash = Column(String(16), index=True, nullable=False)
    photo_path = Column(String(255), nullable=False)
    uploaded_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    validation_status = Column(String(80), nullable=False)
    authenticity_status = Column(String(20), nullable=False, default="unknown")
    duplicate_type = Column(String(20), nullable=True)
    duplicate_of_sha256 = Column(String(64), nullable=True)
    visual_signature = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)


class ImageVerification(Base):
    """Audit record for one image upload and its server-side verification."""

    __tablename__ = "image_verifications"

    id = Column(Integer, primary_key=True, index=True)
    image_id = Column(String(32), unique=True, index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    report_id = Column(Integer, ForeignKey("issues.id"), index=True, nullable=True)
    sha256 = Column(String(64), index=True, nullable=False)
    phash = Column(String(16), index=True, nullable=True)
    photo_path = Column(String(255), nullable=True)
    file_type = Column(String(16), nullable=True)
    file_size = Column(Integer, nullable=False)
    width = Column(Integer, nullable=True)
    height = Column(Integer, nullable=True)
    verification_status = Column(String(20), nullable=False)
    duplicate_status = Column(String(20), nullable=False)
    duplicate_of_sha256 = Column(String(64), nullable=True)
    similarity_score = Column(Float, nullable=True)
    quality_status = Column(String(20), nullable=False)
    quality_details = Column(String(255), nullable=True)
    metadata_software = Column(String(255), nullable=True)
    metadata_make = Column(String(100), nullable=True)
    metadata_model = Column(String(100), nullable=True)
    metadata_datetime = Column(String(64), nullable=True)
    metadata_editing_flag = Column(Boolean, nullable=False, default=False)
    screenshot_status = Column(String(20), nullable=False)
    ai_detection_result = Column(String(40), nullable=False, default="unavailable")
    manipulation_result = Column(String(40), nullable=False, default="unavailable")
    relevance_result = Column(String(40), nullable=False, default="unavailable")
    verification_score = Column(Float, nullable=False, default=0)
    verification_result = Column(Text, nullable=False)
    repeated_duplicate_count = Column(Integer, nullable=False, default=0)
    suspicious_activity = Column(Boolean, nullable=False, default=False)
    location_latitude = Column(Float, nullable=True)
    location_longitude = Column(Float, nullable=True)
    location_name = Column(String(100), nullable=True)
    location_selected_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    verification_timestamp = Column(DateTime, nullable=False, default=utc_now)

    __table_args__ = (
        Index("ix_image_verifications_user_duplicate", "user_id", "duplicate_status"),
    )


# Issue Support Model - Stores user upvoting for issues
class IssueSupport(Base):
    """Issue support model for crowd voting/upvoting."""
    __tablename__ = "issue_support"

    id = Column(Integer, primary_key=True, index=True)
    issue_id = Column(Integer, ForeignKey("issues.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=utc_now)

    # Relationships
    issue = relationship("Issue", back_populates="supports")
    user = relationship("User", back_populates="support_votes")

    # Ensure a user can only upvote an issue once
    __table_args__ = (
        UniqueConstraint("issue_id", "user_id", name="unique_user_issue_support"),
    )

    def __repr__(self):
        return f"<IssueSupport(user_id={self.user_id}, issue_id={self.issue_id})>"


# Issue Update Model - Stores status update history for issues
class IssueUpdate(Base):
    """Issue update model for tracking status changes."""
    __tablename__ = "issue_updates"

    id = Column(Integer, primary_key=True, index=True)
    issue_id = Column(Integer, ForeignKey("issues.id"), nullable=False)
    admin_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    old_status = Column(String(20), nullable=False)
    new_status = Column(String(20), nullable=False)
    note = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utc_now)

    # Relationships
    issue = relationship("Issue", back_populates="updates")
    admin = relationship("User")

    def __repr__(self):
        return f"<IssueUpdate(issue_id={self.issue_id}, status={self.new_status})>"


# Citizen Feedback Model - Stores citizen verification feedback
class CitizenFeedback(Base):
    """Citizen feedback model for resolution verification."""
    __tablename__ = "citizen_feedback"

    id = Column(Integer, primary_key=True, index=True)
    issue_id = Column(Integer, ForeignKey("issues.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    feedback_type = Column(String(20), nullable=False)
    comments = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utc_now)

    # Relationships
    issue = relationship("Issue", back_populates="feedback")
    user = relationship("User", back_populates="feedback")

    def __repr__(self):
        return f"<CitizenFeedback(issue_id={self.issue_id}, type={self.feedback_type})>"


# Notification Model - Stores notifications for users
class Notification(Base):
    """Notification model for user alerts and updates."""
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=True)
    title = Column(String(100), nullable=False)
    message = Column(Text, nullable=False)
    type = Column(String(30), nullable=False)
    is_read = Column(Boolean, default=False)
    created_at = Column(DateTime, default=utc_now)

    # Relationships
    user = relationship("User", back_populates="notifications")
    department = relationship("Department", back_populates="notifications")

    def __repr__(self):
        return f"<Notification(user_id={self.user_id}, title={self.title})>"

