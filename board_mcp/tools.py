"""MCP 도구 로직 (순수 함수). MCP 서버(board_mcp/server.py), Flask API, 다음 단계 Agent가 같이 쓴다.

모든 도구는 예외를 밖으로 던지지 않고 아래 모양으로 돌려준다.
  성공: {"ok": True, "data": ...}
  실패: {"ok": False, "error": {"code": ..., "message": ...}}
오류 코드
  INVALID_ARGUMENT  입력 타입·범위·길이·날짜 형식이 틀림
  NOT_FOUND         없는 글 번호
  UPSTREAM_ERROR    Gemini(채팅·임베딩) 호출 실패 (혼잡, 시간 초과, 무료 한도)
  INTERNAL          그 밖의 서버 오류 (DB 연결 등)
"""
import functools
import hashlib
import json
import logging
import re
from datetime import date, timedelta
from typing import Optional

from pydantic import BaseModel, Field

import db
import llm
from rag import store
from rag.answer import snippet as chunk_snippet

log = logging.getLogger(__name__)

SEARCH_MAX_LIMIT = 20
MAX_QUERY = 100
MAX_TITLE = 200
MAX_BODY = 50_000
MAX_TAGS = 10
MAX_TAG_LEN = 30
SNIPPET_CHARS = 120

SEMANTIC_MAX_QUERY = 500
SEMANTIC_MAX_LIMIT = 5
SEMANTIC_SNIPPET_CHARS = 500  # Agent가 이 조각만 보고도 답할 수 있게 검색 화면용(150자)보다 길게

# detect_duplicate 임계값 (글 단위 벡터 코사인 유사도, 실측 근거는 docs/mcp.md M4)
DUPLICATE_THRESHOLD = 0.90
RELATED_THRESHOLD = 0.78
DUPLICATE_MAX_MATCHES = 5

SUGGEST_MAX_TAGS = 5
SUGGEST_BODY_CHARS = 4000
SUMMARY_BODY_CHARS = 12_000
SUMMARY_PROMPT_VERSION = "v1"  # 프롬프트를 바꾸면 올려서 캐시를 무효화


class ToolError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def _fail(code, message):
    return {"ok": False, "error": {"code": code, "message": message}}


