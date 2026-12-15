"""게시판 MCP 서버 (FastMCP, stdio).

실행: python -m board_mcp.server   (보통은 MCP 클라이언트가 이 명령으로 띄운다)

- stdio 서버라 stdout은 MCP 메시지 전용이다. print 금지, 로그는 stderr와 logs/mcp.jsonl로만.
- 도구 로직은 board_mcp/tools.py의 순수 함수. 여기서는 MCP 등록과 호출 로그만 한다.
- 인자 타입 검증도 tools.py가 해서 {ok:false, error:{code:"INVALID_ARGUMENT"}}로 답한다.
  그래서 MCP SDK의 자동 검증은 끄고(Any), 클라이언트에 보여줄 JSON Schema만 WithJsonSchema로 붙인다.
"""
import json
import logging
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from pydantic import Field, WithJsonSchema

from board_mcp import tools

LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
LOG_FILE = LOG_DIR / "mcp.jsonl"
LOG_STR_MAX = 300  # 로그에 남기는 입력 문자열 길이 (본문 전체를 남기지 않게)

logging.basicConfig(stream=sys.stderr, level=logging.WARNING,
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")

mcp = FastMCP(
    "board",
    instructions="개발 공부 게시판(정글 공부 게시판) 도구. 글 검색·조회, 작성 중인 글의 중복 탐지·태그 추천, 글과 댓글 요약. "
                 "모든 도구는 {ok:true, data} 또는 {ok:false, error:{code, message}}로 답한다.",
)


def _short(v):
    if isinstance(v, str) and len(v) > LOG_STR_MAX:
        return v[:LOG_STR_MAX] + f"…(+{len(v) - LOG_STR_MAX}자)"
    if isinstance(v, list):
        return [_short(x) for x in v]
    return v


def _log_call(tool_name, args, result, duration_ms):
    rec = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "tool": tool_name,
        "input": {k: _short(v) for k, v in args.items()},
        "ok": result.get("ok"),
        "duration_ms": duration_ms,
        "error": result.get("error"),
    }
    try:
        LOG_DIR.mkdir(exist_ok=True)
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:
        logging.exception("MCP 호출 로그 기록 실패")


def _call(name, fn, **args):
    start = time.perf_counter()
    result = fn(**args)
    _log_call(name, args, result, round((time.perf_counter() - start) * 1000))
    return result


def schema(desc, **json_schema):
    """MCP 클라이언트에 보여줄 인자 설명·스키마. 서버 쪽 자동 검증은 하지 않는다(검증은 tools.py)."""
    return Annotated[Any, WithJsonSchema({**json_schema, "description": desc}), Field(description=desc)]


DATE = {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}$"}


@mcp.tool()
def search_posts(
    query: schema("제목·본문에서 찾을 키워드 (부분 일치, 대소문자 무시, 100자 이하). 의미 검색이 아님", type="string") = None,
    tags: schema("이 태그를 모두 가진 글만 (예: [\"malloc\"])", type="array", items={"type": "string"}) = None,
    date_from: schema("작성일 시작 YYYY-MM-DD (포함)", **DATE) = None,
    date_to: schema("작성일 끝 YYYY-MM-DD (포함)", **DATE) = None,
    limit: schema("최대 개수 1~20, 기본 10", type="integer", minimum=1, maximum=20) = 10,
) -> dict:
    """게시글을 키워드·태그·작성 기간으로 찾는다 (최신순). 질문의 뜻으로 찾는 의미 검색은 search_semantic을 쓴다."""
    return _call("search_posts", tools.search_posts,
                 query=query, tags=tags, date_from=date_from, date_to=date_to, limit=limit)


@mcp.tool()
def search_semantic(
    query: schema("찾고 싶은 내용을 담은 질문이나 문장 (500자 이하)", type="string"),
    limit: schema("최대 글 수 1~5, 기본 5", type="integer", minimum=1, maximum=5) = 5,
) -> dict:
    """질문의 뜻과 비슷한 게시글을 벡터 검색으로 찾아 글 번호, 제목, 관련 부분, 점수를 돌려준다. 개념·이유를 묻는 질문에 먼저 쓴다."""
    return _call("search_semantic", tools.search_semantic, query=query, limit=limit)


@mcp.tool()
def get_post(post_id: schema("글 번호 (1 이상 정수)", type="integer", minimum=1)) -> dict:
    """글 하나를 본문과 댓글까지 가져온다."""
    return _call("get_post", tools.get_post, post_id=post_id)


@mcp.tool()
def detect_duplicate(
    title: schema("작성 중인 글 제목 (200자 이하)", type="string"),
    body: schema("작성 중인 글 본문", type="string"),
    exclude_post_id: schema("비교에서 뺄 글 번호 (이미 저장된 글을 점검할 때)", type="integer", minimum=1) = None,
) -> dict:
    """작성 중인 글과 비슷한 기존 글을 찾는다. 글 단위 임베딩 코사인 유사도 0.90 이상 '중복 가능성 높음', 0.78~0.90 '관련 글'."""
    return _call("detect_duplicate", tools.detect_duplicate,
                 title=title, body=body, exclude_post_id=exclude_post_id)


@mcp.tool()
def suggest_tags(
    title: schema("글 제목 (200자 이하)", type="string"),
    body: schema("글 본문", type="string"),
) -> dict:
    """글에 붙일 태그를 게시판의 기존 태그 목록에서 추천한다. 기존 태그로 부족하면 새 태그를 최대 1개 제안한다."""
    return _call("suggest_tags", tools.suggest_tags, title=title, body=body)


@mcp.tool()
def summarize_thread(
    post_id: schema("글 번호 (1 이상 정수)", type="integer", minimum=1),
    use_cache: schema("글·댓글이 그대로면 저장된 요약을 쓸지 (기본 true)", type="boolean") = True,
) -> dict:
    """글 본문과 댓글을 요약한다 (요약, 핵심 내용, 댓글 논의)."""
    return _call("summarize_thread", tools.summarize_thread, post_id=post_id, use_cache=use_cache)


if __name__ == "__main__":
    mcp.run("stdio")
