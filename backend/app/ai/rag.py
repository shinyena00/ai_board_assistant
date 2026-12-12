def split_text(text: str, chunk_size: int = 800, overlap: int = 150) -> list[str]:
    """토큰 수가 아닌 문자 수를 기준으로 겹치는 구간을 포함해 분할합니다."""
    if chunk_size <= 0 or not 0 <= overlap < chunk_size:
        raise ValueError("chunk_size > 0, 0 <= overlap < chunk_size여야 합니다.")
    text = text.strip()
    if not text:
        return []
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        chunks.append(text[start:end])
        if end == len(text):
            break
        start = end - overlap
    return chunks


def build_documents(post: dict, chunk_size: int = 800, overlap: int = 150) -> list[dict]:
    """각 조각에 제목·태그를 반복하고 출처를 위한 게시글 ID를 보존합니다."""
    header = f"제목: {post['title']}\n태그: {', '.join(post.get('tags', []))}"
    sections = [f"본문:\n{post['body']}"]
    for number, comment in enumerate(post.get("comments", []), start=1):
        sections.append(f"댓글 {number} ({comment.get('author', '익명')}):\n{comment['body']}")
    content = "\n\n".join(sections)
    return [
        {
            "chunk_id": f"post-{post['id']}-chunk-{index}",
            "post_id": post["id"],
            "title": post["title"],
            "chunk_index": index,
            "text": f"{header}\n\n{chunk}",
        }
        for index, chunk in enumerate(split_text(content, chunk_size, overlap))
    ]


def retrieve(question: str, top_k: int = 5) -> list[dict]:
    """Return relevant chunks with source metadata. See TODO.md #2."""
    # TODO(학습-2): 질문 embedding → 유사도 검색 → 근거 부족 판정을 구현하세요.
    raise NotImplementedError("학습 TODO 2: embedding 검색")
