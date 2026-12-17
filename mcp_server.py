"""게시판 기능을 MCP tool로 제공하는 서버.

    python mcp_server.py    # stdio로 실행한다

MCP 클라이언트(agent.py, Claude Desktop 등)가 이 파일을 자식 프로세스로 띄우고
표준 입출력으로 대화한다. 표준 출력이 통신 채널이므로 이 파일과 여기서
import하는 코드에서는 print를 쓰면 안 된다. 로그는 sys.stderr로 보낸다.
"""
from collections import Counter

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

import db
import rag
from app import create_app

# log_level: 서버의 로그는 stderr를 타고 클라이언트의 터미널에 찍힌다. 경고 이상만 남긴다.
mcp = MCPServer("ai-board", log_level="WARNING")
posts = create_app().extensions["mongo_db"].posts


# 함수의 타입 힌트가 tool의 입력 명세가 되고, docstring이 모델에게 보이는 설명이 된다.
# 모델은 설명만 보고 호출 여부를 정하므로 "언제 쓰는지"를 적어 둔다.


@mcp.tool()
def search_posts(query: str, k: int = 5) -> list[dict]:
  """게시판에서 질문과 의미가 가까운 게시글 본문·댓글 조각을 찾는다.

  비슷한 글이 이미 있는지 확인할 때 가장 먼저 쓴다.
  결과의 post_id로 get_post를 호출하면 글 전체를 볼 수 있다.
  distance는 작을수록 가깝다. 관련 글이 없으면 빈 목록을 돌려준다.
  """
  return [
    {**chunk, "distance": round(chunk["distance"], 2)}
    for chunk in rag.search(query, k)
  ]


@mcp.tool()
def get_post(post_id: str) -> dict:
  """게시글 하나의 제목, 본문, 태그, 댓글 전체를 가져온다.

  search_posts로 찾은 글이 초안과 같은 질문인지, 댓글에 이미 답이 있는지
  확인할 때 쓴다. post_id는 search_posts 결과에 있는 값만 쓴다.
  """
  oid = db.parse_object_id(post_id)
  doc = posts.find_one({"_id": oid}) if oid else None
  if doc is None:
    # ToolError의 메시지는 모델에게 그대로 전달된다. 모델이 읽고 다른 id로 다시 시도할 수 있다.
    raise ToolError(f"게시글을 찾을 수 없습니다: {post_id}")
  return db.serialize_post(doc)


@mcp.tool()
def recommend_tags(text: str, limit: int = 5) -> list[dict]:
  """글 내용과 비슷한 기존 게시글들이 쓰고 있는 태그를 많이 쓰인 순으로 돌려준다.

  새 글에 붙일 태그를 정할 때 쓴다. 게시판에서 실제로 쓰이는 표기를 따르기 위함이다.
  비슷한 글이 없으면 빈 목록을 돌려준다.
  """
  post_ids = {chunk["post_id"] for chunk in rag.search(text, k=10)}
  oids = [db.parse_object_id(post_id) for post_id in post_ids]
  counts = Counter()
  for doc in posts.find({"_id": {"$in": oids}}, {"tags": 1}):
    counts.update(doc.get("tags", []))
  return [{"tag": tag, "count": count} for tag, count in counts.most_common(limit)]


if __name__ == "__main__":
  mcp.run()
