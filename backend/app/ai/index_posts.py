"""Prepare document snapshots; optionally create embeddings. No DB writes."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from .rag import build_documents


def load_posts(use_seed: bool = False) -> list[dict]:
    if use_seed:
        from ..seed import SEED_POSTS

        return [
            {"id": index, "title": title, "body": body, "tags": tags,
             "comments": [{"author": "seed", "body": comment}]}
            for index, (title, tags, body, comment) in enumerate(SEED_POSTS, start=1)
        ]

    from sqlalchemy import select
    from sqlalchemy.orm import selectinload
    from ..database import SessionLocal
    from ..models import Post

    with SessionLocal() as db:
        posts = db.scalars(select(Post).options(selectinload(Post.comments)).order_by(Post.id)).all()
        return [
            {"id": post.id, "title": post.title, "body": post.body, "tags": post.tags,
             "comments": [{"author": comment.author, "body": comment.body} for comment in post.comments]}
            for post in posts
        ]


def main():
    parser = argparse.ArgumentParser(description="게시판 → 문서 → chunk → 선택적으로 embedding")
    parser.add_argument("--seed", action="store_true", help="DB 접속 없이 seed 예제로 실습. ID는 실습용입니다.")
    parser.add_argument("--embed", action="store_true", help="유료 API로 각 chunk의 embedding을 생성해 저장")
    parser.add_argument("--limit", type=int, help="처리할 게시글 수. 처음에는 1로 실행하세요.")
    parser.add_argument("--chunk-size", type=int, default=800)
    parser.add_argument("--overlap", type=int, default=150)
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit은 1 이상이어야 합니다.")
    if args.chunk_size < 1 or not 0 <= args.overlap < args.chunk_size:
        parser.error("0 <= overlap < chunk-size여야 합니다.")

    from sqlalchemy.exc import SQLAlchemyError

    try:
        posts = load_posts(args.seed)
    except SQLAlchemyError:
        parser.exit(1, "DB 조회 실패: backend/.env와 테이블 생성 여부를 확인하세요.\n")
    if args.limit is not None:
        posts = posts[:args.limit]
    if not posts:
        parser.exit(1, "게시글이 없습니다. seed를 넣거나 --seed로 문서 변환을 연습하세요.\n")
    chunks = [chunk for post in posts for chunk in build_documents(post, args.chunk_size, args.overlap)]
    model = None
    if args.embed:
        from .llm import AIError, embed_texts
        from ..config import settings

        try:
            vectors = embed_texts([chunk["text"] for chunk in chunks])
        except AIError as error:
            parser.exit(1, f"embedding 실패: {error}\n")
        for chunk, vector in zip(chunks, vectors, strict=True):
            chunk["embedding"] = vector
        model = settings.embedding_model

    # Day 2 snapshots are not yet a production vector store or a RAG endpoint.
    output = Path(__file__).resolve().parents[3] / ".local" / (
        "day2-index.json" if args.embed else "day2-documents.json"
    )
    snapshot = {
        "source": "seed-example" if args.seed else "database",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "embedding_model": model,
        "chunk_size": args.chunk_size, "overlap": args.overlap,
        "post_count": len(posts), "chunks": chunks,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(".tmp")
    temporary.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(output)
    print(f"게시글 {len(posts)}개 → chunk {len(chunks)}개 / embedding: {bool(model)}")
    print(f"저장: {output}")
    print(f"첫 chunk:\n{chunks[0]['text'][:400]}")


if __name__ == "__main__":
    main()
