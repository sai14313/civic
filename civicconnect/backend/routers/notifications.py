"""
CivicConnect - Notifications Router
Handles user notifications.
"""

from fastapi import APIRouter, Depends, HTTPException, status, Form
from sqlalchemy.orm import Session
from datetime import datetime

from ..db.database import get_db
from ..db.models import Notification, User
from ..db.models import UserRole

router = APIRouter()


@router.get("/list", tags=["Notifications"])
async def get_notifications(
    user_id: int = None,
    is_read: bool = None,
    limit: int = 50,
    db: Session = Depends(get_db)
):
    """
    Get user notifications with optional filtering.
    """
    query = db.query(Notification)
    
    # If user_id not provided, try to get from token context
    if user_id is None:
        # In a real app, this would come from the authenticated user
        # For demo, return all if no user specified
        pass
    else:
        query = query.filter(Notification.user_id == user_id)
    
    if is_read is not None:
        query = query.filter(Notification.is_read == is_read)
    
    notifications = query.order_by(Notification.created_at.desc()).limit(limit).all()
    
    return {
        "notifications": [
            {
                "id": n.id,
                "user_id": n.user_id,
                "title": n.title,
                "message": n.message,
                "type": n.type,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat() if n.created_at else None
            }
            for n in notifications
        ]
    }


@router.post("/mark-read/{notification_id}", tags=["Notifications"])
async def mark_notification_read(
    notification_id: int,
    db: Session = Depends(get_db)
):
    """
    Mark a notification as read.
    """
    notification = db.query(Notification).filter(Notification.id == notification_id).first()
    if not notification:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found"
        )
    
    notification.is_read = True
    db.commit()
    
    return {"message": "Notification marked as read"}


@router.post("/mark-all-read", tags=["Notifications"])
async def mark_all_notifications_read(
    user_id: int,
    db: Session = Depends(get_db)
):
    """
    Mark all notifications for a user as read.
    """
    notifications = db.query(Notification).filter(
        Notification.user_id == user_id,
        Notification.is_read == False
    ).all()
    
    for notification in notifications:
        notification.is_read = True
    
    db.commit()
    
    return {"message": "All notifications marked as read", "count": len(notifications)}


@router.get("/unread-count", tags=["Notifications"])
async def get_unread_count(user_id: int, db: Session = Depends(get_db)):
    """
    Get count of unread notifications for a user.
    """
    count = db.query(Notification).filter(
        Notification.user_id == user_id,
        Notification.is_read == False
    ).count()
    
    return {"unread_count": count}


@router.get("/categories", tags=["Notifications"])
async def get_notification_categories():
    """
    Get available notification categories.
    """
    return {
        "categories": [
            {"type": "complaint_submitted", "title": "Complaint Submitted", "description": "New complaint has been submitted"},
            {"type": "complaint_verified", "title": "Complaint Verified", "description": "Complaint has been verified"},
            {"type": "complaint_assigned", "title": "Complaint Assigned", "description": "Complaint has been assigned to a department"},
            {"type": "status_changed", "title": "Status Changed", "description": "Status of complaint has changed"},
            {"type": "complaint_resolved", "title": "Complaint Resolved", "description": "Complaint has been resolved"}
        ]
    }
