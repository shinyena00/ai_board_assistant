"""seed_posts.json의 글을 MongoDB에 넣는다.

실행: python -m seed.seed           (기존 posts를 지우고 다시 넣음)
seed 글은 ryongcoding.tistory.com 공개 글(회고/WIL 제외) 49개와 예시 댓글이다.
"""
import json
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


if __name__ == "__main__":
    main()
