from unittest.mock import Mock

import pytest
from sqlalchemy import func, select

from app.ai import llm, rag, vector_store
from app.config import settings
from app.models import ExperienceEvidence, Post, PostChunk
from app.schemas import ChatRequest


def vector(axis=0):
    values = [0.0] * settings.embedding_dimensions
    values[axis] = 1.0
    return values


def experience(db, *, verified=True):
    post = Post(title="DB 동시성 병목 개선", body="파일 위치 지정 읽기와 잠금 분리를 구현했습니다.", author="유재성", tags=["DB", "동시성"])
    post.evidence = ExperienceEvidence(
        project="Mini DBMS", evidence_status="본인 계정 커밋 확인", sources=["https://github.com/example/commit/abc"],
        cautions=["HTTP 서버 성능으로 확대하지 않음"], verified_for_draft=verified,
    )
    db.add(post)
    db.commit()
    return post.id


def test_index_and_cosine_retrieval_preserve_sources(db, monkeypatch):
    post_id = experience(db)
    embed = Mock(side_effect=lambda texts: [vector() for _ in texts])
    result = vector_store.index_post(db, post_id, embedder=embed)
    assert result["status"] == "indexed"
    assert result["chunks"] >= 1
    assert vector_store.index_post(db, post_id, embedder=embed)["status"] == "skipped"
    assert embed.call_count == 1
    monkeypatch.setattr(llm, "embed_texts", lambda texts: [vector()])
    found = vector_store.search_chunks(db, "DB 병목 개선 경험", 5)
    assert found[0]["post_id"] == post_id
    assert found[0]["sources"] == ["https://github.com/example/commit/abc"]
    assert found[0]["score"] == pytest.approx(1.0)


def test_no_index_never_calls_embedding(db, monkeypatch):
    embed = Mock()
    monkeypatch.setattr(llm, "embed_texts", embed)
    assert vector_store.search_chunks(db, "DB 경험") == []
    embed.assert_not_called()


def test_low_similarity_and_changed_evidence_are_not_used(db, monkeypatch):
    post_id = experience(db)
    vector_store.index_post(db, post_id, embedder=lambda texts: [vector() for _ in texts])
    monkeypatch.setattr(llm, "embed_texts", lambda texts: [vector(1)])
    assert vector_store.search_chunks(db, "관계없는 내용") == []
    monkeypatch.setattr(llm, "embed_texts", lambda texts: [vector()])
    evidence = db.get(ExperienceEvidence, post_id)
    evidence.cautions = ["본인 역할 재확인 필요"]
    db.commit()
    assert vector_store.search_chunks(db, "DB 병목") == []


def test_comment_invalidates_old_chunks(db, client):
    post_id = experience(db)
    vector_store.index_post(db, post_id, embedder=lambda texts: [vector() for _ in texts])
    assert db.scalar(select(func.count(PostChunk.id))) > 0
    response = client.post(f"/api/posts/{post_id}/comments", json={"author": "유재성", "body": "담당 범위를 보완했습니다."})
    assert response.status_code == 201
    assert db.scalar(select(func.count(PostChunk.id))) == 0


def test_wrong_dimension_or_api_failure_preserves_old_index(db):
    post_id = experience(db)
    vector_store.index_post(db, post_id, embedder=lambda texts: [vector() for _ in texts])
    previous_id = db.scalar(select(PostChunk.id))
    with pytest.raises(llm.AIError, match="차원"):
        vector_store.index_post(db, post_id, resume=False, embedder=lambda texts: [[0.1]])
    assert db.scalar(select(PostChunk.id)) == previous_id
    with pytest.raises(llm.AIError, match="호출 한도"):
        vector_store.index_post(db, post_id, resume=False, embedder=Mock(side_effect=llm.AIError("호출 한도", 429)))
    assert db.scalar(select(PostChunk.id)) == previous_id


def reference(verified=True):
    return {"post_id": 12, "title": "파일 읽기 개선", "project": "Mini DBMS", "text": "파일 커서 공유를 제거했습니다.", "score": 0.8,
            "evidence_status": "본인 커밋 확인" if verified else "팀 성과·개인 역할 확인 필요",
            "sources": ["https://github.com/example"], "cautions": [], "verified_for_draft": verified}


@pytest.mark.parametrize("used_ids,answer", [([999], "없는 경험입니다. [999]"), ([], "근거 없는 답변"), ([12], "가짜 출처 [999]")])
def test_fabricated_or_missing_sources_block_answer(db, monkeypatch, used_ids, answer):
    monkeypatch.setattr(rag, "retrieve", lambda *args, **kwargs: [reference()])
    monkeypatch.setattr(llm, "generate_structured", lambda messages: {
        "answer": answer, "used_post_ids": used_ids, "insufficient_evidence": False,
    })
    result = rag.answer_request(db, ChatRequest(question="내 DB 경험 알려줘"))
    assert result.insufficient_evidence is True
    assert result.references == []
    assert answer not in result.answer


def test_career_draft_excludes_unverified_personal_claims(db, monkeypatch):
    monkeypatch.setattr(rag, "retrieve", lambda *args, **kwargs: [reference(False)])
    generate = Mock()
    monkeypatch.setattr(llm, "generate_structured", generate)
    result = rag.answer_request(db, ChatRequest(question="문제 해결 자소서", purpose="draft", company_info="안정성을 중시하는 기업"))
    assert result.insufficient_evidence is True
    generate.assert_not_called()


def test_career_draft_passes_company_and_valid_source(db, monkeypatch):
    monkeypatch.setattr(rag, "retrieve", lambda *args, **kwargs: [reference(), reference(False)])
    generate = Mock(return_value={"answer": "파일 읽기 개선 경험을 바탕으로 안정성을 높이겠습니다. [12]", "used_post_ids": [12], "insufficient_evidence": False})
    monkeypatch.setattr(llm, "generate_structured", generate)
    result = rag.answer_request(db, ChatRequest(question="문제 해결 자소서", purpose="draft", company_info="안정성 중시", job_role="백엔드"))
    assert result.insufficient_evidence is False
    assert result.references[0].post_id == 12
    assert "안정성 중시" in generate.call_args.args[0][1]["content"]
    assert '"verified_for_draft": false' not in generate.call_args.args[0][1]["content"]


def test_unrelated_chat_does_not_call_ai(db, monkeypatch):
    search = Mock()
    generate = Mock()
    monkeypatch.setattr(rag, "retrieve", search)
    monkeypatch.setattr(llm, "generate_structured", generate)
    result = rag.answer_request(db, ChatRequest(question="오늘 날씨 알려줘"))
    assert result.insufficient_evidence is True
    search.assert_not_called()
    generate.assert_not_called()


def test_model_relevance_rejection_does_not_leak_generated_answer(db, monkeypatch):
    monkeypatch.setattr(rag, "retrieve", lambda *args, **kwargs: [reference()])
    monkeypatch.setattr(llm, "generate_structured", lambda messages: {"answer": "일반 상식 답변", "used_post_ids": [12], "insufficient_evidence": True})
    assert "일반 상식" not in rag.answer_request(db, ChatRequest(question="근거 없는 질문")).answer
