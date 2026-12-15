"""검색된 게시글을 근거로 Gemini가 답하고, 답변이 인용한 글을 출처로 돌려준다."""
import re

import llm
from rag import store

NO_ANSWER = "게시판에 관련 글이 없어요."
SNIPPET_CHARS = 150

SYSTEM_PROMPT = f"""너는 개발 공부 게시판의 AI 도우미다. 아래 [게시글] 내용만 근거로 한국어로 답한다.

규칙
- [게시글]에 없는 내용은 지어내지 않는다.
- 질문에 일부라도 답할 수 있는 내용이 [게시글]에 있으면, 그 범위 안에서 답하고 게시글에 없는 부분은 "게시글에는 나와 있지 않다"고 밝힌다.
- [게시글]이 질문과 전혀 관련이 없을 때만 정확히 "{NO_ANSWER}"라고만 답한다.
- 근거로 쓴 문장 끝에 글 번호를 [36]처럼 대괄호로 붙인다. 여러 글이면 [35][39]처럼 쓴다.
- 핵심부터 간결하게 답하고, 필요하면 목록이나 코드 블록(마크다운)을 쓴다."""


def _context(hits):
    blocks = []
    for h in hits:
        body = "\n\n".join(c["text"] for c in h["chunks"])
        blocks.append(f"[게시글 {h['post_id']}] {h['title']}\n{body}")
    return "\n\n---\n\n".join(blocks)


def snippet(hit, limit=SNIPPET_CHARS):
    best = max(hit["chunks"], key=lambda c: c["score"])["text"]
    # chunk 앞의 "제목 경로 / 태그" 머리말은 빼고 본문만
    body = best.split("\n\n", 1)[-1]
    body = re.sub(r"\s+", " ", body).strip()
    return body[:limit] + ("…" if len(body) > limit else "")


def ask(question):
    """→ {"answer": str, "sources": [{post_id, title, heading, snippet, score, url, source_url}]}"""
    hits = store.search(question)
    if not hits:
        return {"answer": NO_ANSWER, "sources": []}

    msg = llm.chat().invoke([
        ("system", SYSTEM_PROMPT),
        ("human", f"[게시글]\n{_context(hits)}\n\n[질문]\n{question}"),
    ])
    answer = llm.text_of(msg).strip()

    cited = {int(n) for n in re.findall(r"\[(\d+)\]", answer)}
    sources = [{
        "post_id": h["post_id"],
        "title": h["title"],
        "heading": h["heading"],
        "snippet": snippet(h),
        "score": round(h["score"], 3),
        "url": f"/posts/{h['post_id']}",
        "source_url": h["source_url"],
    } for h in hits if h["post_id"] in cited]
    return {"answer": answer, "sources": sources}