def tool(fn):
    """도구 함수를 {"ok", "data"} / {"ok", "error"} 응답으로 감싼다."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return {"ok": True, "data": fn(*args, **kwargs)}
        except ToolError as e:
            return _fail(e.code, e.message)
        except TypeError as e:  # 모르는 인자 이름, 필수 인자 누락
            return _fail("INVALID_ARGUMENT", f"인자가 올바르지 않습니다: {e}")
        except Exception:
            log.exception("%s 실패", fn.__name__)
            return _fail("INTERNAL", "서버 내부 오류가 발생했습니다")
    return wrapper


def _upstream(call):
    """Gemini 호출 실패를 UPSTREAM_ERROR로 바꾼다."""
    try:
        return call()
    except Exception as e:
        log.warning("Gemini 호출 실패: %s", e)
        raise ToolError("UPSTREAM_ERROR", llm.explain_error(e)[1] or "Gemini 호출에 실패했습니다")


# ---------- 입력 검증 ----------
def _str(name, value, *, required=True, max_len=None):
    if value is None:
        if required:
            raise ToolError("INVALID_ARGUMENT", f"{name}은(는) 필수입니다")
        return None
    if not isinstance(value, str):
        raise ToolError("INVALID_ARGUMENT", f"{name}은(는) 문자열이어야 합니다")
    value = value.strip()
    if not value:
        if required:
            raise ToolError("INVALID_ARGUMENT", f"{name}이(가) 비어 있습니다")
        return None
    if max_len and len(value) > max_len:
        raise ToolError("INVALID_ARGUMENT", f"{name}은(는) {max_len}자 이하여야 합니다 (현재 {len(value)}자)")
    return value


def _int(name, value, *, min_value=None, max_value=None):
    # bool은 int의 하위 타입이라 따로 막는다
    if isinstance(value, bool) or not isinstance(value, int):
        raise ToolError("INVALID_ARGUMENT", f"{name}은(는) 정수여야 합니다")
    if min_value is not None and value < min_value or max_value is not None and value > max_value:
        rng = f"{min_value} 이상" if max_value is None else f"{min_value}~{max_value}"
        raise ToolError("INVALID_ARGUMENT", f"{name}은(는) {rng}이어야 합니다 (현재 {value})")
    return value


def _date(name, value):
    value = _str(name, value, required=False, max_len=10)
    if value is None:
        return None
    try:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError
        return date.fromisoformat(value)
    except ValueError:
        raise ToolError("INVALID_ARGUMENT", f"{name}은(는) YYYY-MM-DD 형식이어야 합니다 (현재 {value!r})")


def _tag_list(name, value):
    if value is None:
        return []
    if not isinstance(value, list):
        raise ToolError("INVALID_ARGUMENT", f"{name}은(는) 문자열 리스트여야 합니다")
    if len(value) > MAX_TAGS:
        raise ToolError("INVALID_ARGUMENT", f"{name}은(는) 최대 {MAX_TAGS}개입니다")
    out = []
    for t in value:
        t = _str(f"{name} 항목", t, max_len=MAX_TAG_LEN)
        if t not in out:
            out.append(t)
    return out


def _post_id(value):
    return _int("post_id", value, min_value=1)


def _load_post(post_id):
    doc = db.posts.find_one({"_id": post_id})
    if doc is None:
        raise ToolError("NOT_FOUND", f"{post_id}번 게시글이 없습니다")
    return doc


def _snippet(body, query=None):
    text = re.sub(r"\s+", " ", body or "").strip()
    start = 0
    if query:
        i = text.lower().find(query.lower())
        if i > 40:
            start = i - 40
    out = text[start:start + SNIPPET_CHARS]
    return ("…" if start else "") + out + ("…" if start + SNIPPET_CHARS < len(text) else "")


# ---------- 도구 ----------
@tool
def search_posts(query=None, tags=None, date_from=None, date_to=None, limit=10):
    """제목·본문 키워드(대소문자 무시 부분 일치) + 태그(모두 포함) + 작성일 기간으로 글을 찾는다. 최신순."""
    query = _str("query", query, required=False, max_len=MAX_QUERY)
    tags = _tag_list("tags", tags)
    d_from = _date("date_from", date_from)
    d_to = _date("date_to", date_to)
    limit = _int("limit", limit, min_value=1, max_value=SEARCH_MAX_LIMIT)
    if d_from and d_to and d_from > d_to:
        raise ToolError("INVALID_ARGUMENT", "date_from은 date_to보다 늦을 수 없습니다")

    cond = {}
    if query:
        pattern = {"$regex": re.escape(query), "$options": "i"}
        cond["$or"] = [{"title": pattern}, {"body": pattern}]
    if tags:
        cond["tags"] = {"$all": tags}
    if d_from or d_to:
        rng = {}
        if d_from:
            rng["$gte"] = d_from.isoformat()
        if d_to:
            rng["$lt"] = (d_to + timedelta(days=1)).isoformat()  # date_to 당일 포함
        cond["created_at"] = rng

    total = db.posts.count_documents(cond)
    cursor = db.posts.find(cond).sort([("created_at", -1), ("_id", -1)]).limit(limit)
    posts = [{
        "id": d["_id"], "title": d["title"], "author": d["author"], "tags": d.get("tags", []),
        "created_at": d["created_at"], "comment_count": len(d.get("comments", [])),
        "snippet": _snippet(d["body"], query), "url": f"/posts/{d['_id']}",
    } for d in cursor]
    return {"total": total, "count": len(posts), "posts": posts}


@tool
def search_semantic(query, limit=5):
    """질문의 뜻과 비슷한 글을 RAG 벡터 검색으로 찾는다. 답변은 만들지 않고 검색 결과만 (점수순, 임계값 미만은 제외)."""
    query = _str("query", query, max_len=SEMANTIC_MAX_QUERY)
    limit = _int("limit", limit, min_value=1, max_value=SEMANTIC_MAX_LIMIT)
    hits = _upstream(lambda: store.search(query, max_posts=limit))
    return {"count": len(hits), "posts": [{
        "post_id": h["post_id"], "title": h["title"], "heading": h["heading"],
        "snippet": chunk_snippet(h, SEMANTIC_SNIPPET_CHARS), "score": round(h["score"], 3),
        "url": f"/posts/{h['post_id']}",
    } for h in hits]}


@tool
def get_post(post_id):
    """글 하나를 본문·댓글까지 돌려준다."""
    post = db.to_api(_load_post(_post_id(post_id)))
    post["url"] = f"/posts/{post['id']}"
    return post


@tool
def detect_duplicate(title, body, exclude_post_id=None):
    """작성 중인 글과 비슷한 기존 글을 글 단위 벡터 유사도로 찾는다."""
    title = _str("title", title, max_len=MAX_TITLE)
    body = _str("body", body, max_len=MAX_BODY)
    if exclude_post_id is not None:
        exclude_post_id = _post_id(exclude_post_id)

    hits = _upstream(lambda: store.similar_posts(title, body, n=DUPLICATE_MAX_MATCHES,
                                                 exclude_post_id=exclude_post_id))

    def level(score):
        if score >= DUPLICATE_THRESHOLD:
            return "duplicate"
        return "related" if score >= RELATED_THRESHOLD else "none"

    matches = [{"post_id": h["post_id"], "title": h["title"], "score": round(h["score"], 3),
                "level": level(h["score"]), "url": f"/posts/{h['post_id']}"}
               for h in hits if h["score"] >= RELATED_THRESHOLD]
    best = matches[0]["level"] if matches else "none"
    label = {"duplicate": "중복 가능성 높음", "related": "관련 글", "none": "없음"}[best]
    return {"verdict": best, "label": label, "matches": matches,
            "thresholds": {"duplicate": DUPLICATE_THRESHOLD, "related": RELATED_THRESHOLD}}


class TagSuggestion(BaseModel):
    tags: list[str] = Field(description="기존 태그 목록에서 고른 태그 1~5개 (목록에 있는 철자 그대로)")
    new_tag: Optional[str] = Field(default=None, description="기존 태그로 부족할 때만 새 태그 1개, 아니면 null")
    reason: str = Field(description="이 태그들을 고른 이유 한두 문장")


TAG_PROMPT = """너는 개발 공부 게시판의 태그 추천 도우미다. 글 제목과 본문을 보고 태그를 추천한다.

