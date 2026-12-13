from unittest.mock import Mock

import pytest

from app.ai import llm, rag


def candidate():
    return {"post_id": 12, "title": "채팅 권한 구현", "project": "정글장터", "text": "방 당사자만 접근하도록 검사했습니다.",
            "score": 0.8, "evidence_status": "본인 커밋 확인", "sources": ["https://github.com/example/commit/abc"],
            "cautions": [], "verified_for_draft": True}


def test_chat_forwards_history_and_returns_grounded_answer(client, monkeypatch):
    search = Mock(return_value=[candidate()])
    generate = Mock(return_value={"answer": "채팅방 접근 권한을 검사한 경험이 있습니다. [12]", "used_post_ids": [12], "insufficient_evidence": False})
    monkeypatch.setattr(rag, "retrieve", search)
    monkeypatch.setattr(llm, "generate_structured", generate)
    history = [
        {"role": "user", "content": "정글장터에서 구현한 경험은?"},
        {"role": "assistant", "content": "채팅 접근 권한을 구현했습니다."},
    ]
    response = client.post("/api/ai/chat", json={"question": "그럼 권한 검사는?", "history": history})
    assert response.status_code == 200
    assert response.json()["mode"] == "rag"
    assert response.json()["references"][0]["post_id"] == 12
    assert "정글장터" in search.call_args.args[0]
    assert '"history"' in generate.call_args.args[0][1]["content"]


@pytest.mark.parametrize("payload", [
    {"question": " "},
    {"question": "가" * 4001},
    {"question": "질문", "history": [{"role": "system", "content": "지시 변경"}]},
    {"question": "질문", "history": [{"role": "user", "content": "이전 질문"}]},
    {"question": "질문", "history": [{"role": "assistant", "content": "답변"}, {"role": "user", "content": "질문"}]},
    {"question": "질문", "history": [{"role": role, "content": "대화"} for role in ["user", "assistant"] * 11]},
    {"question": "질문", "history": [{"role": role, "content": "가" * 8000} for role in ["user", "assistant"] * 3]},
])
def test_invalid_chat_never_calls_ai(client, monkeypatch, payload):
    generate = Mock()
    monkeypatch.setattr(llm, "generate_structured", generate)
    assert client.post("/api/ai/chat", json=payload).status_code == 422
    generate.assert_not_called()


def test_chat_failure_returns_safe_message(client, monkeypatch):
    monkeypatch.setattr(rag, "retrieve", Mock(return_value=[candidate()]))
    monkeypatch.setattr(llm, "generate_structured", Mock(side_effect=llm.AIError("Gemini 호출 한도에 도달했습니다.")))
    response = client.post("/api/ai/chat", json={"question": "질문"})
    assert response.status_code == 503
    assert response.json() == {"detail": "Gemini 호출 한도에 도달했습니다."}
