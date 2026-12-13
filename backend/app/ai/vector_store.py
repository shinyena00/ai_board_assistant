"""경험 문서를 PostgreSQL pgvector에 저장하고 코사인 유사도로 검색합니다."""

import argparse
from collections.abc import Callable
import hashlib
import json
import math
import time

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, selectinload

from ..config import settings
from ..models import Post, PostChunk
from . import llm
from .rag import build_documents


def post_snapshot(post: Post) -> dict:
    evidence = post.evidence
    return {
        "id": post.id, "title": post.title, "body": post.body, "tags": post.tags,
        "comments": [{"author": item.author, "body": item.body} for item in post.comments],
        "evidence": None if evidence is None else {
            "project": evidence.project, "evidence_status": evidence.evidence_status,
            "sources": evidence.sources, "cautions": evidence.cautions,
            "verified_for_draft": evidence.verified_for_draft,
        },
    }


def content_hash(snapshot: dict) -> str:
    encoded = json.dumps(snapshot, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def load_post(db: Session, post_id: int) -> Post | None:
    return db.scalar(
        select(Post).where(Post.id == post_id)
        .options(selectinload(Post.comments), selectinload(Post.evidence))
        .execution_options(populate_existing=True)
    )


def validate_vector(vector: list[float]) -> None:
    if len(vector) != settings.embedding_dimensions:
        raise llm.AIError(f"embedding 차원이 {settings.embedding_dimensions}과 일치하지 않습니다.")
    if any(not math.isfinite(float(value)) for value in vector):
        raise llm.AIError("embedding에 유효하지 않은 숫자가 포함되어 있습니다.")
    if not any(float(value) != 0 for value in vector):
        raise llm.AIError("크기가 0인 embedding은 검색에 사용할 수 없습니다.")


def index_post(
    db: Session, post_id: int, *, resume: bool = True,
    embedder: Callable[[list[str]], list[list[float]]] | None = None,
) -> dict:
    """한 게시글의 전체 벡터가 준비된 후에만 기존 인덱스를 교체합니다."""
    post = load_post(db, post_id)
    if post is None:
        raise llm.AIError("인덱싱할 게시글을 찾을 수 없습니다.")
    snapshot = post_snapshot(post)
    source_hash = content_hash(snapshot)
    documents = build_documents(snapshot)
    current = db.scalars(select(PostChunk).where(PostChunk.post_id == post_id)).all()
    if resume and len(current) == len(documents) and all(
        chunk.content_hash == source_hash and chunk.embedding_model == settings.embedding_model
        for chunk in current
    ):
        return {"post_id": post_id, "status": "skipped", "chunks": len(current)}

    # 외부 API 응답을 기다리는 동안 읽기 트랜잭션을 오래 유지하지 않습니다.
    db.rollback()
    embed = embedder or llm.embed_texts
    vectors = embed([document["text"] for document in documents])
    if len(vectors) != len(documents):
        raise llm.AIError("문서와 embedding 개수가 일치하지 않습니다.")
    for vector in vectors:
        validate_vector(vector)

    try:
        latest = load_post(db, post_id)
        if latest is None or content_hash(post_snapshot(latest)) != source_hash:
            raise llm.AIError("인덱싱 중 경험 기록이 변경되었습니다. 다시 실행해 주세요.")
        db.execute(delete(PostChunk).where(PostChunk.post_id == post_id))
        db.add_all([
            PostChunk(
                post_id=post_id, chunk_index=document["chunk_index"], text=document["text"],
                embedding_model=settings.embedding_model, content_hash=source_hash, embedding=vector,
            )
            for document, vector in zip(documents, vectors, strict=True)
        ])
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"post_id": post_id, "status": "indexed", "chunks": len(documents)}


def cosine_similarity(left: list[float], right: list[float]) -> float:
    left_norm = math.sqrt(sum(float(value) ** 2 for value in left))
    right_norm = math.sqrt(sum(float(value) ** 2 for value in right))
    if not left_norm or not right_norm:
        return -1.0
    return sum(float(a) * float(b) for a, b in zip(left, right, strict=True)) / (left_norm * right_norm)


