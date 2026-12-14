"""AI 게시판 도우미 - Flask 서버.

Flask는 JSON API만 제공하고, 화면(static/*.html)은 fetch로 API를 호출해 그린다.
"""
from flask import Flask, jsonify, request, send_from_directory

import db

app = Flask(__name__, static_folder="static", static_url_path="/static")
app.json.ensure_ascii = False

MAX_TITLE = 200
MAX_BODY = 50_000
MAX_TAGS = 10
PAGE_SIZE = 10
MAX_PAGE_SIZE = 100


def error(message, status=400):
    return jsonify({"error": message}), status


def parse_tags(raw):
    """"a, b" 문자열 또는 ["a", "b"] 리스트를 태그 리스트로 정리한다."""
    if raw is None:
        return []
    if isinstance(raw, str):
        raw = raw.split(",")
    if not isinstance(raw, list):
        raise ValueError("tags는 문자열 또는 문자열 리스트여야 합니다")
    tags = []
    for t in raw:
        if not isinstance(t, str):
            raise ValueError("tags 항목은 문자열이어야 합니다")
        t = t.strip()
        if t and t not in tags:
            tags.append(t)
    if len(tags) > MAX_TAGS:
        raise ValueError(f"태그는 최대 {MAX_TAGS}개까지 가능합니다")
    return tags


# ---------- 화면 ----------
@app.get("/")
def page_list():
    return send_from_directory("static", "index.html")


@app.get("/posts/<int:post_id>")
def page_detail(post_id):
    return send_from_directory("static", "post.html")


@app.get("/write")
def page_write():
    return send_from_directory("static", "write.html")


@app.get("/assistant")
def page_assistant():
    return send_from_directory("static", "assistant.html")


# ---------- 게시판 API ----------
@app.get("/api/posts")
def api_list_posts():
    tag = request.args.get("tag") or None
    page = request.args.get("page", 1, type=int)
    size = request.args.get("size", PAGE_SIZE, type=int)
    if page < 1 or not 1 <= size <= MAX_PAGE_SIZE:
        return error(f"page는 1 이상, size는 1~{MAX_PAGE_SIZE} 사이여야 합니다")
    items, total = db.list_posts(tag=tag, page=page, size=size)
    return jsonify({"posts": items, "total": total, "page": page, "size": size,
                    "pages": max(1, -(-total // size))})


@app.get("/api/posts/<int:post_id>")
def api_get_post(post_id):
    post = db.get_post(post_id)
    if post is None:
        return error(f"{post_id}번 게시글이 없습니다", 404)
    return jsonify(post)


@app.post("/api/posts")
def api_create_post():
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    body = (data.get("body") or "").strip()
    author = (data.get("author") or "").strip() or "anonymous"
    if not title:
        return error("제목을 입력하세요")
    if not body:
        return error("본문을 입력하세요")
    if len(title) > MAX_TITLE or len(body) > MAX_BODY:
        return error("제목 또는 본문이 너무 깁니다")
    try:
        tags = parse_tags(data.get("tags"))
    except ValueError as e:
        return error(str(e))
    post = db.create_post(title, body, author, tags)
    return jsonify(post), 201


@app.post("/api/posts/<int:post_id>/comments")
def api_add_comment(post_id):
    data = request.get_json(silent=True) or {}
    body = (data.get("body") or "").strip()
    author = (data.get("author") or "").strip() or "anonymous"
    if not body:
        return error("댓글 내용을 입력하세요")
    comment = db.add_comment(post_id, author, body)
    if comment is None:
        return error(f"{post_id}번 게시글이 없습니다", 404)
    return jsonify(comment), 201


# ---------- AI API (다음 단계에서 구현) ----------
@app.post("/api/rag/ask")
def api_rag_ask():
    return error("RAG는 아직 구현 전입니다", 501)


@app.post("/api/agent/run")
def api_agent_run():
    return error("Agent는 아직 구현 전입니다", 501)


if __name__ == "__main__":
    app.run(debug=True, port=5000)
