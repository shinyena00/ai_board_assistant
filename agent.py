"""Agent: MCP tool을 써서 게시글 초안을 점검한다.

RAG(rag.ask)와의 차이
  - RAG는 우리 코드가 검색을 한 번 하고, 모델은 답만 쓴다.
  - Agent는 어떤 tool을 어떤 인자로 몇 번 부를지 모델이 정한다.
    우리 코드는 모델이 요청한 tool을 실행해서 결과를 돌려주는 일을 반복한다.

tool은 이 파일에 없다. mcp_server.py가 가지고 있고, 여기서는 MCP 클라이언트로
목록을 받아 와서(list_tools) 모델에게 넘기고, 모델이 고른 것을 실행(call_tool)한다.
"""
import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import Client, MCPError, StdioServerParameters
from openai import AsyncOpenAI

import rag

BASE_DIR = Path(__file__).parent

# MCP 서버를 띄우는 방법. 요청이 올 때마다 이 명령으로 자식 프로세스를 만든다.
# 자식 프로세스는 환경 변수를 거의 물려받지 않으므로 DB 설정은 직접 넘긴다.
SERVER = StdioServerParameters(
  command=sys.executable,
  args=[str(BASE_DIR / "mcp_server.py")],
  cwd=BASE_DIR,
  env={key: os.environ[key] for key in ("MONGO_URI", "MONGO_DB") if key in os.environ},
)

# 모델을 부르는 횟수의 상한. 모델이 tool만 계속 부르며 끝내지 않는 경우를 막는다.
MAX_STEPS = 6
MAX_TAGS = 5

SYSTEM_PROMPT = """당신은 학습 게시판의 글쓰기 도우미입니다.
사용자가 올리려는 게시글 초안을 받아, 게시판에 이미 같은 질문이 있는지 점검하고 개선안을 제안합니다.

진행 방법
- search_posts로 초안과 비슷한 글을 찾습니다. 결과가 부족하면 표현을 바꿔 다시 검색합니다.
- 중복일 수 있는 글은 get_post로 본문과 댓글을 읽고, 같은 질문인지와 이미 답이 달렸는지 확인합니다.
- recommend_tags로 게시판에서 실제로 쓰이는 태그를 확인합니다.
- 확인이 끝나면 tool 호출 없이 최종 결과를 작성합니다.

판단 기준
- 중복 가능성 "높음": 같은 질문이 이미 있고 댓글에 답이 있음. 기존 글에 댓글 작성을 권합니다.
- 중복 가능성 "중간": 주제는 겹치지만 묻는 초점이 다름. 차이가 드러나게 새 글 작성을 권합니다.
- 중복 가능성 "낮음": 비슷한 글이 없음. 새 글 작성을 권합니다.

규칙
- post_id는 tool 결과에 나온 값만 씁니다. 지어내지 않습니다.
- related_posts에는 실제로 관련 있는 글만 넣고, 없으면 비웁니다.
- target_post_id는 기존 글에 댓글 작성을 권할 때만 채우고, 아니면 null로 둡니다.
- title은 초안의 궁금한 점이 한눈에 보이는 구체적인 질문 형태로 씁니다.
- tags는 recommend_tags 결과를 우선 쓰고 3~5개로 합니다.
- 모든 설명은 한국어로 간결하게 씁니다."""

# 최종 답변의 형식. 이 스키마를 넘기면 모델의 마지막 출력이 반드시 이 모양의 JSON이 된다.
# 화면이 항목별로 나눠 보여 줘야 하므로 자유로운 글 대신 정해진 형식으로 받는다.
REVIEW_FORMAT = {
  "type": "json_schema",
  "name": "draft_review",
  "strict": True,
  "schema": {
    "type": "object",
    "properties": {
      "duplicate_level": {"type": "string", "enum": ["높음", "중간", "낮음"]},
      "duplicate_reason": {"type": "string"},
      "related_posts": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "post_id": {"type": "string"},
            "reason": {"type": "string"},
          },
          "required": ["post_id", "reason"],
          "additionalProperties": False,
        },
      },
      "action": {"type": "string", "enum": ["새 글 작성", "기존 글에 댓글 작성"]},
      "action_reason": {"type": "string"},
      "target_post_id": {"type": ["string", "null"]},
      "title": {"type": "string"},
      "tags": {"type": "array", "items": {"type": "string"}},
    },
    "required": [
      "duplicate_level", "duplicate_reason", "related_posts", "action",
      "action_reason", "target_post_id", "title", "tags",
    ],
    "additionalProperties": False,
  },
}


class AgentError(Exception):
  """Agent가 결과를 만들지 못했을 때."""


def to_openai_tool(tool):
  """MCP의 tool 명세를 OpenAI가 받는 형식으로 바꾼다. 내용은 같고 키 이름만 다르다."""
  return {
    "type": "function",
    "name": tool.name,
    "description": tool.description,
    "parameters": tool.input_schema,
    # strict는 모든 인자가 필수일 때만 쓸 수 있다. k, limit처럼 기본값이 있는 인자가 있어서 끈다.
    "strict": False,
  }


def read_result(result):
  """MCP tool 결과를 (모델에게 돌려줄 글, 파이썬 데이터)로 바꾼다."""
  text = "\n".join(part.text for part in result.content if part.type == "text")
  if result.is_error:
    # 실패도 모델에게 그대로 알려 준다. 모델이 읽고 다른 방법을 시도할 수 있다.
    return text, None
  if result.structured_content is not None:
    # 리스트를 돌려주는 tool은 {"result": [...]}로 감싸져서 온다.
    data = result.structured_content.get("result", result.structured_content)
  else:
    data = json.loads(text)
  return json.dumps(data, ensure_ascii=False), data


