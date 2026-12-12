from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import pytest
from pydantic import SecretStr

from app.ai.rag import build_documents, split_text
from app.ai.index_posts import load_posts


def test_chunks_preserve_tail_and_overlap():
    text = "가나다라마바사아자차카타파하" * 100
    chunks = split_text(text, chunk_size=100, overlap=20)
    assert all(0 < len(chunk) <= 100 for chunk in chunks)
    assert all(left[-20:] == right[:20] for left, right in zip(chunks, chunks[1:]))
    reconstructed = chunks[0] + "".join(chunk[20:] for chunk in chunks[1:])
    assert reconstructed == text
    assert split_text("가" * 100, 100, 20) == ["가" * 100]
    assert split_text(" \n ") == []


@pytest.mark.parametrize("size,overlap", [(0, 0), (100, -1), (100, 100), (100, 101)])
def test_invalid_chunk_settings(size, overlap):
    with pytest.raises(ValueError):
        split_text("본문", size, overlap)


def test_documents_contain_comments_and_source_in_every_chunk():
    post = {"id": 12, "title": "질문", "tags": ["운영체제"], "body": "긴 본문 " * 400,
            "comments": [{"author": "동료", "body": "댓글에만 있는 정답"}]}
    docs = build_documents(post)
    assert len(docs) > 1
    assert all(doc["post_id"] == 12 and doc["title"] == "질문" for doc in docs)
    assert all(doc["text"].startswith("제목: 질문\n태그: 운영체제") for doc in docs)
    assert len({doc["chunk_id"] for doc in docs}) == len(docs)
    assert "댓글에만 있는 정답" in docs[-1]["text"]


def test_seed_document_preparation_without_database():
    posts = load_posts(use_seed=True)
    assert len(posts) >= 30
    docs = [doc for post in posts for doc in build_documents(post)]
    assert len(docs) > len(posts)
    assert {doc["post_id"] for doc in docs} == {post["id"] for post in posts}


def mock_client(monkeypatch):
    from app.ai import llm

    context = MagicMock()
    client = context.__enter__.return_value
    monkeypatch.setattr(llm, "create_client", lambda: context)
    return llm, client


def test_llm_uses_configured_model_and_returns_text(monkeypatch):
    llm, client = mock_client(monkeypatch)
    monkeypatch.setattr(llm.settings, "openai_model", "test-model")
    client.responses.create.return_value = SimpleNamespace(output_text="테스트 답변")
    assert llm.generate_text("질문") == "테스트 답변"
    assert client.responses.create.call_args.kwargs["model"] == "test-model"
    assert client.responses.create.call_args.kwargs["store"] is False


def test_missing_key_and_model_fail_before_network(monkeypatch):
    from app.ai import llm

    monkeypatch.setattr(llm.settings, "openai_api_key", SecretStr(""))
    monkeypatch.setattr(llm.settings, "openai_model", "")
    with pytest.raises(llm.AIError, match="OPENAI_API_KEY"):
        llm.create_client()
    with pytest.raises(llm.AIError, match="OPENAI_MODEL"):
        llm.generate_text("질문")


def test_embedding_preserves_order_across_batches(monkeypatch):
    llm, client = mock_client(monkeypatch)

    def fake_embedding(**kwargs):
        return SimpleNamespace(data=[
            SimpleNamespace(index=index, embedding=[float(text), 1.0])
            for index, text in reversed(list(enumerate(kwargs["input"])))
        ])

    client.embeddings.create.side_effect = fake_embedding
    vectors = llm.embed_texts([str(i) for i in range(17)])
    assert [vector[0] for vector in vectors] == list(range(17))
    assert client.embeddings.create.call_count == 2


def test_embedding_rejects_incomplete_response(monkeypatch):
    llm, client = mock_client(monkeypatch)
    client.embeddings.create.return_value = SimpleNamespace(data=[])
    with pytest.raises(llm.AIError, match="개수 또는 순서"):
        llm.embed_texts(["질문"])


def test_timeout_is_safe_user_facing_error(monkeypatch):
    from openai import APITimeoutError

    llm, client = mock_client(monkeypatch)
    client.embeddings.create.side_effect = APITimeoutError(
        request=httpx.Request("POST", "https://api.openai.com/v1/embeddings")
    )
    with pytest.raises(llm.AIError, match="시간이 초과"):
        llm.embed_texts(["질문"])
