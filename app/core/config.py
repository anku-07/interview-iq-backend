import os
from dotenv import load_dotenv

load_dotenv()

APP_NAME = os.getenv("APP_NAME", "Interview IQ API")
APP_VERSION = os.getenv("APP_VERSION", "1.0.0")

MONGODB_URL = os.getenv("MONGODB_URL")
DATABASE_NAME = os.getenv("DATABASE_NAME", "interview_iq")

if not MONGODB_URL:
    raise RuntimeError("MONGODB_URL is not configured")