"""
CivicConnect - Map Router
Handles map-related data for Leaflet.js integration.
"""

import math

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from ..db.database import get_db
from ..db.models import Issue

router = APIRouter()


@router.get("/issues", tags=["Map"])
async def get_map_issues(
    status: str = None,
    category: str = None,
    limit: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db)
):
    """
    Get issues for map display with marker data.
    Returns location data with issue details.
    """
    query = db.query(Issue)
    
    if status:
        query = query.filter(Issue.current_status == status)
    if category:
        query = query.filter(Issue.category == category)
    
    issues = query.order_by(Issue.created_at.desc()).limit(limit).all()
    
    result = []
    for issue in issues:
        if (
            not math.isfinite(issue.latitude)
            or not math.isfinite(issue.longitude)
            or not -90 <= issue.latitude <= 90
            or not -180 <= issue.longitude <= 180
        ):
            continue
        result.append({
            "id": issue.id,
            "complaint_id": issue.complaint_id,
            "title": issue.title,
            "category": issue.category,
            "status": issue.current_status,
            "priority": issue.priority_level,
            "support_count": issue.support_count,
            "latitude": issue.latitude,
            "longitude": issue.longitude,
            "location_name": issue.location_name,
            "photo_path": issue.photo_path,
            "ai_suggestion": issue.ai_suggestion
        })
    
    return result


@router.get("/stats", tags=["Map"])
async def get_map_stats(db: Session = Depends(get_db)):
    """
    Get map statistics for clustering.
    """
    issues = db.query(Issue).all()
    
    categories = {}
    statuses = {}
    priorities = {}
    
    for issue in issues:
        cat = issue.category
        categories[cat] = categories.get(cat, 0) + 1
        
        status = issue.current_status
        statuses[status] = statuses.get(status, 0) + 1
        
        priority = issue.priority_level
        priorities[priority] = priorities.get(priority, 0) + 1
    
    return {
        "total_issues": len(issues),
        "categories": categories,
        "statuses": statuses,
        "priorities": priorities
    }
