from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from pymongo.errors import PyMongoError

from app.schemas.admin import AdminInterviewPage
from app.schemas.interview import InterviewStatus
from app.services.admin_auth_service import (
    ADMIN_SESSION_LIFETIME,
    admin_auth_configured,
    authenticate_admin,
    revoke_admin_session,
    verify_admin_session,
)
from app.services.admin_service import get_admin_interviews

ADMIN_WEB_ROOT = Path(__file__).resolve().parents[1] / "admin_web"
ADMIN_SESSION_COOKIE = "interview_iq_admin"
NO_STORE = {"Cache-Control": "no-store"}
ADMIN_HTML_HEADERS = {
    **NO_STORE,
    "Content-Security-Policy": "default-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
}


def _require_admin_configuration() -> None:
    if not admin_auth_configured():
        raise HTTPException(status_code=503, detail="Admin access is not configured")


def _require_same_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin is None:
        try:
            referer = urlsplit(request.headers.get("referer", ""))
            origin = f"{referer.scheme}://{referer.netloc}"
        except ValueError:
            origin = ""
    if origin != f"{request.url.scheme}://{request.url.netloc}":
        raise HTTPException(
            status_code=403, detail="Cross-origin admin request rejected", headers=NO_STORE
        )


def _session_cookie_path(request: Request) -> str:
    return request.scope.get("root_path", "").rstrip("/") + "/admin/"


@contextmanager
def _handle_session_service_failure() -> Iterator[None]:
    try:
        yield
    except PyMongoError:
        raise HTTPException(
            status_code=503, detail="Admin sign-in is temporarily unavailable", headers=NO_STORE
        ) from None


async def _is_admin_signed_in(request: Request) -> bool:
    with _handle_session_service_failure():
        return await verify_admin_session(request.cookies.get(ADMIN_SESSION_COOKIE))


async def require_admin(request: Request) -> None:
    _require_admin_configuration()
    if not await _is_admin_signed_in(request):
        raise HTTPException(status_code=401, detail="Admin sign-in required", headers=NO_STORE)


router = APIRouter(prefix="/admin", include_in_schema=False)


@router.get("/")
async def admin_portal(request: Request) -> Response:
    _require_admin_configuration()
    if not await _is_admin_signed_in(request):
        return RedirectResponse("login", status_code=303, headers=NO_STORE)
    return FileResponse(ADMIN_WEB_ROOT / "index.html", headers=ADMIN_HTML_HEADERS)


@router.get("/login")
async def admin_login_page(request: Request) -> Response:
    _require_admin_configuration()
    if await _is_admin_signed_in(request):
        return RedirectResponse("./", status_code=303, headers=NO_STORE)
    return FileResponse(ADMIN_WEB_ROOT / "login.html", headers=ADMIN_HTML_HEADERS)


@router.post("/login")
async def sign_in_admin(
    request: Request,
    username: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
) -> Response:
    _require_admin_configuration()
    _require_same_origin(request)
    with _handle_session_service_failure():
        token = await authenticate_admin(username, password)
        if token is not None:
            await revoke_admin_session(request.cookies.get(ADMIN_SESSION_COOKIE))

    if token is None:
        page = (ADMIN_WEB_ROOT / "login.html").read_text(encoding="utf-8")
        page = page.replace(
            "<!-- sign-in error -->",
            '<p class="login-error" role="alert">Incorrect username or password.</p>',
        )
        return HTMLResponse(page, status_code=401, headers=ADMIN_HTML_HEADERS)

    response = RedirectResponse("./", status_code=303, headers=NO_STORE)
    response.set_cookie(
        ADMIN_SESSION_COOKIE,
        token,
        max_age=int(ADMIN_SESSION_LIFETIME.total_seconds()),
        path=_session_cookie_path(request),
        secure=request.url.scheme == "https",
        httponly=True,
        samesite="strict",
    )
    return response


@router.post("/logout")
async def sign_out_admin(request: Request) -> RedirectResponse:
    _require_same_origin(request)
    with _handle_session_service_failure():
        await revoke_admin_session(request.cookies.get(ADMIN_SESSION_COOKIE))

    response = RedirectResponse("login", status_code=303, headers=NO_STORE)
    response.delete_cookie(
        ADMIN_SESSION_COOKIE,
        path=_session_cookie_path(request),
        secure=request.url.scheme == "https",
        httponly=True,
        samesite="strict",
    )
    return response


@router.get("/api/interviews", dependencies=[Depends(require_admin)])
async def admin_interviews(
    response: Response,
    search: Annotated[str, Query(max_length=100)] = "",
    status: InterviewStatus | None = None,
    page: Annotated[int, Query(ge=1, le=2**31 - 1)] = 1,
) -> AdminInterviewPage:
    try:
        result = await get_admin_interviews(search=search, status=status, page=page)
    except PyMongoError:
        raise HTTPException(status_code=503, detail="Unable to load interviews") from None
    response.headers["Cache-Control"] = "no-store"
    return result
