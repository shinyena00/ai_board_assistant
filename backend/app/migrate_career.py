"""기존 게시판을 백업하고 개인 경험으로 전환하거나 이전 백업을 복원합니다."""

import argparse
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
from uuid import uuid4

from sqlalchemy import DateTime, delete, func, inspect, insert, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .database import Base, SessionLocal, engine
from . import models
from .seed import CAREER_POSTS, seed_posts


TABLE_NAMES = {"posts", "comments", "experience_evidence", "post_chunks"}
BACKUP_DIRECTORY = Path(__file__).resolve().parents[2] / ".local" / "backups"


def target_tables():
    """외래키 의존성 순서로 이 프로젝트의 네 테이블만 선택합니다."""
    return [table for table in Base.metadata.sorted_tables if table.name in TABLE_NAMES]


def json_value(value):
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if hasattr(value, "tolist"):
        return value.tolist()
    raise TypeError(f"백업할 수 없는 데이터 타입: {type(value).__name__}")


def lock_tables(db: Session):
    """전환 중 다른 요청이 게시글을 변경하지 못하도록 잠금을 획득합니다."""
    if db.bind.dialect.name == "postgresql":
        db.execute(text("SET LOCAL lock_timeout = '10s'"))
        names = ", ".join(f'"{table.name}"' for table in target_tables())
        db.execute(text(f"LOCK TABLE {names} IN ACCESS EXCLUSIVE MODE"))


def snapshot(db: Session) -> dict:
    url = db.get_bind().url
    tables = {}
    inspector = inspect(db.connection())
    for table in target_tables():
        if inspector.has_table(table.name):
            tables[table.name] = [dict(row) for row in db.execute(select(table)).mappings()]
    return {
        "format_version": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "database": {"host": url.host, "port": url.port, "name": url.database},
        "tables": tables,
    }


