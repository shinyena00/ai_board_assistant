"""Agent 시연/테스트: 유형별 질문, 글쓰기 점검, 반복 방지, 실패 처리를 실제로 실행한다.

실행: python -m agent.demo                 (전체, Gemini를 여러 번 부른다)
      python -m agent.demo qa check        (고른 것만: qa date duplicate writing summary other check repeat failure)
"""
import sys

from langchain_core.messages import AIMessage

import llm
from agent import check_draft, loop

ASK = {
    "qa": "스택 카나리는 어떤 공격을 막아?",
    "date": "9월에 쓴 malloc 태그 글 찾아줘",
    "duplicate": "메모이제이션으로 피보나치 수열을 빠르게 구하는 방법을 글로 쓰려는데 이미 비슷한 글이 있어?",
    "writing": "이 글 제목이랑 태그 추천해줘: calloc은 malloc과 달리 메모리를 0으로 초기화한다. 초기화하지 않은 메모리를 읽으면 쓰레기 값이 나온다.",
    "summary": "35번 글 댓글 요약해줘",
    "other": "오늘 서울 날씨 어때?",
}
CHECK_BODY = "프로세스와 스레드 차이를 공부했는데 문맥 교환 비용이 아직 헷갈립니다. 이 질문을 게시판에 올려도 될까요?"


class RepeatingModel(llm.RunModel):
    """반복 방지 확인용: 도구 선택만 정해진 대본대로 하고(같은 호출 반복, 같은 도구 3번째), 분류와 최종 답변은 진짜 Gemini."""

    script = [("get_post", {"post_id": 35}), ("get_post", {"post_id": 35}), ("get_post", {"post_id": 33}),
              ("get_post", {"post_id": 36}), ("get_post", {"post_id": 35}), ("get_post", {"post_id": 35})]

    def __init__(self):
        super().__init__()
        self.turn = 0

    def invoke(self, messages, tools=None, schema=None):
        if not tools:
            return super().invoke(messages, schema=schema)
        name, args = self.script[self.turn]
        self.turn += 1
        return AIMessage("", tool_calls=[{"name": name, "args": args, "id": f"call_{self.turn}"}])


def show(r):
    print(f"  유형: {r['request_type']['label']}   총 {r['total_ms'] / 1000:.1f}초   run_id {r['run_id']}")
    for c in r["calls"]:
        state = "차단" if c["blocked"] else "성공" if c["ok"] else "실패"
        print(f"  {c['step']}단계 {c['tool']} {str(c['input'])[:90]} → {state} {c['ms']}ms  "
              f"{c['result'] or c['error']['message']}")
    if r["mode"] == "ask":
        print("  출처:", [s["post_id"] for s in r["sources"]])
        print("  답변:", r["answer"].replace("\n", "\n        "))
    else:
        for k in ("duplicate_label", "related_posts", "tags", "new_tag", "review", "review_error"):
            print(f"  {k}: {r[k]}")


def main(names):
    runs = {k: (lambda q=q: loop.run(q)) for k, q in ASK.items()}
    runs["check"] = lambda: check_draft.run("", CHECK_BODY)
    runs["repeat"] = lambda: loop.run("35번 글 핵심이 뭐야?", model=RepeatingModel())
    # 임베딩 모델 이름을 일부러 틀리게 줘서 search_semantic만 실패하게 한다
    runs["failure"] = lambda: loop.run(ASK["qa"], server_env={"EMBED_MODEL": "models/does-not-exist"})
    for name in names or runs:
        print(f"\n=== {name}: {ASK.get(name, CHECK_BODY if name == 'check' else '')}")
        try:
            show(runs[name]())
        except loop.AgentError as e:
            print(f"  오류 {e.status}: {e.message}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
