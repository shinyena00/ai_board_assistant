def build_documents(post: dict) -> list[dict]:
    """Return chunks containing text, post_id and title. See TODO.md #1."""
    # TODO(학습-1): 제목·태그·본문·댓글을 문서로 만들고 긴 글을 분할하세요.
    raise NotImplementedError("학습 TODO 1: RAG 문서 변환과 chunk 분할")


def retrieve(question: str, top_k: int = 5) -> list[dict]:
    """Return relevant chunks with source metadata. See TODO.md #2."""
    # TODO(학습-2): 질문 embedding → 유사도 검색 → 근거 부족 판정을 구현하세요.
    raise NotImplementedError("학습 TODO 2: embedding 검색")
