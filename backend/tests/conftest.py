import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app


@pytest.fixture
def db():
    # Only tests use SQLite by default. App runtime always uses PostgreSQL.
    # TEST_DATABASE_URL must point to an EMPTY, DEDICATED test database.
    url = os.environ.get("TEST_DATABASE_URL", "sqlite://")
    options = {"poolclass": StaticPool, "connect_args": {"check_same_thread": False}} if url == "sqlite://" else {}
    test_engine = create_engine(url, **options)
    # Check all tables before creating anything; never alter a partially populated DB.
    if any(inspect(test_engine).has_table(name) for name in Base.metadata.tables):
        test_engine.dispose()
        raise RuntimeError("테이블이 없는 전용 테스트 DB만 사용할 수 있습니다.")
    Base.metadata.create_all(test_engine, checkfirst=False)
    try:
        with Session(test_engine, expire_on_commit=False) as session:
            yield session
    finally:
        Base.metadata.drop_all(test_engine)
        test_engine.dispose()


@pytest.fixture
def client(db):
    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    try:
        # No context manager: avoid app startup connecting to the user's database.
        with_lifespan_disabled = TestClient(app)
        yield with_lifespan_disabled
        with_lifespan_disabled.close()
    finally:
        app.dependency_overrides.clear()
