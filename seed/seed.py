"""seed_posts.json의 글을 MongoDB에 넣는다.

실행: python -m seed.seed             (기존 posts를 지우고 다시 넣은 뒤 벡터 인덱스 전체 재생성)
      python -m seed.seed --no-index  (DB만 넣고 인덱싱은 건너뜀)
seed 글은 ryongcoding.tistory.com 공개 글(회고/WIL 제외) 48개와 예시 댓글이다.
"""
import json
import sys
from pathlib import Path

import db


def main():
    data = json.loads((Path(__file__).parent / "seed_posts.json").read_text(encoding="utf-8"))
    db.posts.delete_many({})
    db.counters.delete_one({"_id": "posts"})
    for p in data:
        db.create_post(
            title=p["title"], body=p["body"], author=p["author"], tags=p["tags"],
            created_at=p["created_at"], source_url=p.get("source_url"), comments=p["comments"],
        )
    db.posts.create_index("tags")
    db.posts.create_index("created_at")
    print(f"{len(data)}개 게시글을 넣었습니다 (DB: {db.db.name})")

    if "--no-index" in sys.argv:
        print("벡터 인덱싱은 건너뜀 (나중에 python -m rag.reindex)")
        return
    from rag import store
    print("벡터 인덱스를 다시 만듭니다 (무료 구간 한도 때문에 몇 분 걸려요)")
    n_posts, n_chunks = store.reindex_all(
        on_progress=lambda done, total: print(f"  임베딩 {done}/{total}", flush=True))
    print(f"글 {n_posts}개 → chunk {n_chunks}개 인덱싱 완료")


if __name__ == "__main__":
    main()
