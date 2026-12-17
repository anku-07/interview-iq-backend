from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, EmailStr, Field

InterviewDuration = Literal[5, 10, 15, 20, 30]
InterviewStatus = Literal["pending", "in_progress", "completed"]


class InterviewSetup(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    duration: InterviewDuration


class ResumeMetadata(BaseModel):
    filename: str | None
    content_type: str
    size: int


class InterviewSummary(InterviewSetup):
    interview_id: UUID
    status: InterviewStatus
    resume: ResumeMetadata
    created_at: AwareDatetime


class InterviewSession(InterviewSummary):
    session_expires_at: AwareDatetime


class InterviewDetails(InterviewSummary):
    started_at: AwareDatetime | None
    ends_at: AwareDatetime | None
    completed_at: AwareDatetime | None
    server_time: AwareDatetime


class InterviewSessionVerification(BaseModel):
    interview_id: UUID
    is_valid: Literal[True]
    status: InterviewStatus
    session_expires_at: AwareDatetime


class InterviewStart(BaseModel):
    interview_id: UUID
    status: Literal["in_progress"]
    duration: InterviewDuration
    started_at: AwareDatetime
    ends_at: AwareDatetime
    server_time: AwareDatetime


class InterviewResponse[Data](BaseModel):
    success: Literal[True]
    message: str
    data: Data


class InterviewSetupResponse(InterviewResponse[InterviewSession]):
    pass