def remember_posts(data, seen):
  """tool 결과에 나온 게시글의 id와 제목을 기억한다. 최종 답변을 검증할 때 쓴다."""
  for row in data if isinstance(data, list) else [data]:
    if isinstance(row, dict) and "title" in row:
      post_id = row.get("post_id") or row.get("id")
      if post_id:
        seen.setdefault(post_id, row["title"])


def build_review(report, seen, used):
  """모델의 최종 답변을 화면에 보낼 형태로 정리한다.

  모델이 쓴 post_id를 그대로 믿지 않는다. tool 결과에 실제로 나온 글만 남기고,
  제목은 모델이 쓴 것이 아니라 tool이 준 것을 쓴다. 사용한 tool 목록도 모델에게
  묻지 않고 우리가 실행한 기록으로 채운다.
  """
  related = [
    {"id": row["post_id"], "title": seen[row["post_id"]], "reason": row["reason"]}
    for row in report["related_posts"]
    if row["post_id"] in seen
  ]
  target_id = report["target_post_id"]
  target = {"id": target_id, "title": seen[target_id]} if target_id in seen else None
  tags = list(dict.fromkeys(tag.strip() for tag in report["tags"] if tag.strip()))
  return {
    "duplicate": {"level": report["duplicate_level"], "reason": report["duplicate_reason"]},
    "related_posts": related,
    "action": {"type": report["action"], "reason": report["action_reason"], "post": target},
    "title": report["title"].strip(),
    "tags": tags[:MAX_TAGS],
    "tools_used": used,
  }


async def run_loop(mcp, llm, request):
  """Agent 반복문. 모델이 tool을 그만 부르고 최종 답을 낼 때까지 돈다."""
  listing = await mcp.list_tools()
  tools = [to_openai_tool(tool) for tool in listing.tools]

  # 대화 기록. 모델은 기억이 없으므로 매번 처음부터 전부 다시 보낸다.
  items = [{"role": "user", "content": request}]
  seen = {}   # tool 결과에 나온 게시글: {post_id: title}
  used = []   # 실행한 tool 기록: [{"name": ..., "arguments": {...}}]

  for step in range(MAX_STEPS):
    last = step == MAX_STEPS - 1
    response = await llm.responses.create(
      model=rag.LLM_MODEL,
      instructions=SYSTEM_PROMPT,
      input=items,
      tools=tools,
      # 마지막 차례에는 tool을 못 쓰게 해서 반드시 최종 답을 내게 한다.
      tool_choice="none" if last else "auto",
      text={"format": REVIEW_FORMAT},
    )
    # 모델의 출력(tool 호출 요청 포함)을 기록에 남긴다. 이것이 빠지면 다음 차례에
    # 모델이 "내가 무엇을 요청했는지"를 모르게 된다.
    items += response.output

    calls = [item for item in response.output if item.type == "function_call"]
    if not calls:
      # tool 호출이 없으면 최종 답이다.
      return build_review(json.loads(response.output_text), seen, used)

    # 모델이 한 번에 여러 tool을 요청할 수 있다. 전부 실행해서 결과를 기록에 붙인다.
    for call in calls:
      arguments = json.loads(call.arguments)
      result = await mcp.call_tool(call.name, arguments)
      text, data = read_result(result)
      if data is not None:
        remember_posts(data, seen)
      used.append({"name": call.name, "arguments": arguments})
      # call_id로 "어느 요청에 대한 결과인지"를 짝지어 준다.
      items.append({"type": "function_call_output", "call_id": call.call_id, "output": text})

  raise AgentError("Agent가 정해진 단계 안에 결과를 만들지 못했습니다.")


async def run_async(request):
  # MCP 클라이언트가 비동기(async)라서 OpenAI도 비동기 클라이언트를 쓴다.
  # 클라이언트는 실행할 때마다 새로 만든다. asyncio.run은 부를 때마다 이벤트 루프를 새로 만들고
  # 끝나면 닫는데, 클라이언트가 쥐고 있는 연결은 만들어진 루프에 묶여 있다. 파일 맨 위에 하나만
  # 만들어 두면 두 번째 실행에서 닫힌 루프의 연결을 건드려 "Event loop is closed"로 실패한다.
  async with AsyncOpenAI(api_key=rag.api_key) as llm:
    return await review(llm, request)


async def review(llm, request):
  error = None
  try:
    # async with를 벗어나면 MCP 서버 프로세스가 종료된다.
    async with Client(SERVER) as mcp:
      try:
        return await run_loop(mcp, llm, request)
      except Exception as exc:
        # 이 블록 안에서 예외가 그대로 나가면 ExceptionGroup에 싸여서 종류를 알기 어렵다.
        # 잡아 두었다가 블록을 정상적으로 빠져나온 뒤에 다시 던진다.
        error = exc
  except (OSError, MCPError, ExceptionGroup) as exc:
    raise AgentError("MCP 서버에 연결하지 못했습니다.") from exc
  if isinstance(error, MCPError):
    raise AgentError("MCP tool 호출에 실패했습니다.") from error
  raise error


def run(request):
  """Flask처럼 동기 코드에서 부르는 입구. 비동기 코드를 끝날 때까지 실행한다."""
  return asyncio.run(run_async(request))


if __name__ == "__main__":
  # python agent.py "초안 내용"  으로 화면 없이 실행해 볼 수 있다.
  draft = " ".join(sys.argv[1:]) or "프로세스와 스레드 차이를 공부했는데 문맥 교환 비용이 아직 헷갈립니다."
  print(json.dumps(run(draft), ensure_ascii=False, indent=2))
