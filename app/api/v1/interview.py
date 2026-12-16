from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.security import APIKeyCookie
from pydantic import ValidationError
from pymongo.errors import PyMongoError

from app.core.config import CORS_ALLOWED_ORIGINS, INTERVIEW_COOKIE_DOMAIN, INTERVIEW_COOKIE_SECURE
from app.schemas.interview import (
    InterviewDetails,
    InterviewResponse,
    InterviewSessionVerification,
    InterviewSetupResponse,
    InterviewStart,
)
from app.services.interview_service import (
    AuthenticatedInterview,
    InterviewStartConflict,
    InvalidInterviewSession,
    authenticate_interview_session,
    get_interview_details_service,
    setup_interview_service,
    start_interview_service,
    verify_interview_session_service,
)

router = APIRouter(prefix="/api/v1/interviews", tags=["Interviews"])
INTERVIEW_SESSION_COOKIE = "interview_session"
INTERVIEW_ID_COOKIE = "interview_id"
session_cookie = APIKeyCookie(
    name=INTERVIEW_SESSION_COOKIE,
    scheme_name="InterviewSessionCookie",
    description="Set by interview setup along with the required interview_id cookie.",
    auto_error=False,
)

NO_STORE = {"Cache-Control": "no-store"}
SERVICE_UNAVAILABLE = "Interview service is temporarily unavailable"
UNTRUSTED_ORIGIN = "Untrusted request origin"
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
            detail="Missing, invalid, or expired interview session",
            headers=NO_STORE,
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


def _require_trusted_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin is None:
        try:
            referer = urlsplit(request.headers.get("referer", ""))
            if referer.scheme in {"http", "https"} and referer.netloc:
                origin = f"{referer.scheme}://{referer.netloc}"
        except ValueError:
            origin = None

    if origin == "null" or origin not in CORS_ALLOWED_ORIGINS:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=UNTRUSTED_ORIGIN,
            headers=NO_STORE,
        )


async def require_interview_session(
    interview_id: UUID,
    request: Request,
    response: Response,
    session_token: Annotated[str | None, Depends(session_cookie)],
) -> AuthenticatedInterview:
    with _translate_interview_errors():
        if not session_token or request.cookies.get(INTERVIEW_ID_COOKIE) != str(interview_id):
            raise InvalidInterviewSession
        session = await authenticate_interview_session(interview_id, session_token)

    response.headers.update(NO_STORE)
    return session


InterviewAuthentication = Annotated[AuthenticatedInterview, Depends(require_interview_session)]


@router.post(
    "/setup",
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"description": "Invalid PDF resume"},
        403: {"description": UNTRUSTED_ORIGIN},
        413: {"description": "Resume exceeds 5 MiB"},
        503: {"description": SERVICE_UNAVAILABLE},
    },
)
async def setup_interview(
    request: Request,
    response: Response,
    name: str = Form(...),
    email: str = Form(...),
    duration: int = Form(...),
    resume: UploadFile = File(...),
) -> InterviewSetupResponse:
    _require_trusted_origin(request)
    try:
        with _translate_interview_errors():
            data, session_token = await setup_interview_service(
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

    secure = INTERVIEW_COOKIE_SECURE or request.url.scheme == "https"
    for cookie_name, value in (
        (INTERVIEW_SESSION_COOKIE, session_token.get_secret_value()),
        (INTERVIEW_ID_COOKIE, str(data.interview_id)),
    ):
        response.set_cookie(
            key=cookie_name,
            value=value,
            expires=data.session_expires_at,
            path="/",
            domain=INTERVIEW_COOKIE_DOMAIN,
            secure=secure,
            httponly=True,
            samesite="lax",
        )

    response.headers.update(NO_STORE)
    return InterviewSetupResponse(
        success=True,
        message="Interview session created successfully",
        data=data,
    )


@router.get("/{interview_id}", responses=SESSION_ERRORS)
async def get_interview_details(
    session: InterviewAuthentication,
) -> InterviewResponse[InterviewDetails]:
    data = get_interview_details_service(session)
    return InterviewResponse[InterviewDetails](
        success=True, message="Interview details fetched successfully", data=data
    )


@router.post("/{interview_id}/verify", responses=SESSION_ERRORS)
async def verify_interview_session(
    session: InterviewAuthentication,
) -> InterviewResponse[InterviewSessionVerification]:
    data = verify_interview_session_service(session)
    return InterviewResponse[InterviewSessionVerification](
        success=True, message="Interview session is valid", data=data
    )


@router.post(
    "/{interview_id}/start",
    responses={
        **SESSION_ERRORS,
        403: {"description": UNTRUSTED_ORIGIN},
        409: {"description": "Interview cannot be started"},
    },
)
async def start_interview(
    request: Request,
    session: InterviewAuthentication,
) -> InterviewResponse[InterviewStart]:
    _require_trusted_origin(request)
    with _translate_interview_errors():
        data = await start_interview_service(session)
    return InterviewResponse[InterviewStart](
        success=True, message="Interview started successfully", data=data
    )
