from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session, selectinload

from .models import Comment, Post, PostChunk
from .schemas import BoardStats, CommentCreate, PostCreate, PostPage, PostSummary


def list_posts(db: Session, *, q: str, page: int, page_size: int) -> PostPage:
    filters = []
    if q.strip():
       
        term = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{term}%"
        filters.append(or_(Post.title.ilike(pattern, escape="\\"), Post.body.ilike(pattern, escape="\\")))

    total = db.scalar(select(func.count(Post.id)).where(*filters)) or 0
    comment_counts = (
        select(Comment.post_id, func.count(Comment.id).label("count"))
        .group_by(Comment.post_id)
        .subquery()
    )
    rows = db.execute(
        select(Post, func.coalesce(comment_counts.c.count, 0))
        .options(selectinload(Post.evidence))
        .outerjoin(comment_counts, Post.id == comment_counts.c.post_id)
        .where(*filters)
        .order_by(Post.created_at.desc(), Post.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return PostPage(
        items=[
            PostSummary(
                id=post.id, title=post.title, body=post.body, author=post.author,
                tags=post.tags, created_at=post.created_at, comment_count=count, evidence=post.evidence,
            )
            for post, count in rows
        ],
        total=total, page=page, page_size=page_size,
    )


def get_post(db: Session, post_id: int) -> Post | None:
    return db.scalar(
        select(Post).options(selectinload(Post.comments), selectinload(Post.evidence)).where(Post.id == post_id)
    )


def create_post(db: Session, payload: PostCreate) -> Post:
    post = Post(**payload.model_dump())
    db.add(post)
    db.commit()
    db.refresh(post)
    return post


def create_comment(db: Session, post_id: int, payload: CommentCreate) -> Comment:
    comment = Comment(post_id=post_id, **payload.model_dump())
    db.add(comment)
    # 댓글도 RAG 근거에 포함되므로 변경 후에는 과거 인덱스를 사용하지 않습니다.
    db.execute(delete(PostChunk).where(PostChunk.post_id == post_id))
    db.commit()
    db.refresh(comment)
    return comment


def get_stats(db: Session) -> BoardStats:
    return BoardStats(
        posts=db.scalar(select(func.count(Post.id))) or 0,
        comments=db.scalar(select(func.count(Comment.id))) or 0,
    )
