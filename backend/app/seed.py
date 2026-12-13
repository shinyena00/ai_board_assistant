"""python -m app.seed로 개인 경험 데이터를 추가합니다. 기존 데이터 삭제는 별도 전환 명령을 사용합니다."""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import Base, SessionLocal, engine
from .models import Comment, ExperienceEvidence, Post


DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "career_experiences.json"
CAREER_DATA = json.loads(DATA_PATH.read_text(encoding="utf-8"))
CAREER_POSTS = CAREER_DATA["posts"]

# 기존 문서 변환 실습의 --seed 옵션에서 사용하는 네 항목 형식을 유지합니다.
SEED_POSTS = [
    (item["title"], item["tags"], item["body"], item["review_note"])
    for item in CAREER_POSTS
]


def seed_posts(db: Session, *, commit: bool = True) -> int:
    """이미 등록한 경험은 건너뛰며, 전환 작업에서는 외부 트랜잭션을 사용합니다."""
    existing = set(db.scalars(select(Post.seed_key).where(Post.seed_key.is_not(None))))
    imported_at = datetime.now(timezone.utc)
    added = 0
    for index, item in enumerate(CAREER_POSTS):
        if item["seed_key"] in existing:
            continue
        post = Post(
            seed_key=item["seed_key"], title=item["title"], body=item["body"],
            tags=list(item["tags"]), author=item["author"],
            created_at=imported_at + timedelta(microseconds=index),
        )
        post.evidence = ExperienceEvidence(
            project=item["project"], evidence_status=item["evidence_status"],
            sources=list(item["sources"]), cautions=list(item["cautions"]),
            verified_for_draft=item["verified_for_draft"],
        )
        post.comments.append(Comment(
            author="검토 메모", body=item["review_note"], created_at=post.created_at,
        ))
        db.add(post)
        added += 1
    if commit:
        db.commit()
    else:
        db.flush()
    return added


if __name__ == "__main__":
    from sqlalchemy.exc import SQLAlchemyError

    try:
        Base.metadata.create_all(engine)
        with SessionLocal() as db:
            added = seed_posts(db)
        print(f"개인 경험 등록 완료: {added}개 추가 / 준비된 기록 {len(CAREER_POSTS)}개")
        print("이 명령은 기존 게시글을 삭제하지 않습니다. 전환은 python -m app.migrate_career를 사용하세요.")
    except SQLAlchemyError:
        raise SystemExit("경험 등록 실패: backend/.env, DB 연결 및 새 테이블 생성 상태를 확인하세요.") from None
