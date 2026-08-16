"""Database client, ObjectId helpers, and shared Pydantic base models."""
from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Annotated, Any, Optional

from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field


def _to_object_id_str(v: Any) -> str:
    if isinstance(v, ObjectId):
        return str(v)
    if isinstance(v, str):
        # allow already-str ids; validate format when non-empty
        if v and not ObjectId.is_valid(v):
            raise ValueError(f"Not a valid ObjectId: {v}")
        return v
    raise ValueError(f"Unsupported id type: {type(v)}")


PyObjectId = Annotated[str, BeforeValidator(_to_object_id_str)]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def utc_now_iso() -> str:
    return utc_now().isoformat()


class BaseDocument(BaseModel):
    """Common base for all Mongo-backed documents."""

    model_config = ConfigDict(populate_by_name=True, arbitrary_types_allowed=True)

    id: Optional[PyObjectId] = Field(default=None, alias="_id")

    @classmethod
    def from_mongo(cls, doc: Optional[dict]):
        if doc is None:
            return None
        d = dict(doc)
        if "_id" in d:
            d["_id"] = str(d["_id"])
        return cls(**d)

    def to_mongo(self, *, exclude_id: bool = False) -> dict:
        data = self.model_dump(by_alias=True, exclude_none=True)
        if exclude_id and "_id" in data:
            data.pop("_id")
        # store datetimes as ISO strings to keep BSON portable
        for k, v in list(data.items()):
            if isinstance(v, datetime):
                data[k] = v.isoformat()
        return data


# -- shared client ---------------------------------------------------------

_mongo_client: Optional[AsyncIOMotorClient] = None


def get_client() -> AsyncIOMotorClient:
    global _mongo_client
    if _mongo_client is None:
        _mongo_client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    return _mongo_client


def get_db():
    return get_client()[os.environ["DB_NAME"]]


async def close_client() -> None:
    global _mongo_client
    if _mongo_client is not None:
        _mongo_client.close()
        _mongo_client = None
