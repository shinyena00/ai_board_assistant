"""MongoDB 연결과 게시글 문서 직렬화."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from bson import ObjectId
from bson.errors import InvalidId
from flask import current_app
from pymongo import DESCENDING, MongoClient

KST = ZoneInfo("Asia/Seoul")


def init_db(app):
    # tz_aware + tzinfo: DB에는 UTC로 저장되고, 읽을 때는 KST datetime으로 받는다.
    client = MongoClient(
        app.config["MONGO_URI"],
        serverSelectionTimeoutMS=3000,
        tz_aware=True,
        tzinfo=KST,
    )
    app.extensions["mongo_client"] = client
    app.extensions["mongo_db"] = client[app.config["MONGO_DB"]]


def posts_collection():
    return current_app.extensions["mongo_db"].posts


def ensure_indexes(db):
    db.posts.create_index([("created_at", DESCENDING)])


def now():
    return datetime.now(timezone.utc)


def parse_object_id(value):
    """잘못된 형식이면 None을 돌려준다."""
    try:
        return ObjectId(value)
    except (InvalidId, TypeError):
        return None


def to_iso(dt):
    """명세의 형식(오프셋 없는 KST, 초 단위)으로 변환한다."""
    return dt.astimezone(KST).replace(tzinfo=None).isoformat(timespec="seconds")


def from_iso(text):
    """오프셋 없는 문자열은 KST로 해석한다."""
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=KST)
    return dt


def serialize_comment(comment):
    return {
        "author": comment["author"],
        "body": comment["body"],
        "created_at": to_iso(comment["created_at"]),
    }


def serialize_post(doc):
    return {
        "id": str(doc["_id"]),
        "title": doc["title"],
        "body": doc["body"],
        "author": doc["author"],
        "tags": doc.get("tags", []),
        "comments": [serialize_comment(c) for c in doc.get("comments", [])],
        "created_at": to_iso(doc["created_at"]),
    }


def serialize_post_summary(doc):
    return {
        "id": str(doc["_id"]),
        "title": doc["title"],
        "author": doc["author"],
        "tags": doc.get("tags", []),
        "comment_count": doc.get("comment_count", 0),
        "created_at": to_iso(doc["created_at"]),
    }
