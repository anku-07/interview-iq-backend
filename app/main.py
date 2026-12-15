from fastapi import FastAPI, HTTPException, Form, File, UploadFile
from pydantic import BaseModel, EmailStr, Field
from typing import Literal

app = FastAPI(
    title="Interview IQ API",
    description="Backend API for Interview IQ",
    version="1.0.0",
)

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


class InterviewSetup(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    duration: Literal[5, 10, 15, 20, 30]


@app.post("/api/v1/interviews/setup", status_code=201)
async def setup_interview(
    name: str = Form(...),
    email: str = Form(...),
    duration: int = Form(...),
    resume: UploadFile = File(...),
):
    try:
        payload = InterviewSetup(name=name, email=email, duration=duration)

    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=error.errors(include_context=False, include_url=False),
        )
    # Step 2: Validate file type
    if resume.content_type != "application/pdf":
        raise HTTPException(status_code=400, detail="Only PDF files are allowed")

    # Step 3: Read resume
    file_content = await resume.read(MAX_FILE_SIZE + 1)

    # Step 4: Validate file size
    if len(file_content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="File size must not exceed 5 MB")

    # Step 5: Validate PDF signature
    if not file_content.startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="Invalid PDF file")

    # Step 6: Return response
    return {
        "success": True,
        "message": "Interview setup validated successfully",
        "data": {
            "name": payload.name,
            "email": payload.email,
            "duration": payload.duration,
            "resume": {
                "filename": resume.filename,
                "content_type": resume.content_type,
                "size": len(file_content),
            },
        },
    }
