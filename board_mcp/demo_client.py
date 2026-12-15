"""MCP 도구 시연/테스트: 실제 MCP 클라이언트(stdio)로 서버를 띄워 도구마다 정상 1번 + 오류 1번 호출한다.

실행: python -m board_mcp.demo_client          (전체)
      python -m board_mcp.demo_client get_post (도구 하나만)
"""
import asyncio
import json
import sys
import time
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent

DRAFT_TITLE = "free한 메모리를 다시 malloc하면 같은 주소가 나오는 이유"
DRAFT_BODY = ("malloc으로 할당하고 free한 다음 같은 크기로 다시 malloc을 했더니 이전과 똑같은 주소가 반환됐다. "
              "glibc 할당자는 해제된 청크를 tcache/fastbin 같은 빈(bin)에 넣어 두었다가, 같은 크기 요청이 오면 "
              "가장 최근에 해제된 청크를 먼저 꺼내 재사용하기 때문이다. 그래서 free 후 포인터를 계속 쓰면 "
              "use-after-free 버그가 생긴다.")

CASES = [
    ("search_posts", "정상: 키워드 malloc + 태그 C + 2026년 9월", 
     {"query": "malloc", "tags": ["C"], "date_from": "2026-09-01", "date_to": "2026-09-30", "limit": 5}),
    ("search_posts", "오류: limit 범위 초과", {"query": "malloc", "limit": 50}),
    ("search_semantic", "정상: 질문의 뜻으로 검색", {"query": "free 한 뒤에 다시 할당하면 왜 같은 주소가 나와?", "limit": 3}),
    ("search_semantic", "오류: 빈 질문", {"query": "  "}),
    ("get_post", "정상: 35번 글", {"post_id": 35}),
    ("get_post", "오류: 없는 글", {"post_id": 9999}),
    ("detect_duplicate", "정상: 35번과 거의 같은 글 초안", {"title": DRAFT_TITLE, "body": DRAFT_BODY}),
    ("detect_duplicate", "오류: 빈 제목", {"title": "  ", "body": DRAFT_BODY}),
    ("suggest_tags", "정상: malloc 글 초안", {"title": DRAFT_TITLE, "body": DRAFT_BODY}),
    ("suggest_tags", "오류: body가 문자열이 아님", {"title": DRAFT_TITLE, "body": 123}),
    ("summarize_thread", "정상: 35번 글 요약", {"post_id": 35}),
    ("summarize_thread", "오류: post_id가 정수가 아님", {"post_id": "abc"}),
]


def _cut(s, n=90):
    s = str(s).replace("\n", " ")
    return s if len(s) <= n else s[:n] + "…"


def show_data(tool, d):
    if tool == "search_posts":
        print(f"     전체 {d['total']}개 중 {d['count']}개")
        for p in d["posts"]:
            print(f"     - [{p['id']}] {p['title']}  {p['created_at'][:10]}  {p['tags']}")
    elif tool == "search_semantic":
        for p in d["posts"]:
            print(f"     - [{p['post_id']}] {p['title']} > {p['heading']}  {p['score']:.3f}")
    elif tool == "get_post":
        print(f"     [{d['id']}] {d['title']}  ({d['author']}, {d['created_at'][:10]}, 태그 {d['tags']})")
        print(f"     본문 {len(d['body'])}자, 댓글 {len(d['comments'])}개: {_cut(d['body'])}")
    elif tool == "detect_duplicate":
        print(f"     판정: {d['label']} ({d['verdict']}), 기준 {d['thresholds']}")
        for m in d["matches"]:
            print(f"     - [{m['post_id']}] {m['title']}  {m['score']:.3f}  {m['level']}")
    elif tool == "suggest_tags":
        print(f"     추천 태그: {d['tags']}  새 태그: {d['new_tag']}")
        print(f"     이유: {_cut(d['reason'], 120)}")
    elif tool == "summarize_thread":
        print(f"     [{d['post_id']}] {d['title']}  (캐시 {'사용' if d['cached'] else '안 씀'})")
        print(f"     요약: {_cut(d['summary'], 200)}")
        for p in d["key_points"]:
            print(f"       · {_cut(p, 110)}")
        if d.get("comments_summary"):
            print(f"     댓글: {_cut(d['comments_summary'], 150)}")


def parse(result):
    if result.structuredContent:
        sc = result.structuredContent
        return sc.get("result", sc)
    text = "".join(c.text for c in result.content if getattr(c, "type", "") == "text")
    try:
        return json.loads(text)
    except ValueError:
        return {"ok": False, "error": {"code": "CLIENT", "message": text}}


async def main(only=None):
    params = StdioServerParameters(command=sys.executable, args=["-m", "board_mcp.server"], cwd=str(ROOT))
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            listed = await session.list_tools()
            print(f"MCP 서버 연결 (stdio). 도구 {len(listed.tools)}개: {', '.join(t.name for t in listed.tools)}\n")
            passed = 0
            cases = [c for c in CASES if not only or c[0] == only]
            for tool, label, args in cases:
                expect_ok = label.startswith("정상")
                start = time.perf_counter()
                res = parse(await session.call_tool(tool, args))
                ms = round((time.perf_counter() - start) * 1000)
                good = res.get("ok") == expect_ok
                passed += good
                mark = "PASS" if good else "FAIL"
                print(f"[{mark}] {tool} - {label}  ({ms} ms)")
                print(f"     입력: {_cut(json.dumps(args, ensure_ascii=False), 120)}")
                if res.get("ok"):
                    show_data(tool, res["data"])
                else:
                    e = res["error"]
                    print(f"     → ok=false  {e['code']}: {e['message']}")
                print()
            print(f"결과: {passed}/{len(cases)} 기대대로 동작 (호출 로그: logs/mcp.jsonl)")
            return passed == len(cases)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ok = asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else None))
    sys.exit(0 if ok else 1)
