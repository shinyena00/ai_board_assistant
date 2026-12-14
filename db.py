"""MongoDB 연결과 게시글 저장/조회 함수.

posts 컬렉션 문서 구조 (매뉴얼의 JSON 예시와 같은 모양):
{
  "_id": 12,                      # 정수 ID ("12번 글"처럼 부르기 쉽게)
  "title": str, "body": str, "author": str,
  "tags": [str],
  "comments": [{"author": str, "body": str, "created_at": "YYYY-MM-DDTHH:MM:SS"}],
  "created_at": "YYYY-MM-DDTHH:MM:SS",
  "source_url": str | None        # seed 글의 원본 블로그 주소
}
"""
import os
from datetime import datetime

from dotenv import load_dotenv
from pymongo import MongoClient, ReturnDocument, DESCENDING

load_dotenv()

_client = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017"))
db = _client[os.getenv("MONGO_DB", "ai_board")]
posts = db["posts"]
counters = db["counters"]
summaries = db["summaries"]  # AI 요약 캐시 {_id: post_id, hash: 글·댓글 해시, data: 요약} (board_mcp.tools.summarize_thread)


def now_iso():
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def next_post_id():
    doc = counters.find_one_and_update(
        {"_id": "posts"}, {"$inc": {"seq": 1}},
        upsert=True, return_document=ReturnDocument.AFTER,
    )
    return doc["seq"]


def to_api(doc, with_body=True):
    """Mongo 문서를 API 응답용 dict로 바꾼다 (_id -> id)."""
    if doc is None:
        return None
    out = {
        "id": doc["_id"],
        "title": doc["title"],
        "author": doc["author"],
        "tags": doc.get("tags", []),
        "created_at": doc["created_at"],
        "comment_count": len(doc.get("comments", [])),
        "source_url": doc.get("source_url"),
    }
    if with_body:
        out["body"] = doc["body"]
        out["comments"] = doc.get("comments", [])
    return out


def list_posts(tag=None, page=1, size=10):
    """최신순 목록에서 page번째 페이지(size개)와 전체 개수를 돌려준다."""
    query = {"tags": tag} if tag else {}
    total = posts.count_documents(query)
    cursor = (posts.find(query, {"body": 0})
              .sort([("created_at", DESCENDING), ("_id", DESCENDING)])
              .skip((page - 1) * size).limit(size))
    return [to_api(d, with_body=False) for d in cursor], total


def get_post(post_id):
    return to_api(posts.find_one({"_id": post_id}))


def create_post(title, body, author, tags, created_at=None, source_url=None, comments=None):
    doc = {
        "_id": next_post_id(),
        "title": title,
        "body": body,
        "author": author,
        "tags": tags,
        "comments": comments or [],
        "created_at": created_at or now_iso(),
        "source_url": source_url,
    }
    posts.insert_one(doc)
    # RAG 인덱싱은 API 쪽(app.py)에서 rag.store.index_post_safe로 한다 (seed는 끝에 전체 재색인)
    return to_api(doc)


def add_comment(post_id, author, body):
    comment = {"author": author, "body": body, "created_at": now_iso()}
    result = posts.update_one({"_id": post_id}, {"$push": {"comments": comment}})
    if result.matched_count == 0:
        return None
    # 댓글도 RAG 문서에 포함되므로 app.py에서 이 글을 다시 인덱싱한다
    return comment
