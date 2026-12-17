"""게시판 API 테스트. 로컬 MongoDB의 별도 테스트 DB를 쓰고 끝나면 지운다."""

import sys
from pathlib import Path

import pytest
from pymongo.errors import PyMongoError

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import api  # noqa: E402
from app import create_app  # noqa: E402

TEST_DB = "ai_board_assistant_test"

POST = {
    "title": "포인터와 배열은 어떻게 다른가요?",
    "body": "배열 이름이 포인터처럼 쓰이는 이유가 궁금합니다.",
    "author": "student01",
    "tags": ["C", "포인터"],
}


@pytest.fixture
def client():
    app = create_app({"MONGO_DB": TEST_DB, "TESTING": True})
    mongo = app.extensions["mongo_client"]
    try:
        mongo.drop_database(TEST_DB)
    except PyMongoError:
        pytest.skip("MongoDB에 연결할 수 없습니다.")
    yield app.test_client()
    mongo.drop_database(TEST_DB)


def test_empty_list(client):
    res = client.get("/api/posts")
    assert res.status_code == 200
    assert res.get_json() == {"posts": []}


def test_create_and_get_post(client):
    res = client.post("/api/posts", json=POST)
    assert res.status_code == 201
    created = res.get_json()
    assert created["title"] == POST["title"]
    assert created["tags"] == POST["tags"]
    assert created["comments"] == []
    assert len(created["created_at"]) == len("2026-08-05T09:30:00")

    res = client.get(f"/api/posts/{created['id']}")
    assert res.status_code == 200
    assert res.get_json() == created


def test_list_is_newest_first_without_body(client):
    first = client.post("/api/posts", json=POST).get_json()
    second = client.post("/api/posts", json={**POST, "title": "두 번째 글"}).get_json()

    posts = client.get("/api/posts").get_json()["posts"]
    assert [p["id"] for p in posts] == [second["id"], first["id"]]
    assert set(posts[0]) == {"id", "title", "author", "tags", "comment_count", "created_at"}
    assert posts[0]["comment_count"] == 0


def test_tags_are_trimmed_and_deduplicated(client):
    res = client.post("/api/posts", json={**POST, "tags": [" C ", "C", "", "스택"]})
    assert res.get_json()["tags"] == ["C", "스택"]


def test_tags_are_optional(client):
    post = {k: v for k, v in POST.items() if k != "tags"}
    res = client.post("/api/posts", json=post)
    assert res.status_code == 201
    assert res.get_json()["tags"] == []


@pytest.mark.parametrize(
    "patch",
    [
        {"title": ""},
        {"title": "   "},
        {"body": None},
        {"author": 123},
        {"title": "가" * 201},
        {"tags": "C,포인터"},
        {"tags": [1, 2]},
    ],
)
def test_create_post_rejects_bad_input(client, patch):
    res = client.post("/api/posts", json={**POST, **patch})
    assert res.status_code == 400
    assert res.get_json()["error"]
    assert client.get("/api/posts").get_json() == {"posts": []}


def test_create_post_rejects_non_json(client):
    res = client.post("/api/posts", data="title=x")
    assert res.status_code == 400


def test_add_comment(client):
    post = client.post("/api/posts", json=POST).get_json()

    res = client.post(
        f"/api/posts/{post['id']}/comments",
        json={"author": "student02", "body": "배열 이름은 첫 원소의 주소로 변환됩니다."},
    )
    assert res.status_code == 201
    comment = res.get_json()
    assert comment["author"] == "student02"

    detail = client.get(f"/api/posts/{post['id']}").get_json()
    assert detail["comments"] == [comment]
    assert client.get("/api/posts").get_json()["posts"][0]["comment_count"] == 1


def test_comment_rejects_bad_input(client):
    post = client.post("/api/posts", json=POST).get_json()
    res = client.post(f"/api/posts/{post['id']}/comments", json={"author": "a", "body": " "})
    assert res.status_code == 400


@pytest.mark.parametrize("post_id", ["not-an-id", "0123456789abcdef01234567"])
def test_missing_post_is_404(client, post_id):
    assert client.get(f"/api/posts/{post_id}").status_code == 404
    res = client.post(f"/api/posts/{post_id}/comments", json={"author": "a", "body": "b"})
    assert res.status_code == 404
    assert res.get_json()["error"]


def test_unknown_api_path_returns_json(client):
    res = client.get("/api/nope")
    assert res.status_code == 404
    assert "error" in res.get_json()


# AI 경로는 OpenAI를 실제로 부르지 않는 범위만 확인한다.
# 입력 검증은 호출 전에 끝나고, 호출 자체는 가짜 함수로 바꿔서 연결만 본다.
@pytest.mark.parametrize(
    "path, field, limit",
    [("/api/rag/ask", "question", 500), ("/api/agent/run", "request", 11_000)],
)
def test_ai_endpoints_validate_input(client, path, field, limit):
    for body in ({}, {field: "   "}, {field: 1}, {field: "가" * (limit + 1)}):
        res = client.post(path, json=body)
        assert res.status_code == 400
        assert res.get_json()["error"]


def test_rag_ask_returns_answer(client, monkeypatch):
    seen = []
    result = {"answer": "답변", "sources": [{"id": "1", "title": "제목"}]}
    monkeypatch.setattr(api.rag, "ask", lambda question: seen.append(question) or result)
    res = client.post("/api/rag/ask", json={"question": "  질문  "})
    assert res.status_code == 200
    assert res.get_json() == result
    assert seen == ["질문"]


def test_agent_run_returns_review(client, monkeypatch):
    seen = []
    result = {"title": "추천 제목", "tags": ["C"], "tools_used": []}
    monkeypatch.setattr(api.agent, "run", lambda request: seen.append(request) or result)
    res = client.post("/api/agent/run", json={"request": "초안"})
    assert res.status_code == 200
    assert res.get_json() == result
    assert seen == ["초안"]


def test_agent_error_becomes_502(client, monkeypatch):
    def fail(request):
        raise api.agent.AgentError("MCP 서버에 연결하지 못했습니다.")

    monkeypatch.setattr(api.agent, "run", fail)
    res = client.post("/api/agent/run", json={"request": "초안"})
    assert res.status_code == 502
    assert res.get_json() == {"error": "MCP 서버에 연결하지 못했습니다."}


@pytest.mark.parametrize("path", ["/", "/write", "/assistant", "/posts/0123456789abcdef01234567"])
def test_pages_render(client, path):
    res = client.get(path)
    assert res.status_code == 200
    assert "AI 게시판 도우미" in res.get_data(as_text=True)