def search_chunks(db: Session, question: str, top_k: int = 5) -> list[dict]:
    """실제 실행에서는 pgvector의 코사인 거리 연산자로 후보를 정렬합니다."""
    filters = PostChunk.embedding_model == settings.embedding_model
    if not db.scalar(select(func.count(PostChunk.id)).where(filters)):
        return []
    vector = llm.embed_texts([question])[0]
    validate_vector(vector)
    if db.bind.dialect.name == "postgresql":
        distance = PostChunk.embedding.cosine_distance(vector)
        rows = db.execute(
            select(PostChunk, distance.label("distance"))
            .where(filters).order_by(distance, PostChunk.id).limit(max(50, top_k * 10))
        ).all()
        candidates = [(chunk, 1.0 - float(distance)) for chunk, distance in rows]
    else:
        # 단위 테스트만 SQLite JSON 벡터를 사용하며 서비스에는 이 경로가 쓰이지 않습니다.
        chunks = db.scalars(select(PostChunk).where(filters)).all()
        candidates = sorted(
            [(chunk, cosine_similarity(vector, chunk.embedding)) for chunk in chunks],
            key=lambda pair: pair[1], reverse=True,
        )
    results = []
    snapshots = {}
    for chunk, score in candidates:
        if score < settings.rag_min_similarity:
            continue
        if chunk.post_id not in snapshots:
            post = load_post(db, chunk.post_id)
            snapshots[chunk.post_id] = (post, content_hash(post_snapshot(post))) if post else (None, None)
        post, current_hash = snapshots[chunk.post_id]
        if post is None or chunk.content_hash != current_hash:
            continue
        evidence = post.evidence
        results.append({
            "post_id": post.id, "title": post.title, "project": evidence.project if evidence else "개인 경험",
            "text": chunk.text, "score": round(max(-1.0, min(1.0, score)), 6),
            "evidence_status": evidence.evidence_status if evidence else "직접 작성·확인 필요",
            "sources": evidence.sources if evidence else [], "cautions": evidence.cautions if evidence else [],
            "verified_for_draft": evidence.verified_for_draft if evidence else False,
        })
        if len(results) >= top_k:
            break
    return results


def index_status(db: Session) -> dict:
    return {
        "posts": db.scalar(select(func.count(Post.id))) or 0,
        "indexed_posts": db.scalar(select(func.count(func.distinct(PostChunk.post_id))).where(PostChunk.embedding_model == settings.embedding_model)) or 0,
        "chunks": db.scalar(select(func.count(PostChunk.id)).where(PostChunk.embedding_model == settings.embedding_model)) or 0,
        "embedding_model": settings.embedding_model, "dimensions": settings.embedding_dimensions,
    }


def main():
    parser = argparse.ArgumentParser(description="경험 문서를 pgvector에 저장합니다. 완료한 글은 재실행 시 건너뜁니다.")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--batch-size", type=int, default=1, help="진행 보고를 묶는 게시글 수")
    parser.add_argument("--resume", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--request-interval", type=float, default=4.2, help="무료 호출 한도를 고려한 embedding 요청 간 간격(초)")
    parser.add_argument("--max-retries", type=int, default=2)
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1 or args.batch_size < 1 or args.request_interval < 0 or args.max_retries < 0:
        parser.error("limit·batch-size는 양수, 간격·재시도 횟수는 0 이상이어야 합니다.")

    from sqlalchemy.exc import SQLAlchemyError
    from ..database import Base, SessionLocal, engine

    last_request = 0.0

    def paced_embed(texts):
        nonlocal last_request
        vectors = []
        for text in texts:
            for attempt in range(args.max_retries + 1):
                time.sleep(max(0.0, args.request_interval - (time.monotonic() - last_request)))
                try:
                    last_request = time.monotonic()
                    vectors.extend(llm.embed_texts([text]))
                    break
                except llm.AIError as error:
                    retryable = error.status_code == 429 or error.status_code in {500, 502, 503, 504}
                    if not retryable or attempt == args.max_retries:
                        raise
                    delay = min(60, 10 * (2 ** attempt))
                    print(f"일시 오류: {delay}초 후 재시도 ({attempt + 1}/{args.max_retries})", flush=True)
                    time.sleep(delay)
        return vectors

    counts = {"indexed": 0, "skipped": 0, "failed": 0}
    try:
        Base.metadata.create_all(engine)
        with SessionLocal() as db:
            statement = select(Post.id).order_by(Post.id)
            if args.limit:
                statement = statement.limit(args.limit)
            post_ids = list(db.scalars(statement))
            db.rollback()
            for index, post_id in enumerate(post_ids, start=1):
                try:
                    result = index_post(db, post_id, resume=args.resume, embedder=paced_embed)
                    counts[result["status"]] += 1
                    print(f"[{index}/{len(post_ids)}] 게시글 {post_id}: {result['status']} ({result['chunks']} chunks)", flush=True)
                except (llm.AIError, SQLAlchemyError) as error:
                    counts["failed"] += 1
                    db.rollback()
                    message = str(error) if isinstance(error, llm.AIError) else "DB 저장 실패"
                    print(f"게시글 {post_id} 실패: {message}. 완료된 글은 보존됐으며 같은 명령으로 재개할 수 있습니다.", flush=True)
                    break
                if index % args.batch_size == 0:
                    print(f"진행: 완료 {counts['indexed']}, 건너뜀 {counts['skipped']}, 실패 {counts['failed']}", flush=True)
            print(json.dumps({**index_status(db), **counts}, ensure_ascii=False), flush=True)
        if counts["failed"]:
            raise SystemExit(1)
    except SQLAlchemyError:
        parser.exit(1, "DB 연결·pgvector 확장·테이블 상태를 확인하세요.\n")


if __name__ == "__main__":
    main()
