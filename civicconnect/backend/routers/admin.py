"""
CivicConnect - Admin Router
Handles admin dashboard and complaint management.
"""

from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from PIL import Image, UnidentifiedImageError
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..db.database import get_db
from ..db.models import (
    CitizenFeedback,
    Department,
    ImageVerification,
    Issue,
    IssueUpdate,
    Notification,
    User,
    UserRole,
)
from .auth import get_current_admin

router = APIRouter(dependencies=[Depends(get_current_admin)])

STATUS_FLOW = ["Reported", "Verified", "In Progress", "Resolved"]
PRIORITY_SCORES = {"Low": 20, "Medium": 40, "High": 70, "Critical": 90}


def get_priority_level(score: float) -> str:
    """Determine priority level based on score."""
    if score < 25:
        return "Low"
    if score < 50:
        return "Medium"
    if score < 75:
        return "High"
    return "Critical"


def get_image_review(issue: Issue, db: Session) -> dict:
    verification = None
    if issue.image_id:
        verification = db.query(ImageVerification).filter(
            ImageVerification.image_id == issue.image_id
        ).first()

    verification_details = None
    if verification:
        verification_details = {
            "image_id": verification.image_id,
            "verification_status": verification.verification_status,
            "duplicate_status": verification.duplicate_status,
            "duplicate_flag": verification.duplicate_status in {"exact", "similar"},
            "similarity_score": verification.similarity_score,
            "quality_status": verification.quality_status,
            "quality_details": verification.quality_details,
            "file_type": verification.file_type,
            "file_size": verification.file_size,
            "width": verification.width,
            "height": verification.height,
            "sha256": verification.sha256,
            "phash": verification.phash,
            "metadata_software": verification.metadata_software,
            "metadata_make": verification.metadata_make,
            "metadata_model": verification.metadata_model,
            "metadata_datetime": verification.metadata_datetime,
            "metadata_editing_flag": verification.metadata_editing_flag,
            "screenshot_status": verification.screenshot_status,
            "ai_detection_result": verification.ai_detection_result,
            "manipulation_result": verification.manipulation_result,
            "relevance_result": verification.relevance_result,
            "verification_score": verification.verification_score,
            "repeated_duplicate_count": verification.repeated_duplicate_count,
            "suspicious_activity": verification.suspicious_activity,
            "verification_timestamp": (
                verification.verification_timestamp.isoformat()
                if verification.verification_timestamp else None
            ),
        }

    if not issue.photo_path:
        return {
            "photo_path": None,
            "file_valid": None,
            "exact_duplicate": False,
            "authenticity": "unknown",
            "verification": verification_details,
            "message": "No photo was attached.",
        }

    filename = Path(issue.photo_path).name
    image_path = Path(__file__).resolve().parents[3] / "uploads" / filename
    if not image_path.is_file():
        return {
            "photo_path": None,
            "file_valid": False,
            "exact_duplicate": False,
            "authenticity": "unknown",
            "verification": verification_details,
            "message": "The uploaded image file is missing.",
        }

    try:
        with Image.open(image_path) as image:
            file_valid = image.format in {"JPEG", "PNG", "WEBP"}
            image.verify()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        file_valid = False

    duplicate_count = db.query(Issue).filter(Issue.photo_path == issue.photo_path).count()
    exact_duplicate = duplicate_count > 1
    message = (
        "Exact duplicate image attached to multiple reports; authenticity is unknown."
        if exact_duplicate
        else "Readable image file; authenticity is unknown."
    )
    return {
        "photo_path": f"/uploads/{filename}",
        "file_valid": file_valid,
        "exact_duplicate": exact_duplicate,
        "authenticity": "unknown",
        "verification": verification_details,
        "message": message if file_valid else "Image file is unreadable; authenticity is unknown.",
    }


