"""
CivicConnect - Utility Functions
Contains helper functions for ID generation and other utilities.
"""

import random
import string
from datetime import datetime


def generate_complaint_id(db):
    """
    Generate a unique complaint ID in format CC-XXXX.
    The number starts with 1001 and increments for each complaint.
    """
    # Find the maximum complaint number to increment
    max_id = 1000  # Start from 1000, first will be 1001
    
    from ..db.models import Issue
    result = db.query(Issue).order_by(Issue.id.desc()).first()
    if result:
        try:
            num = int(result.complaint_id.split("-")[1])
            max_id = num
        except:
            pass
    
    new_id = max_id + 1
    complaint_id = f"CC-{new_id}"
    
    return complaint_id


def generate_ai_suggestion(category: str) -> tuple:
    """
    Generate AI-suggested category for demo purposes.
    Returns a tuple: (suggested_category, confidence_percentage)
    """
    suggestions = {
        "Road & Pothole": ("Pothole", "92%"),
        "Garbage & Sanitation": ("Garbage", "88%"),
        "Water Supply": ("Water Leakage", "85%"),
        "Drainage": ("Drainage", "90%"),
        "Streetlight": ("Broken Streetlight", "95%"),
        "Public Safety": ("Public Safety", "80%"),
        "Other": ("Other", "70%")
    }
    return suggestions.get(category, (category, "85%"))


def calculate_priority_score(upvotes: int, severity: str, duplicate_reports: int, location_impact: int) -> float:
    """
    Calculate priority score based on multiple factors.
    
    Factors:
    - Number of upvotes (weight: 30%)
    - Issue severity (weight: 30%)
    - Number of duplicate reports (weight: 20%)
    - Location impact (weight: 20%)
    
    Score range: 0-100
    0-25: Low
    25-50: Medium
    50-75: High
    75-100: Critical
    """
    # Normalize upvotes (cummax 100)
    normalized_upvotes = min(upvotes * 3, 100)  # Each upvote adds 3 points, max 100
    
    # Normalize severity
    severity_map = {"Low": 10, "Medium": 30, "High": 60, "Critical": 100}
    normalized_severity = severity_map.get(severity, 30)
    
    # Normalize duplicate reports (more duplicates = higher priority)
    normalized_duplicates = min(duplicate_reports * 8, 100)
    
    # Location impact (higher impact = more priority)
    normalized_impact = min(location_impact * 3, 100)
    
    # Calculate weighted score
    score = (
        normalized_upvotes * 0.3 +
        normalized_severity * 0.3 +
        normalized_duplicates * 0.2 +
        normalized_impact * 0.2
    )
    
    return round(min(score, 100), 2)


def get_priority_level(score: float) -> str:
    """Get priority level based on priority score."""
    if score < 25:
        return "Low"
    elif score < 50:
        return "Medium"
    elif score < 75:
        return "High"
    return "Critical"


def update_issue_priority(issue, support_count: int) -> None:
    """Recalculate the existing issue priority from the persisted support count."""
    issue.support_count = support_count
    issue.priority_score = calculate_priority_score(
        upvotes=support_count,
        severity=issue.severity,
        duplicate_reports=0,
        location_impact=5,
    )
    issue.priority_level = get_priority_level(issue.priority_score)


def check_duplicates(category: str, latitude: float, longitude: float, db, radius_km: float = 0.5) -> list:
    """
    Check for potentially duplicate issues within a radius.
    Simple location-based duplicate detection.
    """
    from ..db.models import Issue
    from math import radians, cos, sin, asin, sqrt
    
    # Find issues in the same category within the radius
    issues = db.query(Issue).filter(Issue.category == category).all()
    
    duplicates = []
    for issue in issues:
        if issue.current_status == "Resolved":
            continue  # Skip resolved issues
        
        # Calculate distance between two points (in km)
        lat1, lon1 = radians(latitude), radians(longitude)
        lat2, lon2 = radians(issue.latitude), radians(issue.longitude)
        
        dlon = lon2 - lon1
        dlat = lat2 - lat1
        
        a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
        c = 2 * asin(sqrt(a))
        distance = 6371 * c  # Earth's radius in km
        
        if distance <= radius_km:
            duplicates.append({
                "issue_id": issue.id,
                "complaint_id": issue.complaint_id,
                "title": issue.title,
                "distance": round(distance, 2),
                "support_count": issue.support_count
            })
    
    return duplicates


def normalize_distance(loc1, loc2):
    """
    Simple string distance normalization for location matching.
    """
    if not loc1 or not loc2:
        return 0
    # Simple similarity score (0-1)
    # In production, use proper geolocation matching
    return 0