def write_backup(db: Session, directory: Path = BACKUP_DIRECTORY) -> Path:
    """완전한 백업과 SHA-256 파일을 디스크에 기록한 뒤에만 경로를 반환합니다."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    name = f"career-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')}-{uuid4().hex[:8]}.json"
    destination = directory / name
    payload = json.dumps(snapshot(db), ensure_ascii=False, indent=2, default=json_value).encode("utf-8")
    digest = hashlib.sha256(payload).hexdigest()
    temporary = destination.with_suffix(".tmp")
    with temporary.open("xb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(destination)
    checksum = destination.with_suffix(".json.sha256")
    with checksum.open("x", encoding="ascii") as stream:
        stream.write(digest + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    if hashlib.sha256(destination.read_bytes()).hexdigest() != checksum.read_text(encoding="ascii").strip():
        raise RuntimeError("백업 파일의 체크섬 확인에 실패했습니다. 데이터를 변경하지 않습니다.")
    return destination


def read_backup(path: Path) -> dict:
    path = Path(path)
    payload = path.read_bytes()
    checksum = path.with_suffix(".json.sha256").read_text(encoding="ascii").strip()
    if hashlib.sha256(payload).hexdigest() != checksum:
        raise ValueError("백업 체크섬이 일치하지 않습니다.")
    data = json.loads(payload)
    if data.get("format_version") != 1 or not isinstance(data.get("tables"), dict):
        raise ValueError("지원하지 않는 백업 형식입니다.")
    definitions = {table.name: table for table in target_tables()}
    if set(data["tables"]) - set(definitions):
        raise ValueError("허용되지 않은 테이블이 백업에 포함되어 있습니다.")
    if "posts" not in data["tables"] or "comments" not in data["tables"]:
        raise ValueError("게시글 또는 댓글 테이블이 없는 백업입니다.")
    for name, rows in data["tables"].items():
        if not isinstance(rows, list):
            raise ValueError("백업 테이블의 행 형식이 올바르지 않습니다.")
        for row in rows:
            if not isinstance(row, dict) or set(row) - set(definitions[name].columns.keys()):
                raise ValueError("백업에 알 수 없는 컬럼이 있습니다.")
    return data


def clear_data(db: Session):
    """외래키의 자식 테이블부터 행만 삭제하며 테이블 자체는 삭제하지 않습니다."""
    for table in reversed(target_tables()):
        db.execute(delete(table))
    # 일괄 삭제 전 읽었던 객체가 복원·재등록된 같은 ID와 충돌하지 않게 정리합니다.
    db.expunge_all()


def restore_rows(db: Session, data: dict):
    for table in target_tables():
        for original in data["tables"].get(table.name, []):
            row = dict(original)
            for column in table.columns:
                if isinstance(column.type, DateTime) and isinstance(row.get(column.name), str):
                    row[column.name] = datetime.fromisoformat(row[column.name])
            db.execute(insert(table).values(**row))
    if db.bind.dialect.name == "postgresql":
        for table in target_tables():
            if "id" not in table.columns:
                continue
            sequence = db.scalar(text("SELECT pg_get_serial_sequence(:table, 'id')"), {"table": table.name})
            if sequence:
                next_id = (db.scalar(select(func.max(table.c.id))) or 0) + 1
                db.execute(text("SELECT setval(CAST(:sequence AS regclass), :next_id, false)"), {"sequence": sequence, "next_id": next_id})


def replace_data(db: Session, *, backup_directory: Path = BACKUP_DIRECTORY, restore: dict | None = None) -> tuple[Path, int]:
    """호출자가 연 트랜잭션 안에서 백업 후 전환합니다. 이 함수는 commit하지 않습니다."""
    lock_tables(db)
    backup = write_backup(db, backup_directory)
    clear_data(db)
    if restore is not None:
        restore_rows(db, restore)
        count = len(restore["tables"].get("posts", []))
    else:
        count = seed_posts(db, commit=False)
    return backup, count


def database_identity(connection) -> dict:
    if connection.dialect.name != "postgresql":
        raise ValueError("실제 전환 명령은 PostgreSQL에서만 실행할 수 있습니다.")
    identity = dict(connection.execute(text(
        "SELECT current_database() AS database, inet_server_addr()::text AS host, inet_server_port() AS port"
    )).mappings().one())
    if identity["database"] != "ai_board":
        raise ValueError("대상 DB가 ai_board가 아니므로 전환하지 않습니다.")
    return identity


def main():
    parser = argparse.ArgumentParser(description="기존 게시판 백업·개인 경험 전환. 기본은 조회만 합니다.")
    parser.add_argument("--apply", action="store_true", help="백업 후 기존 게시판 데이터를 실제 교체")
    parser.add_argument("--restore", type=Path, help="이전 백업으로 복원. 실제 적용에는 --apply 필요")
    args = parser.parse_args()
    try:
        restore = read_backup(args.restore) if args.restore else None
        with engine.connect() as connection:
            identity = database_identity(connection)
            print("대상 DB:", identity)
            inspector = inspect(connection)
            for table in target_tables():
                count = connection.scalar(select(func.count()).select_from(table)) if inspector.has_table(table.name) else 0
                print(f"{table.name}: {count}개")
        count = len(restore["tables"]["posts"]) if restore else len(CAREER_POSTS)
        print(f"{'복원' if restore else '개인 경험 전환'} 후 게시글: {count}개")
        if not args.apply:
            print("조회만 완료했습니다. 실제 적용하려면 --apply를 추가하세요.")
            return
        # 대상 DB를 확인한 뒤 없는 새 테이블만 만듭니다. 기존 컬럼은 변경하지 않습니다.
        Base.metadata.create_all(engine)
        with SessionLocal() as db:
            with db.begin():
                backup, count = replace_data(db, restore=restore)
        print(f"{'복원' if restore else '전환'} 완료: 게시글 {count}개")
        print(f"이전 상태 백업: {backup}")
        print(f"복구 예시: python -m app.migrate_career --restore \"{backup}\" --apply")
    except (SQLAlchemyError, OSError, ValueError, RuntimeError) as error:
        if isinstance(error, SQLAlchemyError):
            message = "DB 작업에 실패했습니다. 연결, vector 확장, 테이블 상태를 확인하세요. 데이터 변경은 롤백됩니다."
        else:
            message = str(error)
        parser.exit(1, f"실패: {message}\n")


if __name__ == "__main__":
    main()
