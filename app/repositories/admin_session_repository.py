from datetime import datetime

from app.database.connection import admin_session_collection


async def create_admin_session(session_id: str, expires_at: datetime) -> None:
    await admin_session_collection.insert_one({"_id": session_id, "expires_at": expires_at})


async def has_active_admin_session(session_id: str, now: datetime) -> bool:
    session = await admin_session_collection.find_one(
        {"_id": session_id, "expires_at": {"$gt": now}}, {"_id": 1}
    )
    return session is not None


async def delete_admin_session(session_id: str) -> None:
    await admin_session_collection.delete_one({"_id": session_id})
