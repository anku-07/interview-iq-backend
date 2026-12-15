from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

InterviewStatus = Literal["pending", "in_progress", "completed"]


class InterviewSetup(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    duration: Literal[5, 10, 15, 20, 30]


class ResumeMetadata(BaseModel):
    filename: str | None
    content_type: str
    size: int


class InterviewSession(InterviewSetup):
    interview_id: UUID
    session_token: str
    status: InterviewStatus
    resume: ResumeMetadata
    created_at: datetime


class InterviewSetupResponse(BaseModel):
    success: Literal[True]
    message: str
    data: InterviewSession
