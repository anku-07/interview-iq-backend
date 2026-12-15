import hashlib
import secrets
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import UploadFile

from app.repositories.interview_repository import create_interview
from app.schemas.interview import InterviewSession, InterviewSetup
from app.utils.file_validator import validate_resume


async def setup_interview_service(
    name: str, email: str, duration: int, resume: UploadFile
) -> InterviewSession:
    payload = InterviewSetup(
        name=name,
        email=email,
        duration=duration,
    )

    resume_data = await validate_resume(resume)

    session_token = secrets.token_urlsafe(32)
    session_token_hash = hashlib.sha256(session_token.encode("utf-8")).hexdigest()
    now = datetime.now(UTC)

    session_fields = {
        **payload.model_dump(),
        "interview_id": str(uuid4()),
        "resume": resume_data,
        "status": "pending",
        "created_at": now,
    }
    session = InterviewSession(**session_fields, session_token=session_token)

    document = {
        **session_fields,
        "session_token_hash": session_token_hash,
        "questions": [],
        "answers": [],
        "feedback": None,
        "started_at": None,
        "completed_at": None,
        "updated_at": now,
    }
    await create_interview(document)
    return session
