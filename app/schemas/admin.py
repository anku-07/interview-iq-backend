from datetime import datetime

from pydantic import AwareDatetime, BaseModel, field_validator

from app.schemas.interview import InterviewDetails
from app.utils.dates import as_utc


class AdminInterview(InterviewDetails):
    started_at: AwareDatetime | None = None
    ends_at: AwareDatetime | None = None
    completed_at: AwareDatetime | None = None
    session_expires_at: AwareDatetime | None = None

    @field_validator(
        "created_at", "started_at", "ends_at", "completed_at", "session_expires_at",
        mode="before",
    )
    @classmethod
    def normalize_datetime(cls, value: datetime | None) -> datetime | None:
        return as_utc(value) if isinstance(value, datetime) else value


class AdminInterviewCounts(BaseModel):
    total: int
    pending: int
    in_progress: int
    completed: int


class AdminInterviewPage(BaseModel):
    counts: AdminInterviewCounts
    items: list[AdminInterview]
    matched: int
    page: int
    page_size: int
