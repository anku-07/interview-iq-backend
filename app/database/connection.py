import certifi
from pymongo import AsyncMongoClient
from app.core.config import MONGODB_URL, DATABASE_NAME


client = AsyncMongoClient(
    MONGODB_URL,
    tls=True,
    tlsCAFile=certifi.where(),
    serverSelectionTimeoutMS=10000,
)

database = client[DATABASE_NAME]

interview_collection = database["interviews"]


async def connect_database() -> None:
    await client.admin.command("ping")
    await interview_collection.create_index("interview_id", unique=True)
    print("MongoDB connected successfully")


async def disconnect_database():
    await client.close()
    print("MongoDB disconnected successfully")
