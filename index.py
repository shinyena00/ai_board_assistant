"""Vector Store"""

from app import create_app

import rag


def build_chunk(post):
  """게시글 하나를 청크 여러 개(본문 1개 + 댓글 N개)로 만든다."""
  post_id = str(post["_id"])
  base = {"post_id": post_id, "title": post["title"]}

  ids = [f"{post_id}:post"]
  documents = [f"{post['title']}\n{post['body']}"]
  metadatas = [{**base, "kind": "post"}]

  for i, comment in enumerate(post.get("comments", [])):
    ids.append(f"{post_id}:comment:{i}")
    documents.append(f"{post['title']}\n{comment['body']}")
    metadatas.append({**base, "kind": "comment"})

  return ids, documents, metadatas


posts = create_app().extensions["mongo_db"].posts.find()
ids, documents, metadatas = [], [], []
for post in posts:
  i, d, m = build_chunk(post)
  ids += i
  documents += d
  metadatas += m

existing = set(rag.collection.get(include=[])["ids"])   # Chroma에 있는 id
current = set(ids)                                      # MongoDB 기준으로 있어야 할 id

# 1) MongoDB에 더 이상 없는 청크는 삭제
stale = existing - current
if stale:
  rag.collection.delete(ids=list(stale))

# 2) Chroma에 아직 없는 청크만 임베딩해서 추가
new = [n for n, chunk_id in enumerate(ids) if chunk_id not in existing]
if new:
  rag.collection.upsert(
    ids=[ids[n] for n in new],
    documents=[documents[n] for n in new],
    metadatas=[metadatas[n] for n in new],
  )

print(f"추가 {len(new)}개, 삭제 {len(stale)}개")