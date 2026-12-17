"""seed/posts.json의 게시글을 MongoDB에 넣는다.

    python seed.py           # posts 컬렉션이 비어 있을 때만 넣는다
    python seed.py --reset   # posts 컬렉션을 비우고 다시 넣는다
"""

import argparse
import json
from pathlib import Path

import db
from app import create_app

SEED_FILE = Path(__file__).parent / "seed" / "posts.json"


def load_seed():
    posts = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    for post in posts:
        post["created_at"] = db.from_iso(post["created_at"])
        for comment in post["comments"]:
            comment["created_at"] = db.from_iso(comment["created_at"])
    return posts


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--reset", action="store_true", help="기존 게시글을 모두 지우고 다시 넣는다"
    )
    args = parser.parse_args()

    app = create_app()
    database = app.extensions["mongo_db"]
    existing = database.posts.count_documents({})

    if existing and not args.reset:
        print(f"게시글이 이미 {existing}개 있습니다. 다시 넣으려면 --reset을 붙이세요.")
        return
    if args.reset:
        database.posts.delete_many({})
        print(f"기존 게시글 {existing}개를 지웠습니다.")

    posts = load_seed()
    database.posts.insert_many(posts)
    db.ensure_indexes(database)
    print(f"{database.name}.posts에 게시글 {len(posts)}개를 넣었습니다.")


if __name__ == "__main__":
    main()
