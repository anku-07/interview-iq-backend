from app.repositories.interview_repository import list_admin_interviews
from app.schemas.admin import AdminInterview, AdminInterviewCounts, AdminInterviewPage
from app.schemas.interview import InterviewStatus

PAGE_SIZE = 12


async def get_admin_interviews(
    *, search: str, status: InterviewStatus | None, page: int
) -> AdminInterviewPage:
    records, counts, matched = await list_admin_interviews(
        search=search.strip(), status=status, offset=(page - 1) * PAGE_SIZE, limit=PAGE_SIZE
    )
    return AdminInterviewPage(
        counts=AdminInterviewCounts(
            total=sum(counts.values()),
            pending=counts.get("pending", 0),
            in_progress=counts.get("in_progress", 0),
            completed=counts.get("completed", 0),
        ),
        items=[AdminInterview.model_validate(record) for record in records],
        matched=matched,
        page=page,
        page_size=PAGE_SIZE,
    )
