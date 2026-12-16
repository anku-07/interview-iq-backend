from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.admin import ADMIN_WEB_ROOT, router as admin_router
from app.api.v1.interview import router as interview_router
from app.core.config import APP_NAME, APP_VERSION, CORS_ALLOWED_ORIGINS
from app.database.connection import connect_database, disconnect_database


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        await connect_database()
        yield
    finally:
        await disconnect_database()


app = FastAPI(
    title=APP_NAME,
    description="Backend API for Interview IQ",
    version=APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)


app.include_router(interview_router)
app.include_router(admin_router)
app.mount("/admin/assets", StaticFiles(directory=ADMIN_WEB_ROOT / "assets"), name="admin_assets")

MAX_FILE_SIZE = 5 * 1024 * 1024


@app.get("/")
def root():
    return {"success": True, "message": "Welcome to Interview IQ API"}


@app.get("/health")
def health_check():
    return {
        "success": True,
        "status": "healthy",
        "service": "interview-iq-backend",
        "version": "1.0.0",
    }
