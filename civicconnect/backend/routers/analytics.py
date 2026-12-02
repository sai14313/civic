"""
CivicConnect - Analytics Router
Handles analytics and reporting data.
"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime

from ..db.database import get_db
from ..db.models import Issue, IssueSupport, CitizenFeedback, User

router = APIRouter()


@router.get("/overview", tags=["Analytics"])
async def get_analytics_overview(db: Session = Depends(get_db)):
    """Get overall analytics summary."""
    issues = db.query(Issue).all()
    if not issues:
        return {
            "total_issues": 0, "resolved_issues": 0, "active_issues": 0,
            "resolved_percentage": 0, "top_categories": {}, "top_priorities": {},
            "support_stats": {"avg_support": 0, "top_issue": None}
        }
    
    total = len(issues)
    resolved = len([i for i in issues if i.current_status == "Resolved"])
    active = total - resolved
    
    # Category distribution
    category_counts = {}
    for issue in issues:
        cat = issue.category
        category_counts[cat] = category_counts.get(cat, 0) + 1
    
    # Priority distribution
    priority_counts = {}
    for issue in issues:
        pri = issue.priority_level
        priority_counts[pri] = priority_counts.get(pri, 0) + 1
    
    # Support statistics
    support_counts = []
    for issue in issues:
        count = db.query(IssueSupport).filter(IssueSupport.issue_id == issue.id).count()
        support_counts.append(count)
    
    avg_support = sum(support_counts) / len(support_counts) if support_counts else 0
    
    # Top issue by support
    top_issue = None
    if support_counts:
        max_support = max(support_counts)
        top_idx = support_counts.index(max_support)
        top_issue = issues[top_idx].complaint_id
    
    return {
        "total_issues": total,
        "resolved_issues": resolved,
        "active_issues": active,
        "resolved_percentage": round((resolved / total * 100), 2) if total > 0 else 0,
        "top_categories": dict(sorted(category_counts.items(), key=lambda x: x[1], reverse=True)[:5]),
        "top_priorities": priority_counts,
        "support_stats": {
            "avg_support": round(avg_support, 2),
            "top_issue": top_issue
        }
    }


@router.get("/by-category", tags=["Analytics"])
async def get_analytics_by_category(db: Session = Depends(get_db)):
    """Get issues by category."""
    issues = db.query(Issue).all()
    
    result = []
    for issue in issues:
        result.append({
            "category": issue.category,
            "count": 1,
            "resolved": 1 if issue.current_status == "Resolved" else 0,
            "priority": issue.priority_level
        })
    
    # Group by category
    grouped = {}
    for item in result:
        cat = item["category"]
        if cat not in grouped:
            grouped[cat] = {"count": 0, "resolved": 0}
        grouped[cat]["count"] += item["count"]
        grouped[cat]["resolved"] += item["resolved"]
    
    return [
        {"category": cat, **stats} for cat, stats in grouped.items()
    ]


@router.get("/by-status", tags=["Analytics"])
async def get_analytics_by_status(db: Session = Depends(get_db)):
    """Get issues by status."""
    issues = db.query(Issue).all()
    
    status_dist = {}
    for issue in issues:
        status = issue.current_status
        status_dist[status] = status_dist.get(status, 0) + 1
    
    return [
        {"status": status, "count": count}
        for status, count in status_dist.items()
    ]


@router.get("/by-priority", tags=["Analytics"])
async def get_analytics_by_priority(db: Session = Depends(get_db)):
    """Get issues by priority level."""
    issues = db.query(Issue).all()
    
    priority_dist = {}
    for issue in issues:
        priority = issue.priority_level
        priority_dist[priority] = priority_dist.get(priority, 0) + 1
    
    return [
        {"priority": priority, "count": count}
        for priority, count in priority_dist.items()
    ]


@router.get("/by-department", tags=["Analytics"])
async def get_analytics_by_department(db: Session = Depends(get_db)):
    """Get issues by department."""
    issues = db.query(Issue).all()
    
    dept_counts = {}
    for issue in issues:
        dept = issue.department.name if issue.department else "Unassigned"
        dept_counts[dept] = dept_counts.get(dept, 0) + 1
    
    return [
        {"department": dept, "count": count}
        for dept, count in dept_counts.items()
    ]


@router.get("/support-distribution", tags=["Analytics"])
async def get_support_distribution(db: Session = Depends(get_db)):
    """Get support distribution analysis."""
    issues = db.query(Issue).all()
    
    all_counts = []
    for issue in issues:
        count = db.query(IssueSupport).filter(IssueSupport.issue_id == issue.id).count()
        all_counts.append(count)
    
    all_counts.sort(reverse=True)
    
    return {
        "total_issues": len(issues),
        "issues_with_support": len([c for c in all_counts if c > 0]),
        "max_support": max(all_counts) if all_counts else 0,
        "min_support": min(all_counts) if all_counts else 0,
        "average_support": round(sum(all_counts) / len(all_counts), 2) if all_counts else 0,
        "top_5": all_counts[:5]
    }
