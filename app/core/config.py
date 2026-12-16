import os
from dotenv import load_dotenv

load_dotenv()

APP_NAME = os.getenv("APP_NAME", "Interview IQ API")
APP_VERSION = os.getenv("APP_VERSION", "1.0.0")
CORS_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ALLOWED_ORIGINS", "http://localhost:3000").split(",")
    if origin.strip()
]
if "*" in CORS_ALLOWED_ORIGINS:
    raise RuntimeError("CORS_ALLOWED_ORIGINS must list explicit origins for credentialed requests")

_cookie_secure = os.getenv("INTERVIEW_COOKIE_SECURE", "false").strip().lower()
if _cookie_secure not in {"true", "false"}:
    raise RuntimeError("INTERVIEW_COOKIE_SECURE must be true or false")
INTERVIEW_COOKIE_SECURE = _cookie_secure == "true"
INTERVIEW_COOKIE_DOMAIN = os.getenv("INTERVIEW_COOKIE_DOMAIN", "").strip() or None

ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD")

MONGODB_URL = os.getenv("MONGODB_URL")
DATABASE_NAME = os.getenv("DATABASE_NAME", "interview_iq")

if not MONGODB_URL:
    raise RuntimeError("MONGODB_URL is not configured")

try:
    SESSION_EXPIRY_HOURS = int(os.getenv("SESSION_EXPIRY_HOURS", "24"))
    if SESSION_EXPIRY_HOURS <= 0:
        raise ValueError
except ValueError:
    raise RuntimeError("SESSION_EXPIRY_HOURS must be a positive integer") from None