@router.get("/image-verifications", tags=["Admin"])
async def list_image_verifications(limit: int = 50, db: Session = Depends(get_db)):
    """List recent image checks for admin review, including repeated duplicate uploads."""
    if limit < 1 or limit > 100:
        raise HTTPException(status_code=400, detail="Limit must be between 1 and 100")
    verifications = (
        db.query(ImageVerification)
        .order_by(ImageVerification.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "image_id": item.image_id,
            "user_id": item.user_id,
            "report_id": item.report_id,
            "verification_status": item.verification_status,
            "duplicate_status": item.duplicate_status,
            "duplicate_flag": item.duplicate_status in {"exact", "similar"},
            "duplicate_of_sha256": item.duplicate_of_sha256,
            "similarity_score": item.similarity_score,
            "quality_status": item.quality_status,
            "quality_details": item.quality_details,
            "file_type": item.file_type,
            "file_size": item.file_size,
            "width": item.width,
            "height": item.height,
            "sha256": item.sha256,
            "phash": item.phash,
            "metadata_software": item.metadata_software,
            "metadata_make": item.metadata_make,
            "metadata_model": item.metadata_model,
            "metadata_datetime": item.metadata_datetime,
            "metadata_editing_flag": item.metadata_editing_flag,
            "screenshot_status": item.screenshot_status,
            "ai_detection_result": item.ai_detection_result,
            "manipulation_result": item.manipulation_result,
            "relevance_result": item.relevance_result,
            "verification_score": item.verification_score,
            "repeated_duplicate_count": item.repeated_duplicate_count,
            "suspicious_activity": item.suspicious_activity,
            "verification_timestamp": (
                item.verification_timestamp.isoformat()
                if item.verification_timestamp else None
            ),
        }
        for item in verifications
    ]


@router.get("/review-queue", tags=["Admin"])
async def get_review_queue(db: Session = Depends(get_db)):
    """List reports awaiting an administrator's review."""
    issues = (
        db.query(Issue)
        .filter(Issue.current_status == "Reported")
        .order_by(Issue.created_at.desc())
        .all()
    )
    return [
        {
            "complaint_id": issue.complaint_id,
            "title": issue.title,
            "description": issue.description,
            "category": issue.category,
            "location_name": issue.location_name,
            "created_at": issue.created_at.isoformat() if issue.created_at else None,
            "image_check": get_image_review(issue, db),
        }
        for issue in issues
    ]


