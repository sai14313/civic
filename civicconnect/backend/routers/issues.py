# CivicConnect Issues Router

import hashlib
import io
import json
import math
import os
import secrets
from pathlib import Path
from typing import Optional
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
import numpy as np
from PIL import ExifTags, Image, ImageOps, UnidentifiedImageError
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db.database import get_db
from ..db.models import (
    CitizenFeedback,
    ImageFingerprint,
    ImageVerification,
    Issue,
    IssueSupport,
    IssueUpdate,
    User,
)
from .auth import get_authenticated_user, get_current_admin
from ..utils.departments import get_department_for_category
from ..utils.generators import generate_complaint_id, update_issue_priority

router = APIRouter()
MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000
MIN_IMAGE_DIMENSION = 128
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
PHASH_DUPLICATE_DISTANCE = int(os.getenv("CIVICCONNECT_PHASH_DUPLICATE_DISTANCE", "8"))
VISUAL_SIMILARITY_THRESHOLD = float(
    os.getenv("CIVICCONNECT_VISUAL_SIMILARITY_THRESHOLD", "0.97")
)


def _environment_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise RuntimeError(f"{name} must be a boolean value")


REJECT_POSSIBLE_SCREENSHOTS = _environment_bool(
    "CIVICCONNECT_REJECT_POSSIBLE_SCREENSHOTS", True
)
if not 0 <= PHASH_DUPLICATE_DISTANCE <= 64:
    raise RuntimeError("CIVICCONNECT_PHASH_DUPLICATE_DISTANCE must be between 0 and 64")
if not 0 < VISUAL_SIMILARITY_THRESHOLD <= 1:
    raise RuntimeError("CIVICCONNECT_VISUAL_SIMILARITY_THRESHOLD must be between 0 and 1")

# Categories available for complaints
CATEGORIES = [
    "Road & Pothole",
    "Streetlight",
    "Garbage & Sanitation",
    "Water Supply",
    "Drainage",
    "Public Safety",
    "Other",
]

# Status flow
STATUS_FLOW = [
    "Reported",
    "Verified",
    "In Progress",
    "Resolved",
]

def _visual_signature(rgb_pixels: np.ndarray) -> str:
    channels = []
    for channel in range(3):
        histogram, _ = np.histogram(
            rgb_pixels[:, :, channel], bins=16, range=(0, 256)
        )
        histogram = histogram.astype(np.float64)
        histogram /= max(1, histogram.sum())
        channels.extend(histogram.tolist())
    return json.dumps(channels, separators=(",", ":"))


def _visual_similarity(first: str, second: str) -> float:
    first_values = np.asarray(json.loads(first), dtype=np.float64)
    second_values = np.asarray(json.loads(second), dtype=np.float64)
    if first_values.shape != (48,) or second_values.shape != (48,):
        return 0.0
    channel_distances = [
        np.abs(first_values[offset:offset + 16] - second_values[offset:offset + 16]).sum()
        for offset in (0, 16, 32)
    ]
    return max(0.0, 1.0 - (sum(channel_distances) / 3) / 2)


