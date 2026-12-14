"""Chroma 벡터 저장소: 글 단위 인덱싱/삭제/전체 재색인과 검색.

- 임베딩: Gemini (EMBED_MODEL, 기본 gemini-embedding-001, 768차원)
- 저장소: Chroma PersistentClient (./chroma_db, git에 올리지 않음)
- 거리: cosine → 점수 = 1 - distance (1에 가까울수록 비슷함)
"""
import logging
import os
import time
from functools import lru_cache
from pathlib import Path

import chromadb
from dotenv import load_dotenv
from langchain_google_genai import GoogleGenerativeAIEmbeddings

import db
from rag.chunking import chunk_post

load_dotenv()
log = logging.getLogger(__name__)

CHROMA_DIR = os.getenv("CHROMA_DIR", str(Path(__file__).resolve().parent.parent / "chroma_db"))
COLLECTION = "board_chunks"
EMBED_MODEL = os.getenv("EMBED_MODEL", "models/gemini-embedding-001")
EMBED_DIM = int(os.getenv("EMBED_DIM", "768"))
SCORE_THRESHOLD = float(os.getenv("RAG_SCORE_THRESHOLD", "0.55"))
BATCH_SIZE = 90  # 무료 구간 분당 100건 제한 아래로


@lru_cache
def _embeddings():
    return GoogleGenerativeAIEmbeddings(model=EMBED_MODEL, output_dimensionality=EMBED_DIM)


@lru_cache
def _collection():
    client = chromadb.PersistentClient(path=CHROMA_DIR)
    return client.get_or_create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})


def _embed_batch(texts, retries=3):
    """무료 구간은 분당 임베딩 100건 제한이라, 429가 나면 1분 기다렸다 다시 시도한다."""
    for attempt in range(retries + 1):
        try:
            return _embeddings().embed_documents(texts, task_type="RETRIEVAL_DOCUMENT")
        except Exception as e:
            if "RESOURCE_EXHAUSTED" not in str(e) or attempt == retries:
                raise
            log.warning("임베딩 분당 한도 초과 - 60초 후 다시 시도 (%d/%d)", attempt + 1, retries)
            time.sleep(60)


def _upsert(chunks, batch=BATCH_SIZE, on_progress=None):
    """chunk를 batch개씩 임베딩해서 저장한다. 배치마다 바로 저장하므로 중간에 멈춰도 앞부분은 남는다."""
    for i in range(0, len(chunks), batch):
        if i:  # 다음 배치는 분당 한도가 풀린 뒤에
            time.sleep(61)
        part = chunks[i:i + batch]
        vectors = _embed_batch([c["text"] for c in part])
        _collection().upsert(
            ids=[c["id"] for c in part],
            embeddings=vectors,
            documents=[c["text"] for c in part],
            metadatas=[c["metadata"] for c in part],
        )
        if on_progress:
            on_progress(min(i + batch, len(chunks)), len(chunks))


def delete_post(post_id):
    _collection().delete(where={"post_id": post_id})


def index_post(post_id):
    """글 하나의 chunk를 지우고 다시 만든다 (글 작성, 댓글 작성 시)."""
    doc = db.posts.find_one({"_id": post_id})
    delete_post(post_id)
    if doc is None:
        return 0
    chunks = chunk_post(doc)
    _upsert(chunks)
    db.posts.update_one({"_id": post_id}, {"$unset": {"rag_pending": ""}})
    return len(chunks)


def index_post_safe(post_id):
    """저장 API에서 호출: 인덱싱이 실패해도 글 저장은 성공으로 두고 rag_pending 표시만 남긴다."""
    try:
        return index_post(post_id)
    except Exception:
        log.exception("RAG 인덱싱 실패 (post %s) - python -m rag.reindex --pending 으로 재시도", post_id)
        db.posts.update_one({"_id": post_id}, {"$set": {"rag_pending": True}})
        return None


def reindex_all(on_progress=None):
    """컬렉션을 비우고 DB의 모든 글을 다시 인덱싱한다 (seed, 청킹 변경, 어긋났을 때).
    무료 구간 분당 한도 때문에 chunk 수백 개면 몇 분 걸린다."""
    client = chromadb.PersistentClient(path=CHROMA_DIR)
    try:
        client.delete_collection(COLLECTION)
    except Exception:
        pass
    _collection.cache_clear()
    chunks = []
    for doc in db.posts.find():
        chunks.extend(chunk_post(doc))
    _upsert(chunks, on_progress=on_progress)
    db.posts.update_many({}, {"$unset": {"rag_pending": ""}})
    return db.posts.count_documents({}), len(chunks)


def reindex_pending():
    ids = [d["_id"] for d in db.posts.find({"rag_pending": True}, {"_id": 1})]
    for post_id in ids:
        index_post(post_id)
    return ids


def search(question, n_chunks=10, max_posts=5, threshold=SCORE_THRESHOLD):
    """질문과 비슷한 chunk를 찾아 글 단위로 묶는다.

    chunk를 n_chunks개 가져와 점수가 threshold 미만인 것은 버리고,
    같은 글의 chunk는 하나로 묶어(점수는 가장 높은 chunk 기준) 상위 max_posts개 글을 돌려준다.
    """
    col = _collection()
    if col.count() == 0:
        return []
    qvec = _embeddings().embed_query(question, task_type="RETRIEVAL_QUERY")
    res = col.query(query_embeddings=[qvec], n_results=min(n_chunks, col.count()),
                    include=["documents", "metadatas", "distances"])
    posts = {}
    for text, meta, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0]):
        score = 1 - dist
        if score < threshold:
            continue
        if meta is None:
            # 다른 프로세스(rag.reindex, 정리 스크립트 등)에서 지운 chunk가 이 프로세스의 벡터 인덱스에만
            # 남아 있는 경우. Chroma는 여러 프로세스 동시 사용을 지원하지 않아 서버 재시작이 필요하다.
            log.warning("메타데이터 없는 chunk가 검색됨 - 다른 프로세스에서 인덱스를 바꿨다면 서버를 재시작하세요")
            continue
        pid = meta["post_id"]
        hit = posts.setdefault(pid, {"post_id": pid, "title": meta["title"], "score": score,
                                     "heading": meta["heading"], "source_url": meta["source_url"],
                                     "chunks": []})
        hit["chunks"].append({"text": text, "heading": meta["heading"], "score": score})
        if score > hit["score"]:
            hit.update(score=score, heading=meta["heading"])
    return sorted(posts.values(), key=lambda h: h["score"], reverse=True)[:max_posts]
