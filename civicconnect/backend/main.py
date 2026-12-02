"""
CivicConnect - Main FastAPI Application
Entry point for the backend server.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pathlib import Path
from .db.database import init_db
from .routers import auth, issues, support, admin, map as map_router, analytics, notifications


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


# Create the FastAPI application
app = FastAPI(
    title="CivicConnect API",
    description="AI-Enabled Crowdsourced Civic Issue Reporting and Resolution System",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS middleware for frontend access
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins for development
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files and frontend from the project root.
project_root = Path(__file__).resolve().parents[2]
frontend_dir = project_root / "frontend"
static_dir = project_root / "uploads"
static_dir.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=static_dir), name="uploads")

# Serve frontend on a dedicated route (for production-like behavior)
@app.get("/")
async def root():
    """Serve the main landing page."""
    return FileResponse(frontend_dir / "index.html")

# Include routers
app.include_router(auth.router, prefix="/api/auth", tags=["Authentication"])
app.include_router(issues.router, prefix="/api/issues", tags=["Issues"])
app.include_router(support.router, prefix="/api/support", tags=["Support"])
app.include_router(admin.router, prefix="/api/admin", tags=["Admin"])
app.include_router(map_router.router, prefix="/api/map", tags=["Map"])
app.include_router(analytics.router, prefix="/api/analytics", tags=["Analytics"])
app.include_router(notifications.router, prefix="/api/notifications", tags=["Notifications"])

# Health check endpoint
@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "message": "CivicConnect API is running"}

# Root endpoint for serving frontend (catch-all for SPA)
@app.get("/{full_path:path}")
async def serve_frontend(full_path: str):
    """Serve the frontend for any path (for client-side routing)."""
    file_path = frontend_dir / full_path
    if file_path.exists() and file_path.is_file():
        return FileResponse(file_path)
    return FileResponse(frontend_dir / "index.html")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