def _analyze_image(contents: bytes) -> dict:
    try:
        with Image.open(io.BytesIO(contents)) as image:
            image_format = image.format
            width, height = image.size
            if image_format not in ALLOWED_IMAGE_FORMATS:
                raise HTTPException(
                    status_code=400,
                    detail="Upload a JPEG, PNG, or WebP image",
                )
            if width <= 0 or height <= 0 or width * height > MAX_IMAGE_PIXELS:
                raise HTTPException(
                    status_code=400,
                    detail="Image dimensions are too large",
                )
            image.verify()
        with Image.open(io.BytesIO(contents)) as image:
            metadata = {
                ExifTags.TAGS.get(tag, str(tag)): str(value)
                for tag, value in image.getexif().items()
            }
            image = ImageOps.exif_transpose(image).convert("RGB")
            width, height = image.size
            rgb_pixels = np.asarray(
                image.resize((128, 128), Image.Resampling.LANCZOS),
                dtype=np.uint8,
            )
            gray_pixels = np.asarray(
                image.convert("L").resize((256, 256), Image.Resampling.LANCZOS),
                dtype=np.float64,
            )
            phash_pixels = np.asarray(
                image.convert("L").resize((32, 32), Image.Resampling.LANCZOS),
                dtype=np.float64,
            )
    except HTTPException:
        raise
    except (
        UnidentifiedImageError,
        OSError,
        RuntimeError,
        SyntaxError,
        ValueError,
        EOFError,
        Image.DecompressionBombError,
    ) as error:
        raise HTTPException(
            status_code=400,
            detail="The uploaded file is not a valid image",
        ) from error

    size = 32
    indices = np.arange(size)
    basis = np.cos(
        np.pi * (2 * indices[:, None] + 1) * indices[None, :] / (2 * size)
    )
    basis[:, 0] *= 1 / np.sqrt(2)
    basis *= np.sqrt(2 / size)
    low_frequency = (basis.T @ phash_pixels @ basis)[:8, :8]
    median = np.median(low_frequency.flatten()[1:])
    fingerprint = 0
    for bit in low_frequency.flatten() > median:
        fingerprint = (fingerprint << 1) | int(bit)
    laplacian = (
        4 * gray_pixels[1:-1, 1:-1]
        - gray_pixels[:-2, 1:-1]
        - gray_pixels[2:, 1:-1]
        - gray_pixels[1:-1, :-2]
        - gray_pixels[1:-1, 2:]
    )
    gray_mean = float(gray_pixels.mean())
    gray_stddev = float(gray_pixels.std())
    blur_variance = float(laplacian.var())
    quality_issues = []
    if min(width, height) < MIN_IMAGE_DIMENSION:
        quality_issues.append(f"minimum dimension is {MIN_IMAGE_DIMENSION}px")
    if gray_stddev < 1:
        quality_issues.append("image appears blank")
    elif gray_mean < 8 and gray_stddev < 20:
        quality_issues.append("image is excessively dark")
    if blur_variance < 2:
        quality_issues.append("image appears excessively blurred")

    software = metadata.get("Software", "")
    description = metadata.get("ImageDescription", "")
    metadata_text = f"{software} {description}".lower()
    editing_terms = (
        "photoshop", "lightroom", "gimp", "snapseed", "picsart", "canva",
        "facetune", "image editor", "vsco",
    )
    screenshot_terms = (
        "screenshot", "screen capture", "snipping tool", "screen shot",
    )
    exif_datetime = (
        metadata.get("DateTimeOriginal")
        or metadata.get("DateTimeDigitized")
        or metadata.get("DateTime")
    )

    return {
        "file_type": image_format,
        "width": width,
        "height": height,
        "phash": f"{fingerprint:016x}",
        "visual_signature": _visual_signature(rgb_pixels),
        "quality_status": "failed" if quality_issues else "passed",
        "quality_details": "; ".join(quality_issues) or "No basic quality issue detected",
        "software": software[:255] or None,
        "make": metadata.get("Make", "")[:100] or None,
        "model": metadata.get("Model", "")[:100] or None,
        "metadata_datetime": exif_datetime[:64] if exif_datetime else None,
        "metadata_editing_flag": any(term in metadata_text for term in editing_terms),
        "screenshot_status": (
            "possible" if any(term in metadata_text for term in screenshot_terms)
            else "not_detected"
        ),
    }


def _image_path(photo_path: str, upload_dir: Path) -> Path:
    filename = Path(photo_path).name
    if photo_path != f"/uploads/{filename}":
        raise HTTPException(status_code=400, detail="Invalid uploaded image path")
    return upload_dir / filename


def _phash_distance(first: str, second: str) -> int:
    return (int(first, 16) ^ int(second, 16)).bit_count()


def _require_passed_verification(
    image_id: str,
    current_user: User,
    db: Session,
) -> ImageVerification:
    verification = db.query(ImageVerification).filter(
        ImageVerification.image_id == image_id
    ).first()
    if verification is None:
        raise HTTPException(status_code=400, detail="Verify an image before continuing")
    if verification.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="This image upload belongs to another account")
    try:
        result = json.loads(verification.verification_result)
    except (TypeError, json.JSONDecodeError) as error:
        raise HTTPException(
            status_code=400,
            detail="Image verification record is invalid",
        ) from error
    if (
        verification.verification_status != "passed"
        or verification.duplicate_status != "none"
        or verification.quality_status != "passed"
        or result.get("passed") is not True
        or result.get("duplicate_status") != "none"
        or result.get("quality_status") != "passed"
        or (
            REJECT_POSSIBLE_SCREENSHOTS
            and verification.screenshot_status == "possible"
        )
    ):
        raise HTTPException(
            status_code=403,
            detail="Image verification did not pass. Upload another image.",
        )
    if not verification.photo_path:
        raise HTTPException(status_code=400, detail="The verified image file is missing")
    upload_dir = Path(__file__).resolve().parents[3] / "uploads"
    image_path = _image_path(verification.photo_path, upload_dir)
    if not image_path.is_file():
        raise HTTPException(status_code=400, detail="The verified image file is missing")
    image_contents = image_path.read_bytes()
    if len(image_contents) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=400, detail="The verified image exceeds the size limit")
    image_hash = hashlib.sha256(image_contents).hexdigest()
    if image_hash != verification.sha256:
        raise HTTPException(status_code=400, detail="The uploaded image failed integrity validation")
    analysis = _analyze_image(image_contents)
    if analysis["phash"] != verification.phash:
        raise HTTPException(status_code=400, detail="The uploaded image failed integrity validation")
    expected_extension = "jpg" if analysis["file_type"] == "JPEG" else analysis["file_type"].lower()
    if image_path.suffix.lower() != f".{expected_extension}":
        raise HTTPException(status_code=400, detail="The uploaded image type does not match its file")

    return verification


