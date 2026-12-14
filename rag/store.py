"""Chroma 벡터 저장소: 글 단위 인덱싱/삭제/전체 재색인과 검색.

컬렉션 두 개
- board_chunks: RAG 검색용 chunk (task_type RETRIEVAL_DOCUMENT / RETRIEVAL_QUERY)
- board_posts:  중복 탐지용 글 단위 벡터, 글 하나 = 벡터 하나 (task_type SEMANTIC_SIMILARITY)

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
POSTS_COLLECTION = "board_posts"
POST_VEC_CHARS = 1500  # 글 단위 벡터에 넣는 본문 앞부분 길이 (무료 구간 분당 토큰 3만 제한 고려)
POST_BATCH = 20        # 글 단위 벡터 한 번에 임베딩할 글 수 (1500자 x 20개 ≈ 1.5만 토큰)
EMBED_MODEL = os.getenv("EMBED_MODEL", "models/gemini-embedding-001")
EMBED_DIM = int(os.getenv("EMBED_DIM", "768"))
SCORE_THRESHOLD = float(os.getenv("RAG_SCORE_THRESHOLD", "0.6"))
BATCH_SIZE = 90  # 무료 구간 분당 100건 제한 아래로


@lru_cache
def _embeddings():
    return GoogleGenerativeAIEmbeddings(model=EMBED_MODEL, output_dimensionality=EMBED_DIM)


@lru_cache
def _client():
    return chromadb.PersistentClient(path=CHROMA_DIR)


@lru_cache
def _collection():
    return _client().get_or_create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})


@lru_cache
def _post_collection():
    return _client().get_or_create_collection(POSTS_COLLECTION, metadata={"hnsw:space": "cosine"})


def _embed_batch(texts, retries=3, task_type="RETRIEVAL_DOCUMENT"):
    """무료 구간은 분당 임베딩 100건 제한이라, 429가 나면 1분 기다렸다 다시 시도한다."""
    for attempt in range(retries + 1):
        try:
            return _embeddings().embed_documents(texts, task_type=task_type)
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


def post_text(title, body, tags=None):
    """글 단위 벡터에 넣는 텍스트: 제목 + 태그 + 본문 앞 POST_VEC_CHARS자 (댓글은 넣지 않음)."""
    tag_line = f"태그: {', '.join(tags)}\n" if tags else ""
    return f"{title}\n{tag_line}\n{(body or '')[:POST_VEC_CHARS]}"


def _upsert_post_vectors(docs, on_progress=None):
    for i in range(0, len(docs), POST_BATCH):
        if i:
            time.sleep(61)
        part = docs[i:i + POST_BATCH]
        vectors = _embed_batch([post_text(d["title"], d["body"], d.get("tags")) for d in part],
                               task_type="SEMANTIC_SIMILARITY")
        _post_collection().upsert(
            ids=[str(d["_id"]) for d in part],
            embeddings=vectors,
            metadatas=[{"post_id": d["_id"], "title": d["title"]} for d in part],
        )
        if on_progress:
            on_progress(min(i + POST_BATCH, len(docs)), len(docs))


def delete_post(post_id):
    _collection().delete(where={"post_id": post_id})
    _post_collection().delete(ids=[str(post_id)])


def index_post(post_id):
    """글 하나의 chunk와 글 단위 벡터를 지우고 다시 만든다 (글 작성, 댓글 작성 시)."""
    doc = db.posts.find_one({"_id": post_id})
    delete_post(post_id)
    if doc is None:
        return 0
    chunks = chunk_post(doc)
    _upsert(chunks)
    _upsert_post_vectors([doc])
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
    try:
        _client().delete_collection(COLLECTION)
    except Exception:
        pass
    _collection.cache_clear()
    docs = list(db.posts.find())
    chunks = []
    for doc in docs:
        chunks.extend(chunk_post(doc))
    _upsert(chunks, on_progress=on_progress)
    time.sleep(61)  # 분당 한도가 풀린 뒤 글 단위 벡터
    reindex_post_vectors(docs, on_progress=on_progress)
    db.posts.update_many({}, {"$unset": {"rag_pending": ""}})
    return len(docs), len(chunks)


def reindex_post_vectors(docs=None, on_progress=None):
    """글 단위 벡터 컬렉션만 비우고 다시 만든다 (python -m rag.reindex --posts)."""
    try:
        _client().delete_collection(POSTS_COLLECTION)
    except Exception:
        pass
    _post_collection.cache_clear()
    docs = list(db.posts.find()) if docs is None else docs
    _upsert_post_vectors(docs, on_progress=on_progress)
    return len(docs)


def similar_posts(title, body, n=5, exclude_post_id=None):
    """작성 중인 글(제목+본문)과 글 단위 벡터가 가장 비슷한 글 n개 → [{post_id, title, score}] (점수 내림차순).
    무료 한도(429)에 걸려도 기다리지 않고 예외를 그대로 올린다 (도구 호출이 몇 분씩 멈추지 않게)."""
    col = _post_collection()
    if col.count() == 0:
        return []
    vec = _embeddings().embed_documents([post_text(title, body)], task_type="SEMANTIC_SIMILARITY")[0]
    k = min(n + (1 if exclude_post_id is not None else 0), col.count())
    res = col.query(query_embeddings=[vec], n_results=k, include=["metadatas", "distances"])
    out = []
    for meta, dist in zip(res["metadatas"][0], res["distances"][0]):
        if meta is None or meta["post_id"] == exclude_post_id:
            continue
        out.append({"post_id": meta["post_id"], "title": meta["title"], "score": 1 - dist})
    return out[:n]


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
