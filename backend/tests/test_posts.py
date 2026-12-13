from sqlalchemy import func, select

from app.models import Comment, ExperienceEvidence, Post
from app.seed import SEED_POSTS, seed_posts


def payload(**changes):
    return {
        "title": "프로세스와 스레드 질문", "body": "문맥 교환 비용이 궁금합니다.",
        "author": "학생", "tags": ["운영체제", "스레드"], **changes,
    }


def test_create_read_comment_flow(client):
    response = client.post("/api/posts", json=payload(tags=[" 운영체제 ", "운영체제"]))
    assert response.status_code == 201
    post = response.json()
    assert post["tags"] == ["운영체제"]
    assert post["comments"] == []
    post_id = post["id"]
    response = client.post(f"/api/posts/{post_id}/comments", json={"author": "동료", "body": "함께 공부해요."})
    assert response.status_code == 201
    assert response.json()["post_id"] == post_id
    detail = client.get(f"/api/posts/{post_id}").json()
    assert detail["comments"][0]["body"] == "함께 공부해요."
    assert client.get("/api/posts").json()["items"][0]["comment_count"] == 1
    assert client.get("/api/stats").json() == {"posts": 1, "comments": 1}


def test_search_pagination_and_literal_wildcards(client):
    for title in ["프로세스 질문", "TCP 질문", "진행률 100% 확인"]:
        assert client.post("/api/posts", json=payload(title=title)).status_code == 201
    data = client.get("/api/posts", params={"q": "TCP", "page_size": 1}).json()
    assert data["total"] == 1
    assert data["items"][0]["title"] == "TCP 질문"
    assert client.get("/api/posts", params={"page": 2, "page_size": 2}).json()["items"][0]["title"] == "프로세스 질문"
    assert client.get("/api/posts", params={"q": "%"}).json()["total"] == 1
    assert client.get("/api/posts", params={"q": "존재하지않음"}).json()["items"] == []


def test_missing_posts(client):
    assert client.get("/api/posts/999").status_code == 404
    assert client.post("/api/posts/999/comments", json={"author": "학생", "body": "댓글"}).status_code == 404
    assert client.get("/api/posts/0").status_code == 422


def test_input_validation(client):
    invalid = [
        payload(title="   "), payload(body="\n "), payload(author=" "),
        payload(title="가" * 201), payload(body="가" * 20001),
        payload(tags=[" "]), payload(tags=["가" * 31]),
        payload(tags=[str(i) for i in range(11)]),
    ]
    for body in invalid:
        assert client.post("/api/posts", json=body).status_code == 422
    assert client.get("/api/posts?page=0").status_code == 422
    assert client.get("/api/posts?page_size=51").status_code == 422
    assert client.get("/api/posts", params={"q": "가" * 201}).status_code == 422
    post_id = client.post("/api/posts", json=payload()).json()["id"]
    assert client.post(f"/api/posts/{post_id}/comments", json={"author": "학생", "body": " "}).status_code == 422


def test_seed_data_is_idempotent_and_searchable(db, client):
    assert len(SEED_POSTS) >= 30
    assert seed_posts(db) == len(SEED_POSTS)
    assert seed_posts(db) == 0
    assert db.scalar(select(func.count(Post.id))) == len(SEED_POSTS)
    assert db.scalar(select(func.count(Comment.id))) == len(SEED_POSTS)
    assert db.scalar(select(func.count(ExperienceEvidence.post_id))) == len(SEED_POSTS)
    data = client.get("/api/posts", params={"q": "OAuth"}).json()
    assert data["total"] >= 1
    assert all(item["comment_count"] == 1 for item in data["items"])
    assert any(len(body) > 1000 for _, _, body, _ in SEED_POSTS)


def test_health_checks_database(client):
    assert client.get("/api/health").json() == {"status": "ok", "database": "connected"}