@router.get("/", tags=["Issues"])
async def list_issues(
    status: str = None,
    category: str = None,
    search: str = None,
    page: int = 1,
    limit: int = 20,
    db: Session = Depends(get_db),
):
    """
    List all issues with optional filtering.
    """
    if page < 1 or limit < 1:
        raise HTTPException(
            status_code=400,
            detail="Page and limit must be positive",
        )

    query = db.query(Issue)

    if status:
        query = query.filter(Issue.current_status == status)
    if category:
        query = query.filter(Issue.category == category)
    if search:
        query = query.filter(
            or_(
                Issue.complaint_id.contains(search),
                Issue.title.contains(search),
            )
        )

    total = query.count()
    issues = (
        query.order_by(Issue.created_at.desc())
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )

    result = []
    for issue in issues:
        result.append(
            {
                "id": issue.id,
                "complaint_id": issue.complaint_id,
                "title": issue.title,
                "category": issue.category,
                "priority": issue.priority_level,
                "status": issue.current_status,
                "support_count": issue.support_count,
                "latitude": issue.latitude,
                "longitude": issue.longitude,
                "location_name": issue.location_name,
                "photo_path": f"/api/issues/{issue.complaint_id}/image" if issue.photo_path else None,
                "creator_role": issue.creator_role,
                "image_validation_status": issue.image_validation_status,
                "image_authenticity_status": issue.image_authenticity_status,
                "image_duplicate_type": issue.image_duplicate_type,
                "created_at": issue.created_at.isoformat() if issue.created_at else None,
            }
        )

    return {
        "issues": result,
        "total": total,
        "page": page,
        "pages": (total + limit - 1) // limit if total > 0 else 0,
    }


@router.get(
    "/stats",
    tags=["Issues"],
    dependencies=[Depends(get_current_admin)],
)
async def get_issue_stats(db: Session = Depends(get_db)):
    """Get statistics about all issues."""
    total = db.query(Issue).count()
    resolved = db.query(Issue).filter(Issue.current_status == "Resolved").count()
    active = total - resolved
    pending = db.query(Issue).filter(Issue.current_status.in_(["Reported", "Verified", "In Progress"])).count()

    issues = db.query(Issue).all()
    avg_priority = sum(issue.priority_score for issue in issues) / len(issues) if issues else 0

    return {
        "total_issues": total,
        "resolved_issues": resolved,
        "active_issues": active,
        "pending_issues": pending,
        "average_priority": round(avg_priority, 2),
        "resolution_rate": round((resolved / total * 100) if total > 0 else 0, 2),
    }


@router.get("/{issue_id}/image", tags=["Issues"])
async def get_issue_image(issue_id: str, db: Session = Depends(get_db)):
    """Serve a report image by complaint ID without exposing its content hash."""
    issue = db.query(Issue).filter(Issue.complaint_id == issue_id).first()
    if not issue or not issue.photo_path:
        raise HTTPException(status_code=404, detail="Report image not found")
    image_path = _image_path(
        issue.photo_path,
        Path(__file__).resolve().parents[3] / "uploads",
    )
    if not image_path.is_file():
        raise HTTPException(status_code=404, detail="Report image not found")
    return FileResponse(image_path)


