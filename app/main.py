from fastapi import FastAPI

app = FastAPI(
    title="Interview IQ API",
    description="Backend API for Interview IQ",
    version="1.0.0",
)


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