규칙
- tags: 아래 [기존 태그] 목록에서만 고른다. 글의 핵심 주제에 맞는 것 1~5개, 목록의 철자 그대로.
- new_tag: 기존 태그로 핵심 주제를 표현할 수 없을 때만 새 태그 1개. 기존 태그와 같은 형식(짧은 영어 소문자, 하이픈)으로. 필요 없으면 null.
- reason: 한국어 한두 문장.

[기존 태그]
{tags}"""


@tool
def suggest_tags(title, body):
    """기존 태그 목록에서 태그를 추천하고, 필요하면 새 태그를 최대 1개 제안한다."""
    title = _str("title", title, max_len=MAX_TITLE)
    body = _str("body", body, max_len=MAX_BODY)

    existing = sorted(t for t in db.posts.distinct("tags") if t)
    canon = {t.lower(): t for t in existing}
    result = _upstream(lambda: llm.structured(TagSuggestion).invoke([
        ("system", TAG_PROMPT.format(tags=", ".join(existing))),
        ("human", f"[제목]\n{title}\n\n[본문]\n{body[:SUGGEST_BODY_CHARS]}"),
    ]))

    tags = []
    for t in result.tags:  # 목록에 없는 태그는 버리고 철자는 기존 것으로
        c = canon.get((t or "").strip().lower())
        if c and c not in tags:
            tags.append(c)
    new_tag = (result.new_tag or "").strip().replace(",", "")[:MAX_TAG_LEN] or None
    if new_tag and new_tag.lower() in canon:  # 새 태그라고 했지만 이미 있는 태그
        c = canon[new_tag.lower()]
        if c not in tags:
            tags.append(c)
        new_tag = None
    return {"tags": tags[:SUGGEST_MAX_TAGS], "new_tag": new_tag, "reason": result.reason.strip()}


class ThreadSummary(BaseModel):
    summary: str = Field(description="글 전체 핵심 요약 2~4문장")
    key_points: list[str] = Field(description="핵심 내용 3~5개, 각각 한 문장")
    comments_summary: Optional[str] = Field(
        default=None, description="댓글이 있으면 댓글에서 나온 질문·보충·논의 요약 1~2문장, 댓글이 없으면 null")


SUMMARY_PROMPT = """너는 개발 공부 게시판의 요약 도우미다. 게시글과 댓글을 한국어로 요약한다.
- 글에 있는 내용만 쓰고 지어내지 않는다.
- 코드·용어 이름은 원문 그대로 쓴다.
- 댓글이 없으면 comments_summary는 null."""


def _thread_hash(doc):
    src = json.dumps([SUMMARY_PROMPT_VERSION, doc["title"], doc["body"], doc.get("comments", [])],
                     ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(src.encode("utf-8")).hexdigest()


@tool
def summarize_thread(post_id, use_cache=True):
    """글 본문과 댓글을 요약한다. 글·댓글이 그대로면 저장해 둔 요약을 돌려준다(cached=true)."""
    post_id = _post_id(post_id)
    if not isinstance(use_cache, bool):
        raise ToolError("INVALID_ARGUMENT", "use_cache는 true/false여야 합니다")
    doc = _load_post(post_id)
    comments = doc.get("comments", [])
    h = _thread_hash(doc)

    if use_cache:
        cached = db.summaries.find_one({"_id": post_id, "hash": h})
        if cached:
            return {**cached["data"], "cached": True}

    comment_text = "\n".join(f"- {c.get('author') or 'anonymous'}: {c.get('body', '')}" for c in comments) or "(없음)"
    result = _upstream(lambda: llm.structured(ThreadSummary).invoke([
        ("system", SUMMARY_PROMPT),
        ("human", f"[제목]\n{doc['title']}\n\n[본문]\n{doc['body'][:SUMMARY_BODY_CHARS]}\n\n[댓글]\n{comment_text}"),
    ]))
    data = {
        "post_id": post_id, "title": doc["title"],
        "summary": result.summary.strip(),
        "key_points": [p.strip() for p in result.key_points if p and p.strip()],
        "comments_summary": (result.comments_summary or "").strip() or None if comments else None,
        "comment_count": len(comments), "created_at": db.now_iso(),
    }
    db.summaries.replace_one({"_id": post_id}, {"_id": post_id, "hash": h, "data": data}, upsert=True)
    return {**data, "cached": False}
