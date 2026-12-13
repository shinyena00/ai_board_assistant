import json
from pathlib import Path
from unittest.mock import Mock

import pytest
from sqlalchemy import func, select

from app import migrate_career
from app.config import settings
from app.models import Comment, ExperienceEvidence, Post, PostChunk
from app.seed import CAREER_POSTS, seed_posts


def old_post(db):
    post = Post(title="기존 질문", body="기존 본문", author="원래 작성자", tags=["원본"])
    post.comments.append(Comment(author="기존 댓글 작성자", body="복원할 댓글"))
    post.evidence = ExperienceEvidence(project="기존 프로젝트", evidence_status="기존 근거", sources=["https://example.com/original"], cautions=["기존 주의사항"], verified_for_draft=False)
    post.chunks.append(PostChunk(chunk_index=0, text="복원할 chunk", embedding_model=settings.embedding_model, content_hash="a" * 64, embedding=[0.1] * settings.embedding_dimensions))
    db.add(post)
    db.commit()
    return post.id


def test_career_seed_has_sources_and_no_private_paths():
    assert len(CAREER_POSTS) >= 30
    assert len({post["seed_key"] for post in CAREER_POSTS}) == len(CAREER_POSTS)
    assert all(post["author"] == "유재성" and post["sources"] for post in CAREER_POSTS)
    assert all(len(post["tags"]) <= 10 and all(len(tag) <= 30 for tag in post["tags"]) for post in CAREER_POSTS)
    assert all("C:/Users/" not in json.dumps(post, ensure_ascii=False) for post in CAREER_POSTS)
    assert all("확인" in post["body"] and "출처" in post["body"] for post in CAREER_POSTS)
    assert any(not post["verified_for_draft"] for post in CAREER_POSTS)


def test_seed_can_be_rolled_back_by_outer_transaction(db):
    assert seed_posts(db, commit=False) == len(CAREER_POSTS)
    db.rollback()
    assert db.scalar(select(func.count(Post.id))) == 0
    assert db.scalar(select(func.count(Comment.id))) == 0
    assert db.scalar(select(func.count(ExperienceEvidence.post_id))) == 0


def test_backup_replace_and_restore_all_related_tables(db, tmp_path):
    original_id = old_post(db)
    backup, count = migrate_career.replace_data(db, backup_directory=tmp_path)
    db.commit()
    assert count == len(CAREER_POSTS)
    assert backup.exists() and backup.with_suffix(".json.sha256").exists()
    original = migrate_career.read_backup(backup)
    assert original["tables"]["posts"][0]["title"] == "기존 질문"
    assert original["tables"]["comments"][0]["body"] == "복원할 댓글"
    assert original["tables"]["post_chunks"][0]["text"] == "복원할 chunk"
    assert set(original["database"]) == {"host", "port", "name"}
    assert db.scalar(select(func.count(Post.id))) == len(CAREER_POSTS)
    assert db.scalar(select(func.count(PostChunk.id))) == 0

    current_backup, restored = migrate_career.replace_data(db, backup_directory=tmp_path, restore=original)
    db.commit()
    db.expire_all()
    assert restored == 1
    assert len(migrate_career.read_backup(current_backup)["tables"]["posts"]) == len(CAREER_POSTS)
    assert db.get(Post, original_id).title == "기존 질문"
    assert db.scalar(select(func.count(Post.id))) == 1
    assert db.scalar(select(func.count(Comment.id))) == 1
    assert db.scalar(select(func.count(ExperienceEvidence.post_id))) == 1
    assert db.scalar(select(func.count(PostChunk.id))) == 1


def test_backup_failure_never_deletes_old_rows(db, tmp_path, monkeypatch):
    original_id = old_post(db)
    monkeypatch.setattr(migrate_career, "write_backup", Mock(side_effect=OSError("백업 파일 기록 실패")))
    with pytest.raises(OSError):
        migrate_career.replace_data(db, backup_directory=tmp_path)
    db.rollback()
    assert db.get(Post, original_id).body == "기존 본문"
    assert db.scalar(select(func.count(PostChunk.id))) == 1


def test_failed_seed_rolls_back_old_rows(db, tmp_path, monkeypatch):
    original_id = old_post(db)
    monkeypatch.setattr(migrate_career, "seed_posts", Mock(side_effect=RuntimeError("등록 실패")))
    with pytest.raises(RuntimeError):
        migrate_career.replace_data(db, backup_directory=tmp_path)
    db.rollback()
    assert db.get(Post, original_id).body == "기존 본문"
    assert db.scalar(select(func.count(Comment.id))) == 1


def test_restore_rejects_modified_backup(db, tmp_path):
    old_post(db)
    backup = migrate_career.write_backup(db, tmp_path)
    backup.write_bytes(backup.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="체크섬"):
        migrate_career.read_backup(backup)


def test_cli_refuses_other_database():
    connection = Mock()
    connection.dialect.name = "postgresql"
    connection.execute.return_value.mappings.return_value.one.return_value = {"database": "production", "host": "127.0.0.1", "port": 5432}
    with pytest.raises(ValueError, match="ai_board"):
        migrate_career.database_identity(connection)


def test_dry_run_never_creates_tables_or_replaces_data(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["app.migrate_career"])
    connection = Mock()
    context = Mock()
    context.__enter__ = Mock(return_value=connection)
    context.__exit__ = Mock(return_value=False)
    engine = Mock()
    engine.connect.return_value = context
    monkeypatch.setattr(migrate_career, "engine", engine)
    monkeypatch.setattr(migrate_career, "database_identity", Mock(return_value={"database": "ai_board", "host": "127.0.0.1", "port": 5432}))
    inspector = Mock()
    inspector.has_table.return_value = False
    monkeypatch.setattr(migrate_career, "inspect", Mock(return_value=inspector))
    replace = Mock()
    monkeypatch.setattr(migrate_career, "replace_data", replace)
    create = Mock()
    monkeypatch.setattr(migrate_career.Base.metadata, "create_all", create)
    migrate_career.main()
    replace.assert_not_called()
    create.assert_not_called()
    assert "조회만 완료" in capsys.readouterr().out
