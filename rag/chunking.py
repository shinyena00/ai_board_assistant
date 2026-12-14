"""게시글을 검색용 chunk로 나눈다.

규칙
- 본문은 마크다운 헤딩(#, ##, ###...) 기준으로 섹션을 나눈다. 코드 블록 안의 #은 헤딩으로 보지 않는다.
- 헤딩만 있고 내용이 없는 섹션은 chunk로 만들지 않고, 아래 섹션들의 "제목 경로"에만 남긴다.
- 내용이 짧은 섹션도 다른 섹션과 합치지 않는다 (다른 주제가 섞이지 않게).
- MAX_CHARS보다 긴 섹션은 문단/코드 블록 경계에서 다시 나눈다.
- 모든 chunk 앞에 "글 제목 > 상위 헤딩 > 현재 헤딩"과 태그를 붙여, 조각만 봐도 출처 맥락이 임베딩에 담기게 한다.
- 댓글은 글 하나의 댓글 전체를 chunk 하나로 묶는다.
"""
import re

MAX_CHARS = 1000

_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_FENCE = re.compile(r"^\s*(```|~~~)")


def _sections(body):
    """본문을 (헤딩 경로, 내용) 목록으로 나눈다."""
    stack = []            # [(레벨, 헤딩 텍스트)]
    sections = []
    lines = []
    in_code = False

    def flush():
        text = "\n".join(lines).strip()
        if text:
            sections.append(([h for _, h in stack], text))
        lines.clear()

    for line in body.splitlines():
        if _FENCE.match(line):
            in_code = not in_code
        m = None if in_code else _HEADING.match(line)
        if m:
            flush()
            level = len(m.group(1))
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, m.group(2)))
        else:
            lines.append(line)
    flush()
    return sections


def _blocks(text):
    """문단(빈 줄 구분)과 코드 블록을 자르지 않는 단위로 나눈다."""
    blocks, cur, in_code = [], [], False
    for line in text.splitlines():
        if _FENCE.match(line):
            in_code = not in_code
        if not in_code and not line.strip() and not _FENCE.match(line):
            if cur:
                blocks.append("\n".join(cur))
                cur = []
            continue
        cur.append(line)
    if cur:
        blocks.append("\n".join(cur))
    return blocks


def _hard_split(block, limit):
    """한 블록(아주 긴 코드 등)이 limit보다 길면 줄 단위로 자른다."""
    parts, cur = [], ""
    for line in block.splitlines():
        if cur and len(cur) + len(line) + 1 > limit:
            parts.append(cur)
            cur = ""
        cur = f"{cur}\n{line}" if cur else line
    if cur:
        parts.append(cur)
    return parts


def _split_long(text, limit=MAX_CHARS):
    if len(text) <= limit:
        return [text]
    pieces = []
    for b in _blocks(text):
        pieces.extend(_hard_split(b, limit) if len(b) > limit else [b])
    out, cur = [], ""
    for p in pieces:
        if cur and len(cur) + len(p) + 2 > limit:
            out.append(cur)
            cur = ""
        cur = f"{cur}\n\n{p}" if cur else p
    if cur:
        out.append(cur)
    return out


def chunk_post(post):
    """post(dict: id/_id, title, body, tags, comments, source_url) → [{"id", "text", "metadata"}]"""
    post_id = post.get("id", post.get("_id"))
    title = post["title"]
    tags = post.get("tags") or []
    tag_line = f"태그: {', '.join(tags)}\n" if tags else ""
    base_meta = {"post_id": post_id, "title": title, "tags": ",".join(tags),
                 "source_url": post.get("source_url") or ""}

    chunks = []
    for path, content in _sections(post.get("body") or ""):
        heading = " > ".join(path)
        for part in _split_long(content):
            n = len(chunks)
            chunks.append({
                "id": f"{post_id}-{n}",
                "text": f"{' > '.join([title, *path])}\n{tag_line}\n{part}",
                "metadata": {**base_meta, "kind": "body", "heading": heading, "chunk_index": n},
                "content": part,
            })

    comments = post.get("comments") or []
    if comments:
        lines = "\n".join(f"- {c.get('author') or 'anonymous'}: {c.get('body', '')}" for c in comments)
        for part in _split_long(lines):
            n = len(chunks)
            chunks.append({
                "id": f"{post_id}-{n}",
                "text": f"{title} > 댓글\n{tag_line}\n{part}",
                "metadata": {**base_meta, "kind": "comment", "heading": "댓글", "chunk_index": n},
                "content": part,
            })
    return chunks
