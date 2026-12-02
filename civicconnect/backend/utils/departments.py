"""Department catalog and category-to-department assignment."""

from sqlalchemy.orm import Session

from ..db.models import Department, Issue, Notification


DEPARTMENT_CATALOG = (
    ("Road Department", "Manages road and footpath infrastructure."),
    ("Waste Management Department", "Manages garbage and waste collection."),
    ("Water Department", "Manages water supply and leakage reports."),
    ("Drainage Department", "Manages drainage and stormwater systems."),
    ("Electrical Department", "Manages streetlights and electrical infrastructure."),
    ("General Civic Department", "Manages civic issues without a specialist department."),
)

CATEGORY_DEPARTMENT = {
    "pothole": "Road Department",
    "road damage": "Road Department",
    "damaged footpath": "Road Department",
    "road & pothole": "Road Department",
    "garbage": "Waste Management Department",
    "garbage & sanitation": "Waste Management Department",
    "water leakage": "Water Department",
    "water supply": "Water Department",
    "drainage": "Drainage Department",
    "broken streetlight": "Electrical Department",
    "streetlight": "Electrical Department",
    "other": "General Civic Department",
    "public safety": "General Civic Department",
}

DEPARTMENT_RENAMES = {
    "Roads Department": "Road Department",
    "Sanitation Department": "Waste Management Department",
    "Public Works Department": "General Civic Department",
}


def department_name_for_category(category: str) -> str:
    return CATEGORY_DEPARTMENT.get(
        category.strip().casefold(),
        "General Civic Department",
    )


def get_department_for_category(db: Session, category: str) -> Department:
    name = department_name_for_category(category)
    department = db.query(Department).filter(Department.name == name).first()
    if department is None:
        department = Department(name=name)
        db.add(department)
        db.flush()
    return department


def ensure_department_catalog(db: Session) -> None:
    for old_name, new_name in DEPARTMENT_RENAMES.items():
        old_department = db.query(Department).filter(
            Department.name == old_name
        ).first()
        if old_department is None:
            continue

        existing_department = db.query(Department).filter(
            Department.name == new_name
        ).first()
        if existing_department is None:
            old_department.name = new_name
            db.flush()
            continue

        db.query(Issue).filter(
            Issue.department_id == old_department.id
        ).update(
            {Issue.department_id: existing_department.id},
            synchronize_session=False,
        )
        db.query(Notification).filter(
            Notification.department_id == old_department.id
        ).update(
            {Notification.department_id: existing_department.id},
            synchronize_session=False,
        )
        db.delete(old_department)

    for name, description in DEPARTMENT_CATALOG:
        department = db.query(Department).filter(Department.name == name).first()
        if department is None:
            department = Department(name=name, description=description)
            db.add(department)
        else:
            department.description = description
    db.flush()

    for issue in db.query(Issue).filter(Issue.department_id.is_(None)).all():
        issue.department_id = get_department_for_category(db, issue.category).id