@router.get("/{issue_id}", tags=["Issues"])
async def get_issue(issue_id: str, db: Session = Depends(get_db)):
    """
    Get details of a specific issue by complaint ID.
    """
    issue = db.query(Issue).filter(Issue.complaint_id == issue_id).first()
    if not issue:
        raise HTTPException(status_code=404, detail="Issue not found")

    issue.views_count += 1
    db.commit()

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
        "photo_path": f"/api/issues/{issue.complaint_id}/image" if issue.photo_path else None,
        "creator_role": issue.creator_role,
        "image_validation_status": issue.image_validation_status,
        "image_authenticity_status": issue.image_authenticity_status,
        "image_duplicate_type": issue.image_duplicate_type,
        "ai_suggestion": issue.ai_suggestion,
        "support_count": (
            db.query(func.count(IssueSupport.id))
            .filter(IssueSupport.issue_id == issue.id)
            .scalar()
            or 0
        ),
        "views_count": issue.views_count,
        "created_at": issue.created_at.isoformat() if issue.created_at else None,
        "updated_at": issue.updated_at.isoformat() if issue.updated_at else None,
        "updates": [
            {
                "id": u.id,
                "old_status": u.old_status,
                "new_status": u.new_status,
                "note": u.note,
                "created_at": u.created_at.isoformat() if u.created_at else None,
            }
            for u in updates
        ],
        "feedback": [
            {
                "id": f.id,
                "feedback_type": f.feedback_type,
                "comments": f.comments,
                "created_at": f.created_at.isoformat() if f.created_at else None,
            }
            for f in feedback
        ],
    }


