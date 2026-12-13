from datetime import datetime, timezone

from pgvector.sqlalchemy import Vector
from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base
from .config import settings


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Post(Base):
    __tablename__ = "posts"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    author: Mapped[str] = mapped_column(String(50))
    tags: Mapped[list[str]] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"), default=list
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, index=True
    )
    # 일반 작성 글은 비워두며 seed 재실행 시 중복 생성을 막습니다.
    seed_key: Mapped[str | None] = mapped_column(String(80), unique=True)
    comments: Mapped[list["Comment"]] = relationship(
        back_populates="post",
        cascade="all, delete-orphan",
        order_by="(Comment.created_at, Comment.id)",
    )
    evidence: Mapped["ExperienceEvidence | None"] = relationship(
        back_populates="post", cascade="all, delete-orphan", uselist=False,
    )
    chunks: Mapped[list["PostChunk"]] = relationship(
        back_populates="post", cascade="all, delete-orphan",
    )


class Comment(Base):
    __tablename__ = "comments"

    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(
        ForeignKey("posts.id", ondelete="CASCADE"), index=True
    )
    author: Mapped[str] = mapped_column(String(50))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )
    post: Mapped[Post] = relationship(back_populates="comments")


class ExperienceEvidence(Base):
    __tablename__ = "experience_evidence"

    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True)
    project: Mapped[str] = mapped_column(String(200), default="개인 경험")
    evidence_status: Mapped[str] = mapped_column(String(200), default="직접 작성·확인 필요")
    sources: Mapped[list[str]] = mapped_column(JSON().with_variant(JSONB, "postgresql"), default=list)
    cautions: Mapped[list[str]] = mapped_column(JSON().with_variant(JSONB, "postgresql"), default=list)
    verified_for_draft: Mapped[bool] = mapped_column(Boolean, default=False)
    post: Mapped[Post] = relationship(back_populates="evidence")


class PostChunk(Base):
    __tablename__ = "post_chunks"
    __table_args__ = (UniqueConstraint("post_id", "chunk_index", name="uq_post_chunk_position"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), index=True)
    chunk_index: Mapped[int] = mapped_column()
    text: Mapped[str] = mapped_column(Text)
    embedding_model: Mapped[str] = mapped_column(String(150), index=True)
    content_hash: Mapped[str] = mapped_column(String(64))
    # 테스트용 SQLite만 JSON을 쓰고 실제 PostgreSQL은 pgvector 타입을 사용합니다.
    embedding: Mapped[list[float]] = mapped_column(Vector(settings.embedding_dimensions).with_variant(JSON, "sqlite"))
    post: Mapped[Post] = relationship(back_populates="chunks")
