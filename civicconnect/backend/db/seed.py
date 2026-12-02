#!/usr/bin/env python3
"""
CivicConnect - Database Seeder
Seeds the database with sample data for demo purposes.
"""

from datetime import datetime, timedelta, timezone
import random

from .database import SessionLocal, init_db
from ..db.models import (
    CitizenFeedback,
    Department,
    Issue,
    IssueUpdate,
    Notification,
    User,
    UserRole,
)
from ..routers.auth import get_password_hash
from ..utils.generators import update_issue_priority


def seed_data(db):
    """Seed the database with sample data."""
    existing_count = db.query(Issue).count()
    if existing_count > 0:
        print("Database already contains data. Skipping seed.")
        return
    
    print("Seeding database with sample data...")
    
    # Create departments
    departments = [
        {"name": "Road Department", "description": "Manages road and footpath infrastructure"},
        {"name": "Electrical Department", "description": "Manages streetlights and electrical infrastructure"},
        {"name": "Waste Management Department", "description": "Manages garbage and waste collection"},
        {"name": "Water Department", "description": "Manages water supply and distribution"},
        {"name": "Drainage Department", "description": "Manages drainage and stormwater systems"},
        {"name": "General Civic Department", "description": "Manages civic issues without a specialist department"}
    ]
    
    dept_instances = []
    for dept in departments:
        db_dept = db.query(Department).filter(Department.name == dept["name"]).first()
        if db_dept is None:
            db_dept = Department(name=dept["name"], description=dept["description"])
            db.add(db_dept)
            db.commit()
        else:
            db_dept.description = dept["description"]
            db.commit()
        db.refresh(db_dept)
        dept_instances.append(db_dept)
    
    # Create users
    users = [
        {"name": "Alice Johnson", "email": "alice@example.com", "password": "password123", "phone": "1234567890", "role": "citizen"},
        {"name": "Bob Smith", "email": "bob@example.com", "password": "password123", "phone": "0987654321", "role": "citizen"},
        {"name": "Charlie Davis", "email": "charlie@example.com", "password": "password123", "phone": "5551234567", "role": "citizen"},
        {"name": "Diana Wilson", "email": "diana@example.com", "password": "password123", "phone": "5559876543", "role": "citizen"},
        {"name": "Dr. Emily Chen", "email": "emily.chen@example.com", "password": "password123", "phone": "5555555555", "role": "citizen"},
        {"name": "Admin User", "email": "admin@example.com", "password": "admin123", "phone": "5550000000", "role": "admin"}
    ]
    
    user_instances = []
    for user in users:
        db_user = User(
            name=user["name"],
            email=user["email"],
            password_hash=get_password_hash(user["password"]),
            phone=user["phone"],
            role=user["role"],
        )
        db.add(db_user)
        db.commit()
        db.refresh(db_user)
        user_instances.append(db_user)

    citizen_users = [user for user in user_instances if user.role == UserRole.CITIZEN]
    admin_user = next(user for user in user_instances if user.role == UserRole.ADMIN)

    # Create issues with sample data
    issues_data = [
        {"title": "Large pothole near Connaught Place", "category": "Road & Pothole",
         "description": "A large pothole on the road near Connaught Place. It is a hazard for two-wheelers and cars.",
         "latitude": 28.6315, "longitude": 77.2167, "location_name": "Connaught Place, New Delhi",
         "severity": "Critical", "status": "Resolved", "department": dept_instances[0],
         "ai_suggestion": "Pothole (92%)"},

        {"title": "Streetlight not working near India Gate", "category": "Streetlight",
         "description": "A streetlight near India Gate has been out for three nights, leaving the footpath dark.",
         "latitude": 28.6129, "longitude": 77.2295, "location_name": "India Gate, New Delhi",
         "severity": "High", "status": "In Progress", "department": dept_instances[1],
         "ai_suggestion": "Broken Streetlight (95%)"},

        {"title": "Overflowing bins in Karol Bagh", "category": "Garbage & Sanitation",
         "description": "Waste bins near Karol Bagh market are overflowing and need collection.",
         "latitude": 28.6519, "longitude": 77.1909, "location_name": "Karol Bagh, New Delhi",
         "severity": "Medium", "status": "Verified", "department": dept_instances[2],
         "ai_suggestion": "Garbage (88%)"},

        {"title": "Water leak near Lajpat Nagar", "category": "Water Supply",
         "description": "Water is leaking from a supply pipe near Lajpat Nagar market and pooling on the road.",
         "latitude": 28.5677, "longitude": 77.2433, "location_name": "Lajpat Nagar, New Delhi",
         "severity": "Critical", "status": "In Progress", "department": dept_instances[3],
         "ai_suggestion": "Water Leakage (85%)"},

        {"title": "Blocked drain in Dwarka Sector 10", "category": "Drainage",
         "description": "A blocked drain near Dwarka Sector 10 is causing water to collect during rain.",
         "latitude": 28.5813, "longitude": 77.0582, "location_name": "Dwarka Sector 10, New Delhi",
         "severity": "High", "status": "Reported", "department": dept_instances[4],
         "ai_suggestion": "Drainage (90%)"},

        {"title": "Traffic signal not working near ITO", "category": "Public Safety",
         "description": "A traffic signal near ITO is not working, making the junction difficult to cross.",
         "latitude": 28.6289, "longitude": 77.2410, "location_name": "ITO, New Delhi",
         "severity": "Critical", "status": "Resolved", "department": dept_instances[5],
         "ai_suggestion": "Public Safety (80%)"},

        {"title": "Pothole on Janpath", "category": "Road & Pothole",
         "description": "A new pothole on Janpath is slowing traffic and may be unsafe for two-wheelers.",
         "latitude": 28.6270, "longitude": 77.2188, "location_name": "Janpath, New Delhi",
         "severity": "Medium", "status": "In Progress", "department": dept_instances[0],
         "ai_suggestion": "Pothole (93%)"},

        {"title": "Construction waste dumped in Rohini", "category": "Garbage & Sanitation",
         "description": "Construction waste has been dumped in an open plot in Rohini Sector 3.",
         "latitude": 28.7073, "longitude": 77.1190, "location_name": "Rohini Sector 3, New Delhi",
         "severity": "Low", "status": "Reported", "department": dept_instances[2],
         "ai_suggestion": "Garbage (87%)"}
    ]

    # Create each issue
    for i, issue_data in enumerate(issues_data):
        complaint_id = f"CC-{1001 + i}"

        db_issue = Issue(
            complaint_id=complaint_id,
            creator_id=random.choice(citizen_users).id,
            category=issue_data["category"],
            title=issue_data["title"],
            description=issue_data["description"],
            latitude=issue_data["latitude"],
            longitude=issue_data["longitude"],
            location_name=issue_data["location_name"],
            address=f"{issue_data['location_name']}, India",
            priority_score=0,
            priority_level="Low",
            severity=issue_data["severity"],
            current_status=issue_data["status"],
            department_id=issue_data.get("department", dept_instances[0]).id,
            assigned_admin=admin_user.id,
            ai_suggestion=issue_data["ai_suggestion"],
            support_count=0,
            views_count=random.randint(10, 500),
            reported_count=1,
            created_at=datetime.now(timezone.utc) - timedelta(days=random.randint(1, 30))
        )
        update_issue_priority(db_issue, 0)
        db.add(db_issue)
        db.commit()
        db.refresh(db_issue)

        # Create updates based on status
        if db_issue.current_status == "Resolved":
            db.add(IssueUpdate(issue_id=db_issue.id, admin_id=admin_user.id,
                old_status="Reported", new_status="Verified", note="Verified by admin"))
            db.add(IssueUpdate(issue_id=db_issue.id, admin_id=admin_user.id,
                old_status="Verified", new_status="In Progress", note="Assigned to department"))
            db.add(IssueUpdate(issue_id=db_issue.id, admin_id=admin_user.id,
                old_status="In Progress", new_status="Resolved", note="Issue resolved successfully"))
        elif db_issue.current_status == "In Progress":
            db.add(IssueUpdate(issue_id=db_issue.id, admin_id=admin_user.id,
                old_status="Reported", new_status="Verified", note="Verified by admin"))
            db.add(IssueUpdate(issue_id=db_issue.id, admin_id=admin_user.id,
                old_status="Verified", new_status="In Progress", note="Assigned to Roads Department"))
        elif db_issue.current_status == "Verified":
            db.add(IssueUpdate(issue_id=db_issue.id, admin_id=admin_user.id,
                old_status="Reported", new_status="Verified", note="Verified by admin"))

        # Create feedback
        user = random.choice(citizen_users)
        feedback = CitizenFeedback(
            issue_id=db_issue.id, user_id=user.id,
            feedback_type=random.choice(["resolved", "not_resolved"]),
            comments="Looks good! Thank you." if db_issue.current_status == "Resolved" else "Still having issues."
        )
        db.add(feedback)

        # Create notification
        db.add(Notification(
            user_id=user.id,
            title=f"Your complaint {complaint_id} updated",
            message=f"Your complaint {complaint_id} has been updated to {db_issue.current_status}.",
            type="status_changed",
            is_read=False
        ))

    db.commit()
    db.close()
    print("Database seeded successfully!")


if __name__ == "__main__":
    init_db()
    seed_data(SessionLocal())

