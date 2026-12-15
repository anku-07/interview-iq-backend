from typing import Any

from bson import ObjectId

from app.database.connection import interview_collection


async def create_interview(document: dict[str, Any]) -> ObjectId:
    result = await interview_collection.insert_one(document)
    return result.inserted_id
