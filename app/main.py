from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.api.v1.interview import router as interview_router
from app.core.config import APP_NAME, APP_VERSION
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


app.include_router(interview_router)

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