@router.post(
    "/upload-photo",
    tags=["Issues"],
)
async def upload_issue_photo(
    file: UploadFile = File(...),
    current_user: User = Depends(get_authenticated_user),
    db: Session = Depends(get_db),
):
    """Persist a per-upload verification result before allowing the report flow."""
    contents = await file.read(MAX_IMAGE_BYTES + 1)
    if len(contents) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image must be 8 MB or smaller")

    image_hash = hashlib.sha256(contents).hexdigest()
    image_id = f"CC-IMG-{datetime.now(timezone.utc).year}-{secrets.token_hex(4).upper()}"
    try:
        analysis = _analyze_image(contents)
    except HTTPException as error:
        result = {
            "passed": False,
            "reason": error.detail,
            "duplicate_status": "unknown",
            "quality_status": "failed",
        }
        db.add(
            ImageVerification(
                image_id=image_id,
                user_id=current_user.id,
                sha256=image_hash,
                file_size=len(contents),
                verification_status="failed",
                duplicate_status="unknown",
                quality_status="failed",
                quality_details=str(error.detail)[:255],
                screenshot_status="unknown",
                verification_score=0,
                verification_result=json.dumps(result),
            )
        )
        db.commit()
        return {
            "image_id": image_id,
            "file_valid": False,
            "verification_status": "failed",
            "duplicate_status": "unknown",
            "quality_status": "failed",
            "can_continue": False,
            "message": str(error.detail),
        }

    extension = "jpg" if analysis["file_type"] == "JPEG" else analysis["file_type"].lower()
    filename = f"{image_hash}.{extension}"
    upload_dir = Path(__file__).resolve().parents[3] / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    image_path = upload_dir / filename
    existing_file = image_path.exists()

    if existing_file and hashlib.sha256(image_path.read_bytes()).hexdigest() != image_hash:
        raise HTTPException(status_code=500, detail="Existing image file failed its integrity check")
    if not existing_file:
        image_path.write_bytes(contents)

    fingerprint = db.query(ImageFingerprint).filter(
        ImageFingerprint.sha256 == image_hash
    ).first()
    matching_issue = db.query(Issue).filter(Issue.image_sha256 == image_hash).first()
    exact_duplicate = existing_file or fingerprint is not None or matching_issue is not None
    candidates = {}
    for existing in db.query(ImageFingerprint).all():
        if existing.sha256 != image_hash:
            candidates[existing.sha256] = (
                existing.phash,
                existing.visual_signature,
            )
    for issue in db.query(Issue).filter(Issue.image_sha256.isnot(None)).all():
        if issue.image_sha256 != image_hash:
            candidates[issue.image_sha256] = (
                issue.image_phash,
                issue.image_visual_signature,
            )

    closest_hash = None
    closest_score = None
    similar_duplicate = False
    for candidate_hash, (candidate_phash, candidate_signature) in candidates.items():
        if not candidate_phash:
            continue
        distance = _phash_distance(analysis["phash"], candidate_phash)
        phash_similarity = 1 - distance / 64
        content_similarity = (
            _visual_similarity(analysis["visual_signature"], candidate_signature)
            if candidate_signature
            else 0
        )
        score = max(phash_similarity, content_similarity)
        if closest_score is None or score > closest_score:
            closest_hash = candidate_hash
            closest_score = score
        if distance <= PHASH_DUPLICATE_DISTANCE or (
            content_similarity >= VISUAL_SIMILARITY_THRESHOLD
            and distance <= PHASH_DUPLICATE_DISTANCE + 4
        ):
            similar_duplicate = True

    duplicate_status = (
        "exact" if exact_duplicate else "similar" if similar_duplicate else "none"
    )
    duplicate_of_sha256 = (
        image_hash
        if exact_duplicate
        else closest_hash if similar_duplicate else None
    )
    screenshot_blocked = (
        REJECT_POSSIBLE_SCREENSHOTS and analysis["screenshot_status"] == "possible"
    )
    passed = (
        duplicate_status == "none"
        and analysis["quality_status"] == "passed"
        and not screenshot_blocked
    )

    if duplicate_status == "exact":
        message = (
            "Duplicate Image Detected. This exact image has already been submitted. "
            "Please upload a different image."
        )
    elif duplicate_status == "similar":
        message = (
            "Similar Image Detected. This image appears to match an existing report. "
            "Please upload a different image."
        )
    elif analysis["quality_status"] != "passed":
        message = (
            "Image Quality Too Low. Please upload a clearer photograph. "
            + analysis["quality_details"]
        )
    elif screenshot_blocked:
        message = (
            "Possible Screenshot Detected. Please upload the original photograph if available."
        )
    else:
        message = (
            "Image verified. It passed required checks and appears to be unique "
            "within CivicConnect."
        )
        if analysis["screenshot_status"] == "possible":
            message += " A possible screenshot was noted for admin review."

    duplicate_attempt_count = db.query(ImageVerification).filter(
        ImageVerification.user_id == current_user.id,
        ImageVerification.duplicate_status.in_(("exact", "similar")),
    ).count() + (1 if duplicate_status in {"exact", "similar"} else 0)
    verification_score = sum(
        (
            1,
            int(duplicate_status == "none"),
            int(analysis["quality_status"] == "passed"),
            int(not screenshot_blocked),
        )
    ) / 4
    result = {
        "passed": passed,
        "duplicate_status": duplicate_status,
        "quality_status": analysis["quality_status"],
        "screenshot_status": analysis["screenshot_status"],
        "message": message,
    }

    if fingerprint is None:
        fingerprint = ImageFingerprint(
            sha256=image_hash,
            phash=analysis["phash"],
            photo_path=f"/uploads/{filename}",
            uploaded_by_id=current_user.id,
            validation_status="Passed required checks" if passed else message[:80],
            authenticity_status="unknown",
            duplicate_type=duplicate_status if duplicate_status != "none" else None,
            duplicate_of_sha256=duplicate_of_sha256,
            visual_signature=analysis["visual_signature"],
        )
        db.add(fingerprint)
    db.add(
        ImageVerification(
            image_id=image_id,
            user_id=current_user.id,
            sha256=image_hash,
            phash=analysis["phash"],
            photo_path=f"/uploads/{filename}",
            file_type=analysis["file_type"],
            file_size=len(contents),
            width=analysis["width"],
            height=analysis["height"],
            verification_status="passed" if passed else "failed",
            duplicate_status=duplicate_status,
            duplicate_of_sha256=duplicate_of_sha256,
            similarity_score=closest_score,
            quality_status=analysis["quality_status"],
            quality_details=analysis["quality_details"][:255],
            metadata_software=analysis["software"],
            metadata_make=analysis["make"],
            metadata_model=analysis["model"],
            metadata_datetime=analysis["metadata_datetime"],
            metadata_editing_flag=analysis["metadata_editing_flag"],
            screenshot_status=analysis["screenshot_status"],
            ai_detection_result="unavailable",
            manipulation_result="unavailable",
            relevance_result="unavailable",
            verification_score=verification_score,
            verification_result=json.dumps(result),
            repeated_duplicate_count=duplicate_attempt_count,
            suspicious_activity=duplicate_attempt_count >= 3,
        )
    )
    db.commit()

    return {
        "image_id": image_id,
        "file_valid": True,
        "verification_status": "passed" if passed else "failed",
        "duplicate_status": duplicate_status,
        "quality_status": analysis["quality_status"],
        "screenshot_status": analysis["screenshot_status"],
        "can_continue": passed,
        "message": message,
    }


