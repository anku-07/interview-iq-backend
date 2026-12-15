from datetime import datetime
from typing import Any
from uuid import UUID

from bson import ObjectId
from pymongo import ReturnDocument

from app.database.connection import interview_collection


async def create_interview(document: dict[str, Any]) -> ObjectId:
    result = await interview_collection.insert_one(document)
    return result.inserted_id


async def find_interview(interview_id: UUID) -> dict[str, Any] | None:
    return await interview_collection.find_one({"interview_id": str(interview_id)})


async def start_pending_interview(
    interview_id: UUID,
    *,
    session_token_hash: str,
    started_at: datetime,
    ends_at: datetime,
) -> dict[str, Any] | None:
    return await interview_collection.find_one_and_update(
        {
            "interview_id": str(interview_id),
            "status": "pending",
            "session_token_hash": session_token_hash,
            "session_expires_at": {"$gte": ends_at},
        },
        {
            "$set": {
                "status": "in_progress",
                "started_at": started_at,
                "ends_at": ends_at,
                "updated_at": started_at,
            },
        },
        return_document=ReturnDocument.AFTER,
    )
