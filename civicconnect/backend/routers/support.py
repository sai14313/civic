"""Authenticated community support for civic issues."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db.database import get_db
from ..db.models import Issue, IssueSupport, User, UserRole
from ..utils.generators import update_issue_priority
from .auth import get_authenticated_user

router = APIRouter()


def _get_issue(db: Session, complaint_id: str) -> Issue:
    issue = db.query(Issue).filter(Issue.complaint_id == complaint_id).first()
    if issue is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Issue not found",
        )
    return issue


def _get_support_count(db: Session, issue_id: int) -> int:
    return (
        db.query(func.count(IssueSupport.id))
        .filter(IssueSupport.issue_id == issue_id)
        .scalar()
        or 0
    )


def _require_citizen(user: User) -> None:
    if user.role != UserRole.CITIZEN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only citizens can support an issue",
        )


@router.post("/{issue_id}/upvote", tags=["Support"])
async def upvote_issue(
    issue_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_authenticated_user),
):
    """Record one support vote for the authenticated citizen."""
    _require_citizen(current_user)
    issue = _get_issue(db, issue_id)

    existing_vote = db.query(IssueSupport).filter(
        IssueSupport.issue_id == issue.id,
        IssueSupport.user_id == current_user.id,
    ).first()
    if existing_vote:
        return {
            "message": "You already supported this issue.",
            "already_supported": True,
            "supported": True,
            "support_count": _get_support_count(db, issue.id),
        }

    db.add(IssueSupport(issue_id=issue.id, user_id=current_user.id))
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        issue = _get_issue(db, issue_id)
        return {
            "message": "You already supported this issue.",
            "already_supported": True,
            "supported": True,
            "support_count": _get_support_count(db, issue.id),
        }

    support_count = _get_support_count(db, issue.id)
    update_issue_priority(issue, support_count)
    db.commit()
    db.refresh(issue)
    return {
        "message": "Issue supported successfully.",
        "already_supported": False,
        "supported": True,
        "support_count": support_count,
        "priority": issue.priority_level,
        "priority_score": issue.priority_score,
    }


@router.delete("/{issue_id}/upvote", tags=["Support"])
async def remove_issue_support(
    issue_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_authenticated_user),
):
    """Remove the authenticated citizen's support from an issue."""
    _require_citizen(current_user)
    issue = _get_issue(db, issue_id)
    vote = db.query(IssueSupport).filter(
        IssueSupport.issue_id == issue.id,
        IssueSupport.user_id == current_user.id,
    ).first()
    if vote is not None:
        db.delete(vote)
        db.flush()

    support_count = _get_support_count(db, issue.id)
    update_issue_priority(issue, support_count)
    db.commit()
    db.refresh(issue)
    return {
        "message": "Support removed." if vote is not None else "You have not supported this issue.",
        "supported": False,
        "support_count": support_count,
        "priority": issue.priority_level,
        "priority_score": issue.priority_score,
    }


@router.get("/{issue_id}/status", tags=["Support"])
async def get_issue_support_status(
    issue_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_authenticated_user),
):
    """Return whether the authenticated user supports the issue and its current count."""
    issue = _get_issue(db, issue_id)
    supported = db.query(IssueSupport.id).filter(
        IssueSupport.issue_id == issue.id,
        IssueSupport.user_id == current_user.id,
    ).first() is not None
    return {
        "issue_id": issue.complaint_id,
        "supported": supported,
        "support_count": _get_support_count(db, issue.id),
    }


@router.get("/{issue_id}/upvotes", tags=["Support"])
async def get_issue_upvotes(issue_id: str, db: Session = Depends(get_db)):
    """Get the support count and existing voter details for an issue."""
    issue = _get_issue(db, issue_id)
    votes = db.query(IssueSupport).filter(IssueSupport.issue_id == issue.id).all()
    return {
        "issue_id": issue.complaint_id,
        "support_count": len(votes),
        "voters": [
            {
                "user_id": vote.user_id,
                "voted_at": vote.created_at.isoformat() if vote.created_at else None,
            }
            for vote in votes
        ],
    }


@router.get("/counts", tags=["Support"])
async def get_support_counts(db: Session = Depends(get_db)):
    """Get support counts for all issues based on persisted votes."""
    counts = dict(
        db.query(IssueSupport.issue_id, func.count(IssueSupport.id))
        .group_by(IssueSupport.issue_id)
        .all()
    )
    return [
        {
            "complaint_id": issue.complaint_id,
            "title": issue.title,
            "support_count": counts.get(issue.id, 0),
            "category": issue.category,
            "priority": issue.priority_level,
        }
        for issue in db.query(Issue).all()
    ]
