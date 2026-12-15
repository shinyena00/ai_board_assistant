"""AI 게시판 도우미 - Flask 서버.

Flask는 JSON API만 제공하고, 화면(static/*.html)은 fetch로 API를 호출해 그린다.
"""
from flask import Flask, jsonify, redirect, request, send_from_directory

import db
import llm
from agent import check_draft, loop as agent_loop
from board_mcp import tools as mcp_tools
from rag import answer as rag_answer
from rag import store as rag_store

app = Flask(__name__, static_folder="static", static_url_path="/static")
app.json.ensure_ascii = False

MAX_TITLE = 200
MAX_BODY = 50_000
MAX_TAGS = 10
PAGE_SIZE = 10
MAX_PAGE_SIZE = 100
MAX_QUESTION = 500
MAX_REQUEST = 2000  # Agent 요청 (글 초안을 붙여 넣을 수 있어서 RAG 질문보다 길게)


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
    # AI 도우미는 모든 화면 하단 입력창(static/assistant.js)으로 옮겼다. 예전 주소는 목록으로 보낸다
    return redirect("/#ask")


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
    rag_store.index_post_safe(post["id"])  # 실패해도 글 저장은 성공 (rag_pending 표시)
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
    rag_store.index_post_safe(post_id)  # 댓글 chunk 갱신
    return jsonify(comment), 201


# ---------- AI API ----------
@app.post("/api/rag/ask")
def api_rag_ask():
    data = request.get_json(silent=True) or {}
    question = (data.get("question") or "").strip()
    if not question:
        return error("질문을 입력하세요")
    if len(question) > MAX_QUESTION:
        return error(f"질문은 {MAX_QUESTION}자 이하로 입력하세요")
    try:
        return jsonify(rag_answer.ask(question))
    except Exception as e:
        app.logger.exception("RAG 실패")
        status, message = llm.explain_error(e)
        return error(message or "답변 생성 중 오류가 발생했습니다", status)


TOOL_STATUS = {"INVALID_ARGUMENT": 400, "NOT_FOUND": 404, "UPSTREAM_ERROR": 503, "INTERNAL": 500}


@app.post("/api/posts/<int:post_id>/summary")
def api_post_summary(post_id):
    """AI 요약 (MCP 도구 summarize_thread와 같은 함수). 글·댓글이 그대로면 저장된 요약을 돌려준다."""
    res = mcp_tools.summarize_thread(post_id)
    if not res["ok"]:
        return error(res["error"]["message"], TOOL_STATUS.get(res["error"]["code"], 500))
    return jsonify(res["data"])


@app.post("/api/agent/run")
def api_agent_run():
    """mode=ask(기본): {question} → Agent 답변 / mode=check_draft: {title?, body} → 글쓰기 점검"""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return error("JSON 객체로 요청하세요")
    mode = data.get("mode", "ask")
    if mode not in ("ask", "check_draft"):
        return error("mode는 ask 또는 check_draft여야 합니다")
    fields = {k: data.get(k) or "" for k in ("question", "title", "body")}
    if not all(isinstance(v, str) for v in fields.values()):
        return error("question, title, body는 문자열이어야 합니다")
    question, title, body = (fields[k].strip() for k in ("question", "title", "body"))
    try:
        if mode == "check_draft":
            if not body:
                return error("점검할 본문을 입력하세요")
            if len(title) > MAX_TITLE or len(body) > MAX_BODY:
                return error("제목 또는 본문이 너무 깁니다")
            return jsonify(check_draft.run(title, body))
        if not question:
            return error("질문을 입력하세요")
        if len(question) > MAX_REQUEST:
            return error(f"질문은 {MAX_REQUEST}자 이하로 입력하세요")
        return jsonify(agent_loop.run(question))
    except agent_loop.AgentError as e:
        app.logger.exception("Agent 실패")
        return error(e.message, e.status)


if __name__ == "__main__":
    app.run(debug=True, port=5000)
