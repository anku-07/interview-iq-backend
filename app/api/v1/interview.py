from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile, status
from pydantic import ValidationError
from pymongo.errors import PyMongoError

from app.schemas.interview import InterviewSetupResponse
from app.services.interview_service import setup_interview_service

router = APIRouter(prefix="/api/v1/interviews", tags=["Interviews"])


@router.post("/setup", status_code=status.HTTP_201_CREATED)
async def setup_interview(
    response: Response,
    name: str = Form(...),
    email: str = Form(...),
    duration: int = Form(...),
    resume: UploadFile = File(...),
) -> InterviewSetupResponse:
    try:
        data = await setup_interview_service(
            name=name,
            email=email,
            duration=duration,
            resume=resume,
        )

    except ValidationError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=error.errors(
                include_context=False, include_input=False, include_url=False
            ),
        ) from None
    except PyMongoError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Interview service is temporarily unavailable",
        ) from None

    response.headers["Cache-Control"] = "no-store"
    return InterviewSetupResponse(
        success=True,
        message="Interview session created successfully",
        data=data,
    )
