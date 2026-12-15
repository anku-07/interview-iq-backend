from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import ValidationError
from pymongo.errors import PyMongoError

from app.schemas.interview import (
    InterviewDetails,
    InterviewResponse,
    InterviewSessionVerification,
    InterviewSetupResponse,
    InterviewStart,
)
from app.services.interview_service import (
    InterviewStartConflict,
    InvalidInterviewSession,
    get_interview_details_service,
    setup_interview_service,
    start_interview_service,
    verify_interview_session_service,
)

router = APIRouter(prefix="/api/v1/interviews", tags=["Interviews"])
SessionCredentials = Annotated[
    HTTPAuthorizationCredentials, Depends(HTTPBearer(scheme_name="InterviewSessionToken"))
]

SERVICE_UNAVAILABLE = "Interview service is temporarily unavailable"
SESSION_ERRORS = {
    401: {"description": "Missing, invalid, or expired interview session"},
    503: {"description": SERVICE_UNAVAILABLE},
}


@contextmanager
def _translate_interview_errors() -> Iterator[None]:
    try:
        yield
    except InvalidInterviewSession:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired interview session",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    except InterviewStartConflict as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(error)
        ) from None
    except PyMongoError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=SERVICE_UNAVAILABLE,
        ) from None


@router.post(
    "/setup",
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"description": "Invalid PDF resume"},
        413: {"description": "Resume exceeds 5 MiB"},
        503: {"description": SERVICE_UNAVAILABLE},
    },
)
async def setup_interview(
    response: Response,
    name: str = Form(...),
    email: str = Form(...),
    duration: int = Form(...),
    resume: UploadFile = File(...),
) -> InterviewSetupResponse:
    try:
        with _translate_interview_errors():
            data = await setup_interview_service(
                name=name,
                email=email,
                duration=duration,
                resume=resume,
            )
    except ValidationError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=error.errors(
                include_context=False, include_input=False, include_url=False
            ),
        ) from None
    response.headers["Cache-Control"] = "no-store"
    return InterviewSetupResponse(
        success=True,
        message="Interview session created successfully",
        data=data,
    )


@router.get("/{interview_id}", responses=SESSION_ERRORS)
async def get_interview_details(
    interview_id: UUID, credentials: SessionCredentials
) -> InterviewResponse[InterviewDetails]:
    with _translate_interview_errors():
        data = await get_interview_details_service(interview_id, credentials.credentials)
    return InterviewResponse[InterviewDetails](
        success=True, message="Interview details fetched successfully", data=data
    )


@router.post("/{interview_id}/verify", responses=SESSION_ERRORS)
async def verify_interview_session(
    interview_id: UUID, credentials: SessionCredentials
) -> InterviewResponse[InterviewSessionVerification]:
    with _translate_interview_errors():
        data = await verify_interview_session_service(interview_id, credentials.credentials)
    return InterviewResponse[InterviewSessionVerification](
        success=True, message="Interview session is valid", data=data
    )


@router.post(
    "/{interview_id}/start",
    responses={**SESSION_ERRORS, 409: {"description": "Interview cannot be started"}},
)
async def start_interview(
    interview_id: UUID, credentials: SessionCredentials
) -> InterviewResponse[InterviewStart]:
    with _translate_interview_errors():
        data = await start_interview_service(interview_id, credentials.credentials)
    return InterviewResponse[InterviewStart](
        success=True, message="Interview started successfully", data=data
    )
