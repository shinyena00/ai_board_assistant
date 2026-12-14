"""벡터 인덱스 다시 만들기.

python -m rag.reindex            전체 재색인 (컬렉션을 비우고 DB 글 전체)
python -m rag.reindex --pending  저장 때 인덱싱에 실패한 글(rag_pending)만 다시
python -m rag.reindex --posts    중복 탐지용 글 단위 벡터(board_posts)만 다시
"""
import sys

from rag import store


def main():
    if "--posts" in sys.argv:
        n = store.reindex_post_vectors(
            on_progress=lambda done, total: print(f"  글 단위 벡터 {done}/{total}", flush=True))
        print(f"글 {n}개의 글 단위 벡터를 만들었습니다 ({store.POSTS_COLLECTION})")
    elif "--pending" in sys.argv:
        ids = store.reindex_pending()
        print(f"대기 중이던 글 {len(ids)}개를 다시 인덱싱했습니다: {ids}")
    else:
        n_posts, n_chunks = store.reindex_all(
            on_progress=lambda done, total: print(f"  임베딩 {done}/{total}", flush=True))
        print(f"글 {n_posts}개 → chunk {n_chunks}개를 인덱싱했습니다 ({store.CHROMA_DIR})")


if __name__ == "__main__":
    main()