@router.post("/verify-photo", tags=["Issues"])
async def verify_photo_for_location(
    image_id: str,
    current_user: User = Depends(get_authenticated_user),
    db: Session = Depends(get_db),
):
    """Confirm persisted server verification before revealing the location step."""
    verification = _require_passed_verification(image_id, current_user, db)
    return {
        "image_id": verification.image_id,
        "verification_status": verification.verification_status,
        "can_continue": True,
    }


@router.post("/select-location", tags=["Issues"])
async def select_issue_location(
    image_id: str,
    latitude: float,
    longitude: float,
    location_name: Optional[str] = None,
    current_user: User = Depends(get_authenticated_user),
    db: Session = Depends(get_db),
):
    """Persist map selection for a verified image before report details are shown."""
    verification = _require_passed_verification(image_id, current_user, db)
    if (
        not math.isfinite(latitude)
        or not math.isfinite(longitude)
        or not -90 <= latitude <= 90
        or not -180 <= longitude <= 180
    ):
        raise HTTPException(status_code=400, detail="Selected map location is invalid")
    verification.location_latitude = latitude
    verification.location_longitude = longitude
    verification.location_name = (location_name or "").strip()[:100] or None
    verification.location_selected_at = datetime.now(timezone.utc)
    db.commit()
    return {"image_id": image_id, "location_selected": True}


@router.post("/", tags=["Issues"])
async def create_issue(
    title: str,
    category: str,
    description: str,
    image_id: str,
    creator_id: Optional[int] = None,
    location_name: str = None,
    address: str = None,
    ai_suggestion: str = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_authenticated_user),
):
    """Create an issue on behalf of the authenticated user."""
    if category not in CATEGORIES:
        raise HTTPException(status_code=400, detail="Invalid category")
    if not title.strip() or len(title) > 150:
        raise HTTPException(
            status_code=400,
            detail="Title must contain 1 to 150 characters",
        )
    if not description.strip() or len(description) > 2000:
        raise HTTPException(
            status_code=400,
            detail="Description must contain 1 to 2000 characters",
        )
    if creator_id is not None and creator_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="Reports can only be submitted for the authenticated user",
        )

    verification = _require_passed_verification(image_id, current_user, db)
    if (
        verification.location_selected_at is None
        or verification.location_latitude is None
        or verification.location_longitude is None
    ):
        raise HTTPException(
            status_code=403,
            detail="Select a location on the map before submitting the report",
        )
    if verification.report_id is not None or db.query(Issue.id).filter(
        Issue.image_id == image_id
    ).first():
        raise HTTPException(
            status_code=409,
            detail="This verified image has already been used for a report",
        )
    image_fingerprint = db.query(ImageFingerprint).filter(
        ImageFingerprint.sha256 == verification.sha256
    ).first()
    if image_fingerprint is None:
        raise HTTPException(
            status_code=500,
            detail="The verified image fingerprint is missing",
        )

    complaint_id = generate_complaint_id(db)
    department = get_department_for_category(db, category)

    issue = Issue(
        complaint_id=complaint_id,
        creator_id=current_user.id,
        creator_role=current_user.role,
        category=category,
        title=title,
        description=description,
        latitude=verification.location_latitude,
        longitude=verification.location_longitude,
        location_name=(location_name or verification.location_name),
        address=address,
        priority_score=0,
        priority_level="Low",
        severity="Medium",
        current_status="Reported",
        department_id=department.id,
        photo_path=verification.photo_path,
        image_id=verification.image_id,
        image_validation_status="Passed required checks; appears unique",
        image_authenticity_status="unknown",
        image_duplicate_type="none",
        image_sha256=verification.sha256,
        image_phash=verification.phash,
        image_visual_signature=image_fingerprint.visual_signature,
        ai_suggestion=ai_suggestion,
        support_count=0,
        views_count=0,
        reported_count=1,
    )
    update_issue_priority(issue, 0)

    db.add(issue)
    try:
        db.flush()
        verification.report_id = issue.id
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if db.query(Issue.id).filter(Issue.image_id == image_id).first():
            raise HTTPException(
                status_code=409,
                detail="This verified image has already been used for a report",
            ) from error
        raise
    db.refresh(issue)

    return {
        "message": "Issue created",
        "complaint_id": issue.complaint_id,
        "creator_role": issue.creator_role,
        "image_validation_status": issue.image_validation_status,
        "image_authenticity_status": issue.image_authenticity_status,
        "image_id": issue.image_id,
    }

