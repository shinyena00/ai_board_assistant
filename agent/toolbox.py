"""board_mcp 서버(stdio)에 MCP 클라이언트로 연결하고, 안전장치를 거쳐 도구를 호출한다."""
import asyncio
import json
import os
import sys
import time
from collections import Counter
from contextlib import asynccontextmanager
from pathlib import Path

from langchain_mcp_adapters.tools import load_mcp_tools
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent
MAX_CALLS_PER_TOOL = 2
CONNECT_TIMEOUT = 60  # 초, MCP 서버 시작
TOOL_TIMEOUT = 60     # 초, 도구 호출 1번
RESULT_CHARS = 12_000  # 모델에 넘기는 도구 결과 최대 길이


def _clean(args):
    """모델이 준 인자 정리: None은 빼고, 35.0 같은 실수는 정수로 (같은 호출인지 비교하기 쉽게)."""
    out = {}
    for k, v in (args or {}).items():
        if v is None:
            continue
        out[k] = int(v) if isinstance(v, float) and v.is_integer() else v
    return out


def _parse(content):
    """MCP 도구 결과(문자열 또는 텍스트 블록 목록) → {"ok", "data"|"error"}"""
    if not isinstance(content, str):
        content = "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in content)
    res = json.loads(content)
    if not isinstance(res, dict) or "ok" not in res:
        raise ValueError("도구 응답 형식이 올바르지 않습니다")
    return res


def _error(code, message):
    return {"ok": False, "error": {"code": code, "message": message}}


def describe(tool, data):
    """화면의 실행 과정에 보여줄 결과 한 줄."""
    if tool in ("search_posts", "search_semantic"):
        ids = ", ".join(f"{p.get('id', p.get('post_id'))}번" for p in data["posts"])
        return f"{data['count']}개 찾음" + (f" ({ids})" if ids else "")
    if tool in ("get_post", "summarize_thread"):
        return data["title"]
    if tool == "detect_duplicate":
        ids = ", ".join(f"{m['post_id']}번 {m['score']}" for m in data["matches"])
        return data["label"] + (f" ({ids})" if ids else "")
    if tool == "suggest_tags":
        new = f", 새 태그 {data['new_tag']}" if data["new_tag"] else ""
        return ", ".join(data["tags"]) + new
    return "완료"


class Toolbox:
    """실행 1번 동안의 도구 호출 담당. 호출 기록(calls)은 화면과 로그에 그대로 쓴다.

    안전장치: 같은 (도구, 입력)은 다시 부르지 않고, 같은 도구는 MAX_CALLS_PER_TOOL번까지만 부른다.
    실패해도 예외를 던지지 않고 {"ok": False, "error"}를 돌려준다.
    """

    def __init__(self, tools):
        self.tools = {t.name: t for t in tools}
        self.calls = []
        self._seen = set()
        self._count = Counter()

    async def call(self, name, args, step):
        args = _clean(args)
        key = (name, json.dumps(args, ensure_ascii=False, sort_keys=True))
        start = time.perf_counter()
        blocked = True
        if key in self._seen:
            res = _error("BLOCKED", "같은 입력으로 이미 호출한 도구라 실행하지 않았습니다. 앞의 결과를 쓰세요")
        elif self._count[name] >= MAX_CALLS_PER_TOOL:
            res = _error("BLOCKED", f"{name}은(는) 한 번의 실행에서 최대 {MAX_CALLS_PER_TOOL}번까지만 쓸 수 있습니다. "
                                    "지금까지의 결과로 답하거나 다른 도구를 쓰세요")
        else:
            blocked = False
            self._seen.add(key)
            self._count[name] += 1
            res = await self._invoke(name, args)
        self.calls.append({
            "step": step, "tool": name, "input": args, "ok": res["ok"], "blocked": blocked,
            "ms": round((time.perf_counter() - start) * 1000),
            "result": describe(name, res["data"]) if res["ok"] else None,
            "error": res.get("error"),
        })
        return res

    async def _invoke(self, name, args):
        if name not in self.tools:
            return _error("INVALID_ARGUMENT", f"{name}이라는 도구는 없습니다")
        try:
            return _parse(await asyncio.wait_for(self.tools[name].ainvoke(args), TOOL_TIMEOUT))
        except asyncio.TimeoutError:
            return _error("TIMEOUT", f"{TOOL_TIMEOUT}초 안에 끝나지 않았습니다")
        except Exception as e:
            return _error("INTERNAL", f"도구 호출에 실패했습니다 ({type(e).__name__})")

    def failed(self):
        """실행했지만 실패한 호출 (차단된 호출은 뺌) → [{tool, code, message}]"""
        return [{"tool": c["tool"], **c["error"]} for c in self.calls if not c["ok"] and not c["blocked"]]

    def used(self):
        """실제로 실행한 도구 이름과 횟수, 처음 쓴 순서대로."""
        return [{"tool": t, "count": n} for t, n in self._count.items()]


def for_model(res):
    text = json.dumps(res, ensure_ascii=False)
    return text if len(text) <= RESULT_CHARS else text[:RESULT_CHARS] + "…(길어서 잘림)"


@asynccontextmanager
async def open_toolbox(server_env=None):
    """MCP 서버를 자식 프로세스로 띄우고 Toolbox를 돌려준다. 실행마다 새로 띄워서 항상 최신 벡터 인덱스를 읽는다.
    server_env: 서버에만 줄 환경 변수 (실패 처리 시연용)."""
    params = StdioServerParameters(command=sys.executable, args=["-m", "board_mcp.server"],
                                   cwd=str(ROOT), env={**os.environ, **(server_env or {})})
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await asyncio.wait_for(session.initialize(), CONNECT_TIMEOUT)
            yield Toolbox(await load_mcp_tools(session))
