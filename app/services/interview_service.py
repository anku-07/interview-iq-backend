import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from fastapi import UploadFile

from app.core.config import SESSION_EXPIRY_HOURS
from app.repositories.interview_repository import (
    create_interview,
    find_interview,
    start_pending_interview,
)
from app.schemas.interview import (
    InterviewDetails,
    InterviewSession,
    InterviewSessionVerification,
    InterviewSetup,
    InterviewStart,
)
from app.utils.file_validator import validate_resume


class InvalidInterviewSession(Exception):
    pass


class InterviewStartConflict(Exception):
    pass


def _hash_session_token(session_token: str) -> str:
    return hashlib.sha256(session_token.encode("utf-8")).hexdigest()


def _mongo_timestamp_now() -> datetime:
    now = datetime.now(UTC)
    return now.replace(microsecond=now.microsecond // 1000 * 1000)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _optional_utc(value: datetime | None) -> datetime | None:
    return _as_utc(value) if value is not None else None


async def _get_verified_interview(
    interview_id: UUID, session_token: str
) -> tuple[dict[str, Any], datetime]:
    interview = await find_interview(interview_id)
    if interview is None:
        raise InvalidInterviewSession

    stored_hash = interview.get("session_token_hash")
    if not isinstance(stored_hash, str) or not secrets.compare_digest(
        _hash_session_token(session_token).encode("ascii"), stored_hash.encode("utf-8")
    ):
        raise InvalidInterviewSession

    expiration = interview.get("session_expires_at")
    if not isinstance(expiration, datetime):
        raise InvalidInterviewSession

    expires_at = _as_utc(expiration)
    if expires_at <= datetime.now(UTC):
        raise InvalidInterviewSession

    return interview, expires_at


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
    now = _mongo_timestamp_now()

    session_fields = {
        **payload.model_dump(),
        "interview_id": str(uuid4()),
        "resume": resume_data,
        "status": "pending",
        "created_at": now,
        "session_expires_at": now + timedelta(hours=SESSION_EXPIRY_HOURS),
    }
    session = InterviewSession(**session_fields, session_token=session_token)

    document = {
        **session_fields,
        "session_token_hash": _hash_session_token(session_token),
        "questions": [],
        "answers": [],
        "feedback": None,
        "started_at": None,
        "ends_at": None,
        "completed_at": None,
        "updated_at": now,
    }
    await create_interview(document)
    return session


async def get_interview_details_service(
    interview_id: UUID, session_token: str
) -> InterviewDetails:
    interview, _ = await _get_verified_interview(interview_id, session_token)
    return InterviewDetails(
        interview_id=interview_id,
        name=interview["name"],
        email=interview["email"],
        duration=interview["duration"],
        status=interview["status"],
        resume=interview["resume"],
        created_at=_as_utc(interview["created_at"]),
        started_at=_optional_utc(interview.get("started_at")),
        ends_at=_optional_utc(interview.get("ends_at")),
        completed_at=_optional_utc(interview.get("completed_at")),
    )


async def verify_interview_session_service(
    interview_id: UUID, session_token: str
) -> InterviewSessionVerification:
    interview, expires_at = await _get_verified_interview(interview_id, session_token)
    return InterviewSessionVerification(
        interview_id=interview_id,
        is_valid=True,
        status=interview["status"],
        session_expires_at=expires_at,
    )


async def start_interview_service(
    interview_id: UUID, session_token: str
) -> InterviewStart:
    interview, expires_at = await _get_verified_interview(interview_id, session_token)
    if interview["status"] != "pending":
        raise InterviewStartConflict("Only pending interviews can be started")

    started_at = _mongo_timestamp_now()
    ends_at = started_at + timedelta(minutes=interview["duration"])
    if ends_at > expires_at:
        raise InterviewStartConflict("Interview session will expire before the interview ends")

    updated = await start_pending_interview(
        interview_id,
        session_token_hash=interview["session_token_hash"],
        started_at=started_at,
        ends_at=ends_at,
    )
    if updated is None:
        raise InterviewStartConflict("Interview is no longer eligible to start")

    return InterviewStart(
        interview_id=interview_id,
        status=updated["status"],
        duration=updated["duration"],
        started_at=_as_utc(updated["started_at"]),
        ends_at=_as_utc(updated["ends_at"]),
        server_time=datetime.now(UTC),
    )
