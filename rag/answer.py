"""검색된 게시글을 근거로 Gemini가 답하고, 답변이 인용한 글을 출처로 돌려준다."""
import os
import re
from functools import lru_cache

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model

from rag import store

load_dotenv()

NO_ANSWER = "게시판에 관련 글이 없어요."
SNIPPET_CHARS = 150

SYSTEM_PROMPT = f"""너는 개발 공부 게시판의 AI 도우미다. 아래 [게시글] 내용만 근거로 한국어로 답한다.

규칙
- [게시글]에 없는 내용은 지어내지 않는다.
- 질문에 일부라도 답할 수 있는 내용이 [게시글]에 있으면, 그 범위 안에서 답하고 게시글에 없는 부분은 "게시글에는 나와 있지 않다"고 밝힌다.
- [게시글]이 질문과 전혀 관련이 없을 때만 정확히 "{NO_ANSWER}"라고만 답한다.
- 근거로 쓴 문장 끝에 글 번호를 [36]처럼 대괄호로 붙인다. 여러 글이면 [35][39]처럼 쓴다.
- 핵심부터 간결하게 답하고, 필요하면 목록이나 코드 블록(마크다운)을 쓴다."""


DEFAULT_FALLBACK = "google_genai:gemini-3.5-flash-lite"
LLM_TIMEOUT = max(10.0, float(os.getenv("CHAT_TIMEOUT", "15")))  # 초, Gemini는 10초 미만 deadline을 거부함


@lru_cache
def _llm():
    """답변 모델. Gemini가 혼잡(503)할 때 SDK가 몇 분씩 재시도하지 않게 시간 제한과 재시도 횟수를 줄인다.
    기본 모델이 실패(혼잡·시간 초과)하면 CHAT_MODEL_FALLBACK(기본 gemini-3.5-flash-lite)으로 한 번 더 시도한다.
    CHAT_MODEL_FALLBACK을 빈 값으로 두면 예비 모델을 쓰지 않는다."""
    def make(name):
        return init_chat_model(name, temperature=0.2, timeout=LLM_TIMEOUT, max_retries=1)

    llm = make(os.environ["CHAT_MODEL"])
    fallback = os.getenv("CHAT_MODEL_FALLBACK", DEFAULT_FALLBACK)
    return llm.with_fallbacks([make(fallback)]) if fallback else llm


def _context(hits):
    blocks = []
    for h in hits:
        body = "\n\n".join(c["text"] for c in h["chunks"])
        blocks.append(f"[게시글 {h['post_id']}] {h['title']}\n{body}")
    return "\n\n---\n\n".join(blocks)


def _snippet(hit):
    best = max(hit["chunks"], key=lambda c: c["score"])["text"]
    # chunk 앞의 "제목 경로 / 태그" 머리말은 빼고 본문만
    body = best.split("\n\n", 1)[-1]
    body = re.sub(r"\s+", " ", body).strip()
    return body[:SNIPPET_CHARS] + ("…" if len(body) > SNIPPET_CHARS else "")


def _text(msg):
    content = msg.content
    if isinstance(content, str):
        return content
    return "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in content)


def ask(question):
    """→ {"answer": str, "sources": [{post_id, title, heading, snippet, score, url, source_url}]}"""
    hits = store.search(question)
    if not hits:
        return {"answer": NO_ANSWER, "sources": []}

    msg = _llm().invoke([
        ("system", SYSTEM_PROMPT),
        ("human", f"[게시글]\n{_context(hits)}\n\n[질문]\n{question}"),
    ])
    answer = _text(msg).strip()

    cited = {int(n) for n in re.findall(r"\[(\d+)\]", answer)}
    sources = [{
        "post_id": h["post_id"],
        "title": h["title"],
        "heading": h["heading"],
        "snippet": _snippet(h),
        "score": round(h["score"], 3),
        "url": f"/posts/{h['post_id']}",
        "source_url": h["source_url"],
    } for h in hits if h["post_id"] in cited]
    return {"answer": answer, "sources": sources}
