import certifi
from pymongo import AsyncMongoClient
from app.core.config import ADMIN_PASSWORD, ADMIN_USERNAME, DATABASE_NAME, MONGODB_URL


client = AsyncMongoClient(
    MONGODB_URL,
    tls=True,
    tlsCAFile=certifi.where(),
    serverSelectionTimeoutMS=10000,
)

database = client[DATABASE_NAME]

interview_collection = database["interviews"]
admin_session_collection = database["admin_sessions"]


async def connect_database() -> None:
    await client.admin.command("ping")
    await interview_collection.create_index("interview_id", unique=True)
    if ADMIN_USERNAME and ADMIN_PASSWORD:
        await admin_session_collection.create_index("expires_at", expireAfterSeconds=0)
    print("MongoDB connected successfully")


async def disconnect_database():
    await client.close()
    print("MongoDB disconnected successfully")