@router.post("/complaint/{complaint_id}/approve", tags=["Admin"])
async def approve_complaint(
    complaint_id: str,
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Approve a reported issue by moving it to Verified."""
    issue = db.query(Issue).filter(Issue.complaint_id == complaint_id).first()
    if not issue:
        raise HTTPException(status_code=404, detail="Complaint not found")
    if issue.current_status != "Reported":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only reported issues can be approved",
        )

    issue.current_status = "Verified"
    issue.updated_at = datetime.now(timezone.utc)
    db.add(
        IssueUpdate(
            issue_id=issue.id,
            admin_id=admin.id,
            old_status="Reported",
            new_status="Verified",
            note="Approved by administrator",
        )
    )
    db.add(
        Notification(
            user_id=issue.creator_id,
            title=f"Report {issue.complaint_id} approved",
            message=f"Your report {issue.complaint_id} has been verified.",
            type="status_changed",
            is_read=False,
        )
    )
    db.commit()
    db.refresh(issue)
    return {
        "message": "Issue approved",
        "complaint_id": issue.complaint_id,
        "status": issue.current_status,
    }


@router.get("/complaint/{complaint_id}", tags=["Admin"])
async def get_complaint(complaint_id: str, db: Session = Depends(get_db)):
    """Get full details of a specific complaint."""
    issue = db.query(Issue).filter(Issue.complaint_id == complaint_id).first()
    if not issue:
        raise HTTPException(status_code=404, detail="Complaint not found")

    support_count = issue.support_count
    updates = (
        db.query(IssueUpdate)
        .filter(IssueUpdate.issue_id == issue.id)
        .order_by(IssueUpdate.created_at.desc())
        .all()
    )
    feedback = db.query(CitizenFeedback).filter(CitizenFeedback.issue_id == issue.id).all()

    return {
        "id": issue.id,
        "complaint_id": issue.complaint_id,
        "title": issue.title,
        "category": issue.category,
        "description": issue.description,
        "latitude": issue.latitude,
        "longitude": issue.longitude,
        "location_name": issue.location_name,
        "address": issue.address,
        "priority": issue.priority_level,
        "priority_score": issue.priority_score,
        "severity": issue.severity,
        "status": issue.current_status,
        "department": issue.department.name if issue.department else None,
        "department_id": issue.department_id,
        "assigned_admin": issue.assigned_admin,
        "photo_path": issue.photo_path,
        "ai_suggestion": issue.ai_suggestion,
        "support_count": support_count,
        "views_count": issue.views_count,
        "created_at": issue.created_at.isoformat() if issue.created_at else None,
        "updated_at": issue.updated_at.isoformat() if issue.updated_at else None,
        "updates": [
            {
                "id": update.id,
                "old_status": update.old_status,
                "new_status": update.new_status,
                "note": update.note,
                "created_at": update.created_at.isoformat() if update.created_at else None,
            }
            for update in updates
        ],
        "feedback": [
            {
                "id": item.id,
                "feedback_type": item.feedback_type,
                "comments": item.comments,
                "created_at": item.created_at.isoformat() if item.created_at else None,
            }
            for item in feedback
        ],
    }


@router.post("/complaint/{complaint_id}/update-status", tags=["Admin"])
async def update_complaint_status(
    complaint_id: str,
    new_status: str,
    note: str = None,
    admin: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """Update the status of a complaint and record the change."""
    issue = db.query(Issue).filter(Issue.complaint_id == complaint_id).first()
    if not issue:
        raise HTTPException(status_code=404, detail="Complaint not found")

    if issue.current_status == "Reported" and new_status == "Verified":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reported issues must be approved through the approve endpoint",
        )

    try:
        current_index = STATUS_FLOW.index(issue.current_status)
        next_status = STATUS_FLOW[current_index + 1]
    except (ValueError, IndexError):
        next_status = None

    if new_status != next_status:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid status transition: {issue.current_status} -> {new_status}",
        )

    old_status = issue.current_status
    issue.current_status = new_status
    issue.updated_at = datetime.now(timezone.utc)
    db.add(
        IssueUpdate(
            issue_id=issue.id,
            admin_id=admin.id,
            old_status=old_status,
            new_status=new_status,
            note=note,
        )
    )
    db.add(
        Notification(
            user_id=issue.creator_id,
            title=f"Report {issue.complaint_id} status updated",
            message=f"Your report {issue.complaint_id} changed from {old_status} to {new_status}.",
            type="status_changed",
            is_read=False,
        )
    )
    db.commit()
    db.refresh(issue)

    return {
        "message": "Complaint status updated successfully",
        "complaint_id": complaint_id,
        "old_status": old_status,
        "new_status": issue.current_status,
    }


@router.post("/complaint/{complaint_id}/assign", tags=["Admin"])
async def assign_complaint(
    complaint_id: str,
    department_id: int,
    admin_id: int,
    db: Session = Depends(get_db),
):
    """Assign a complaint to a department and admin."""
    issue = db.query(Issue).filter(Issue.complaint_id == complaint_id).first()
    if not issue:
        raise HTTPException(status_code=404, detail="Complaint not found")

    department = db.query(Department).filter(Department.id == department_id).first()
    if not department:
        raise HTTPException(status_code=404, detail="Department not found")

    admin_user = db.query(User).filter(User.id == admin_id).first()
    if not admin_user or admin_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=404, detail="Admin user not found")

    issue.department_id = department_id
    issue.assigned_admin = admin_id
    issue.updated_at = datetime.now(timezone.utc)

    db.add(
        Notification(
            user_id=admin_id,
            title=f"New Assignment: {issue.complaint_id}",
            message=f"You have been assigned to {issue.complaint_id} - {issue.title}",
            type="assignment",
            is_read=False,
        )
    )
    db.commit()
    db.refresh(issue)

    return {"message": "Complaint assigned successfully", "complaint_id": complaint_id}


@router.put("/complaint/{complaint_id}/department", tags=["Admin"])
async def update_complaint_department(
    complaint_id: str,
    department_id: int,
    db: Session = Depends(get_db),
):
    """Change only the department assigned to a complaint."""
    issue = db.query(Issue).filter(Issue.complaint_id == complaint_id).first()
    if issue is None:
        raise HTTPException(status_code=404, detail="Complaint not found")

    department = db.query(Department).filter(Department.id == department_id).first()
    if department is None:
        raise HTTPException(status_code=404, detail="Department not found")

    issue.department_id = department.id
    issue.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(issue)
    return {
        "message": "Department updated successfully",
        "complaint_id": issue.complaint_id,
        "department_id": issue.department_id,
        "department": issue.department.name,
    }


@router.post("/complaint/{complaint_id}/priority", tags=["Admin"])
async def set_complaint_priority(
    complaint_id: str,
    priority: str,
    db: Session = Depends(get_db),
):
    """Set priority for a complaint."""
    issue = db.query(Issue).filter(Issue.complaint_id == complaint_id).first()
    if not issue:
        raise HTTPException(status_code=404, detail="Complaint not found")

    if priority not in PRIORITY_SCORES:
        raise HTTPException(status_code=400, detail="Invalid priority level")

    issue.priority_level = priority
    issue.priority_score = PRIORITY_SCORES[priority]
    db.commit()

    return {
        "message": f"Priority set to {priority}",
        "complaint_id": complaint_id,
        "priority": priority,
    }


@router.get("/stats", tags=["Admin"])
async def get_admin_stats(db: Session = Depends(get_db)):
    """Get statistics for the admin dashboard."""
    issues = db.query(Issue).all()
    total_complaints = len(issues)
    pending_complaints = sum(
        issue.current_status in ["Reported", "Verified"] for issue in issues
    )
    high_priority_complaints = sum(
        issue.priority_level in ["High", "Critical"] for issue in issues
    )
    in_progress_complaints = sum(
        issue.current_status == "In Progress" for issue in issues
    )
    resolved_issues = [issue for issue in issues if issue.current_status == "Resolved"]

    resolution_times = []
    if resolved_issues:
        resolved_updates = (
            db.query(IssueUpdate)
            .filter(
                IssueUpdate.issue_id.in_([issue.id for issue in resolved_issues]),
                IssueUpdate.new_status == "Resolved",
            )
            .all()
        )
        issue_by_id = {issue.id: issue for issue in resolved_issues}
        resolution_times = [
            (update.created_at - issue_by_id[update.issue_id].created_at).total_seconds()
            / 86400
            for update in resolved_updates
            if update.created_at and issue_by_id[update.issue_id].created_at
        ]

    categories_count = {}
    status_count = {}
    priority_count = {priority: 0 for priority in PRIORITY_SCORES}
    for issue in issues:
        categories_count[issue.category] = categories_count.get(issue.category, 0) + 1
        status_count[issue.current_status] = status_count.get(issue.current_status, 0) + 1
        if issue.priority_level in priority_count:
            priority_count[issue.priority_level] += 1

    return {
        "total_complaints": total_complaints,
        "pending_complaints": pending_complaints,
        "high_priority_complaints": high_priority_complaints,
        "in_progress_complaints": in_progress_complaints,
        "resolved_complaints": len(resolved_issues),
        "average_resolution_time": (
            sum(resolution_times) / len(resolution_times) if resolution_times else None
        ),
        "categories": categories_count,
        "status_distribution": status_count,
        "priority_distribution": priority_count,
    }


@router.get("/complaints", tags=["Admin"])
async def list_complaints(
    status: str = None,
    category: str = None,
    priority: str = None,
    search: str = None,
    page: int = 1,
    limit: int = 20,
    db: Session = Depends(get_db),
):
    """List all complaints with optional filtering."""
    if page < 1:
        raise HTTPException(status_code=400, detail="Page must be positive")
    if limit < 1 or limit > 100:
        raise HTTPException(status_code=400, detail="Limit must be between 1 and 100")

    query = db.query(Issue)
    if status:
        query = query.filter(Issue.current_status == status)
    if category:
        query = query.filter(Issue.category == category)
    if priority:
        query = query.filter(Issue.priority_level == priority)
    if search:
        query = query.filter(
            or_(Issue.complaint_id.contains(search), Issue.title.contains(search))
        )

    total = query.count()
    issues = query.offset((page - 1) * limit).limit(limit).all()

    complaints = []
    for issue in issues:
        complaints.append(
            {
                "id": issue.id,
                "complaint_id": issue.complaint_id,
                "title": issue.title,
                "category": issue.category,
                "priority": issue.priority_level,
                "severity": issue.severity,
                "status": issue.current_status,
                "support_count": issue.support_count,
                "department": issue.department.name if issue.department else None,
                "department_id": issue.department_id,
                "latitude": issue.latitude,
                "longitude": issue.longitude,
                "location_name": issue.location_name,
                "photo_path": issue.photo_path,
                "created_at": issue.created_at.isoformat() if issue.created_at else None,
                "updated_at": issue.updated_at.isoformat() if issue.updated_at else None,
            }
        )

    return {
        "complaints": complaints,
        "total": total,
        "page": page,
        "pages": (total + limit - 1) // limit,
    }


@router.get("/departments", tags=["Admin"])
async def get_departments(db: Session = Depends(get_db)):
    """Get all departments."""
    departments = db.query(Department).all()
    return [
        {"id": department.id, "name": department.name, "description": department.description}
        for department in departments
    ]
