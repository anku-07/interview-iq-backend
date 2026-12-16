import re
from datetime import datetime
from typing import Any
from uuid import UUID

from bson import ObjectId
from pymongo import ReturnDocument

from app.database.connection import interview_collection
from app.schemas.interview import InterviewStatus


async def create_interview(document: dict[str, Any]) -> ObjectId:
    result = await interview_collection.insert_one(document)
    return result.inserted_id


async def find_interview(interview_id: UUID) -> dict[str, Any] | None:
    return await interview_collection.find_one({"interview_id": str(interview_id)})


async def list_admin_interviews(
    *, search: str, status: InterviewStatus | None, offset: int, limit: int
) -> tuple[list[dict[str, Any]], dict[str, int], int]:
    filters: dict[str, Any] = {}
    if status is not None:
        filters["status"] = status
    if search:
        pattern = {"$regex": re.escape(search), "$options": "i"}
        filters["$or"] = [
            {field: pattern} for field in ("name", "email", "interview_id")
        ]

    match = {"$match": filters}
    public_fields = {
        "_id": 0,
        "interview_id": 1,
        "name": 1,
        "email": 1,
        "duration": 1,
        "status": 1,
        "resume.filename": 1,
        "resume.content_type": 1,
        "resume.size": 1,
        "created_at": 1,
        "started_at": 1,
        "ends_at": 1,
        "completed_at": 1,
        "session_expires_at": 1,
    }
    cursor = await interview_collection.aggregate([
        {"$project": public_fields},
        {
            "$facet": {
                "counts": [{"$group": {"_id": "$status", "count": {"$sum": 1}}}],
                "matched": [match, {"$count": "count"}],
                "items": [
                    match,
                    {"$sort": {"created_at": -1, "interview_id": 1}},
                    {"$skip": offset},
                    {"$limit": limit},
                ],
            },
        },
    ])
    result = await cursor.next()
    counts = {entry["_id"]: entry["count"] for entry in result["counts"]}
    matched = result["matched"][0]["count"] if result["matched"] else 0
    return result["items"], counts, matched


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
