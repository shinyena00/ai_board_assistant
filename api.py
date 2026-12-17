"""게시판 JSON API."""

from flask import Blueprint, jsonify, request
from openai import OpenAIError
from pymongo.errors import PyMongoError

import agent
import db
import rag

bp = Blueprint("api", __name__, url_prefix="/api")

MAX_TITLE = 200
MAX_BODY = 10_000
MAX_AUTHOR = 30
MAX_COMMENT = 2_000
MAX_TAGS = 10
MAX_TAG = 30
MAX_QUESTION = 500
# 글쓰기 화면의 초안(제목 200자 + 본문 10,000자 + 태그)을 통째로 받을 수 있는 길이
MAX_REQUEST = 11_000

# 오류 메시지용 조사 표기: (목적격, 주제격)
FIELD_LABELS = {
    "title": ("제목을", "제목은"),
    "body": ("내용을", "내용은"),
    "author": ("작성자를", "작성자는"),
    "question": ("질문을", "질문은"),
    "request": ("요청을", "요청은"),
}


class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status


@bp.errorhandler(ApiError)
def handle_api_error(err):
    return jsonify(error=err.message), err.status


@bp.errorhandler(PyMongoError)
def handle_db_error(err):
    return jsonify(error="데이터베이스에 연결할 수 없습니다."), 503


@bp.errorhandler(OpenAIError)
def handle_llm_error(err):
    return jsonify(error="AI 서비스 호출에 실패했습니다. 잠시 후 다시 시도해 주세요."), 502


@bp.errorhandler(agent.AgentError)
def handle_agent_error(err):
    return jsonify(error=str(err)), 502


def json_body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("요청 본문은 JSON 객체여야 합니다.")
    return data


def required_text(data, field, max_len):
    obj, topic = FIELD_LABELS[field]
    value = data.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ApiError(f"{obj} 입력해 주세요.")
    value = value.strip()
    if len(value) > max_len:
        raise ApiError(f"{topic} {max_len}자 이하여야 합니다.")
    return value


def clean_tags(value):
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(t, str) for t in value):
        raise ApiError("tags는 문자열 배열이어야 합니다.")
    tags = []
    for tag in value:
        tag = tag.strip()
        if not tag or tag in tags:
            continue
        if len(tag) > MAX_TAG:
            raise ApiError(f"태그는 {MAX_TAG}자 이하여야 합니다.")
        tags.append(tag)
    if len(tags) > MAX_TAGS:
        raise ApiError(f"태그는 {MAX_TAGS}개까지 입력할 수 있습니다.")
    return tags


def find_post_id(post_id):
    oid = db.parse_object_id(post_id)
    if oid is None:
        raise ApiError("게시글을 찾을 수 없습니다.", 404)
    return oid


@bp.get("/posts")
def list_posts():
    pipeline = [
        {"$sort": {"created_at": -1, "_id": -1}},
        {
            "$project": {
                "title": 1,
                "author": 1,
                "tags": 1,
                "created_at": 1,
                "comment_count": {"$size": {"$ifNull": ["$comments", []]}},
            }
        },
    ]
    docs = db.posts_collection().aggregate(pipeline)
    return jsonify(posts=[db.serialize_post_summary(d) for d in docs])


@bp.get("/posts/<post_id>")
def get_post(post_id):
    doc = db.posts_collection().find_one({"_id": find_post_id(post_id)})
    if doc is None:
        raise ApiError("게시글을 찾을 수 없습니다.", 404)
    return jsonify(db.serialize_post(doc))


@bp.post("/posts")
def create_post():
    data = json_body()
    doc = {
        "title": required_text(data, "title", MAX_TITLE),
        "body": required_text(data, "body", MAX_BODY),
        "author": required_text(data, "author", MAX_AUTHOR),
        "tags": clean_tags(data.get("tags")),
        "comments": [],
        "created_at": db.now(),
    }
    result = db.posts_collection().insert_one(doc)
    doc["_id"] = result.inserted_id
    return jsonify(db.serialize_post(doc)), 201


@bp.post("/posts/<post_id>/comments")
def create_comment(post_id):
    oid = find_post_id(post_id)
    data = json_body()
    comment = {
        "author": required_text(data, "author", MAX_AUTHOR),
        "body": required_text(data, "body", MAX_COMMENT),
        "created_at": db.now(),
    }
    result = db.posts_collection().update_one(
        {"_id": oid}, {"$push": {"comments": comment}}
    )
    if result.matched_count == 0:
        raise ApiError("게시글을 찾을 수 없습니다.", 404)
    return jsonify(db.serialize_comment(comment)), 201


@bp.post("/rag/ask")
def rag_ask():
    data = json_body()
    question = required_text(data, "question", MAX_QUESTION)
    return jsonify(rag.ask(question))


@bp.post("/agent/run")
def agent_run():
    data = json_body()
    text = required_text(data, "request", MAX_REQUEST)
    return jsonify(agent.run(text))
