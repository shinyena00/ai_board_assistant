# Agent

## 1. 개요

사용자의 요청을 보고 필요한 도구를 스스로 골라 실행한 뒤 결과를 모아 답합니다. 도구는 모두 MCP 서버(`board_mcp`, [mcp.md](mcp.md))의 것을 MCP 클라이언트로 호출합니다. 실행 방식은 두 가지입니다.

```
질문 (화면 하단 AI 도우미 입력창, mode=ask)
  요청 분류 → [모델이 도구 선택 → MCP로 실행 → 결과를 모델에 전달] 최대 5단계 반복 → 답변

글쓰기 점검 ("AI로 점검", mode=check_draft) - 순서 고정
  detect_duplicate → 관련 글 상위 2개 get_post → suggest_tags → Gemini 1번으로 종합
```

## 2. 명세 (현재 상태)

### API `POST /api/agent/run`

| mode | 요청 | 제한 |
| --- | --- | --- |
| `ask` (기본) | `{"question": "..."}` | 2000자 이하 |
| `check_draft` | `{"mode": "check_draft", "title": "...", "body": "..."}` | 제목 200자, 본문 50,000자 이하. 본문 필수, 제목은 비어도 됨(도구에는 본문 앞 50자를 임시 제목으로) |

두 mode 공통 응답 `200`

- `run_id`, `mode`, `request_type: {key, label}`, `total_ms`
- `tools_used: [{tool, count}]`: 실제로 실행한 도구 (차단된 호출은 빼고 셈)
- `calls: [{step, tool, input, ok, blocked, ms, result, error}]`: 단계별 실행 과정. `result`는 결과 한 줄 설명
- `failed_tools: [{tool, code, message}]`: 실행했지만 실패한 도구

`ask`에 더해지는 것: `answer`(마크다운), `sources: [{post_id, title, url, heading, snippet, score}]`(답변이 `[번호]`로 인용했고 도구 결과에 실제로 나온 글만. `heading`·`snippet`·`score`는 `search_semantic`으로 찾은 글에만 있음)

`check_draft`에 더해지는 것

- `duplicate_label`(중복 가능성 높음 / 관련 글 / 없음 / 확인 못 함), `related_posts`(`detect_duplicate`의 `matches`), `tags`, `new_tag`
- `review: {duplicate_judgement, recommendation: new_post|comment, comment_post_id, reason, improved_title}`. Gemini 종합이 실패하면 `null`이고 `review_error`에 이유

오류 `{error}`: 입력이 틀림 `400`, Gemini 무료 한도 `429`, Gemini 혼잡 `503`, 그 밖의 Gemini 실패 `502`, MCP 서버 연결 실패 `500`

### 요청 유형 (→ A1)

| key | 이름 | 힌트로 주는 도구 |
| --- | --- | --- |
| `qa` | 게시판 질문 답변 | `search_semantic` → 부족하면 `get_post`, 조건 검색은 `search_posts` |
| `duplicate` | 중복 글 확인 | `detect_duplicate` |
| `writing` | 글쓰기 보조 | 태그는 `suggest_tags`, 제목은 모델이 직접 |
| `summary` | 댓글 요약 | `summarize_thread` |
| `other` | 기타 | 할 수 있으면 시도, 게시판과 무관하면 할 수 있는 일 안내 |

유형을 추가하려면 `agent/loop.py`의 `REQUEST_TYPES`에 한 줄 더한다. 분류가 실패하면 `other`로 계속한다.

### 안전장치 (→ A3, A4)

| 항목 | 값 | 위치 |
| --- | --- | --- |
| 최대 단계 | 5 (모델이 도구를 고르는 횟수). 다 쓰면 도구 없이 최종 답변을 한 번 요청 | `loop.MAX_STEPS` |
| 같은 (도구, 입력) | 실행하지 않고 `BLOCKED`로 모델에 알림 | `toolbox.Toolbox` |
| 같은 도구 | 한 번의 실행에서 최대 2번, 넘으면 `BLOCKED` | `toolbox.MAX_CALLS_PER_TOOL` |
| 도구 시간 제한 | 60초, 넘으면 `TIMEOUT` | `toolbox.TOOL_TIMEOUT` |
| 모델에 넘기는 도구 결과 | 최대 12,000자 | `toolbox.RESULT_CHARS` |

- 도구가 실패해도 멈추지 않는다. 오류를 모델에 돌려주고 계속하며, 답변 끝에 "실패한 도구"와 이유를 코드로 붙인다. 점검에서도 실패한 도구만 비우고 나머지 결과를 보여준다.

### 모델

- `llm.RunModel`: [rag.md](rag.md) R11과 같은 시간 제한(`CHAT_TIMEOUT`)과 예비 모델. 기본 모델이 한 번 실패하면 그 실행이 끝날 때까지 예비 모델만 쓴다 (→ A5).
- `suggest_tags`, `summarize_thread`는 MCP 서버 안에서 따로 Gemini를 부르므로 거기서 다시 시간 제한을 기다릴 수 있다.

### 화면

- 하단 AI 도우미 입력창(모든 화면, `static/assistant.js`) (→ A8)
  - 화면 맨 아래에 고정. Enter로 전송, Shift+Enter로 줄바꿈.
  - 답변은 입력창 위로 펼쳐진다(화면 높이의 60%까지, 안에서 스크롤): 답변, 참고한 글, 요청 유형, 사용한 도구, 실행 과정(접기/펼치기).
  - "접기"로 닫고 "지난 답변"으로 다시 연다. 다른 화면으로 가도 마지막 질문과 답변이 남는다(`sessionStorage`, 브라우저 탭을 닫으면 사라짐). 답변을 기다리는 중에 다른 화면으로 가면 그 답변은 못 받는다.
  - 실패하면 안내를 보여주고 질문은 입력창에 남긴다.
  - 예전 주소 `/assistant`는 목록으로 이동한다.
- `/write` "AI로 점검": 중복 가능성, 관련 글, 제안(새 글 / 기존 글에 댓글), 추천 제목, 추천 태그, 실패한 도구, 실행 정보. 추천 제목과 태그는 버튼을 누르면 입력칸에 들어간다(태그는 기존 값 뒤에 추가). 점검은 저장을 막지 않는다.

### 실행 로그

`logs/agent.jsonl`에 실행마다 한 줄 (git 제외): `time, run_id, mode, request, request_type, calls[{step, tool, input, ok, blocked, ms, error}], answer, total_ms, model, error`. 요청과 도구 입력의 문자열은 300자까지만, 최종 답변은 전부 남긴다. `model`은 마지막에 쓴 모델이다.

### 시연/테스트 결과 (2026-12-15)

`python -m agent.demo` (하나만: `python -m agent.demo qa`). 이날은 `gemini-3.8-flash`가 계속 혼잡해서 모든 실행이 시간 초과·503 뒤 예비 모델로 답했다. 아래 시간에는 그 대기가 들어 있다.

| 실행 | 요청 | 사용한 도구 | 시간 | 결과 |
| --- | --- | --- | --- | --- |
| qa | 스택 카나리는 어떤 공격을 막아? | `search_semantic` | 15.9초 | 36번을 근거로 답변 |
| date | 9월에 쓴 malloc 태그 글 찾아줘 | `search_posts` | 12.4초 / 12.1초 (2번) | 33, 35, 37, 38번 (→ A9) |
| duplicate | 메모이제이션 피보나치 글을 쓰려는데 비슷한 글 있어? | `detect_duplicate` | 24.5초 | 25번(0.868), 5번, 26번 안내 |
| writing | calloc 글 제목이랑 태그 추천 | `suggest_tags` | 40.5초 | 제목 2개, `malloc, C, memory` |
| summary | 35번 글 댓글 요약해줘 | `summarize_thread` | 21.7초 | 댓글 질문과 답변 요약 |
| other | 오늘 서울 날씨 어때? | 없음 | 22.6초 | 할 수 있는 일 안내 |
| check | 과제 예시(아래) | `detect_duplicate`, `get_post`, `suggest_tags` | 38.2초 | 새 글로 올리기 제안 |
| repeat | 같은 호출을 반복하는 상황 | `get_post` ×2, 3번 차단 | 28.2초 | 5단계 뒤 최종 답변 |
| failure | qa와 같은 질문, 임베딩 고장 | `search_semantic`(실패) → `search_posts` → `get_post` | 27.2초 | 36번으로 답변 + 실패한 도구 표시 |

- check 입력: "프로세스와 스레드 차이를 공부했는데 문맥 교환 비용이 아직 헷갈립니다. 이 질문을 게시판에 올려도 될까요?" → 관련 글 40번 Pintos(0.799), "주제가 다르니 새 글로", 추천 제목 "프로세스와 스레드의 차이 및 문맥 교환 비용 질문", 태그 `OS, thread` + 새 태그 `context-switching`. 태그와 제목은 실행할 때마다 조금 달라진다.
- repeat는 도구 선택만 정해진 대본(35, 35, 33, 36, 35번 `get_post`)으로 바꿔 끼운 것이다. 실제 모델은 시연 중 같은 호출을 반복하지 않았다. 도구 실행, 차단, 최종 답변은 실제 코드와 Gemini다.
- failure는 MCP 서버에 없는 임베딩 모델 이름을 줘서 `search_semantic`만 실패하게 했다. 다른 도구로 바꾼 것은 모델이 스스로 고른 것이다.

### 코드 위치

| 파일 | 역할 |
| --- | --- |
| `agent/loop.py` | 요청 분류, 도구 선택 루프, 답변·출처 정리 |
| `agent/check_draft.py` | 글쓰기 점검 (고정 순서, 종합) |
| `agent/toolbox.py` | MCP 클라이언트 연결, 안전장치, 호출 기록 |
| `agent/runlog.py` | `logs/agent.jsonl` |
| `agent/demo.py` | 시연/테스트 |
| `llm.py` | `RunModel`, Gemini 오류 안내 문구 |
| `static/assistant.js` | 하단 AI 도우미 입력창 |
| `static/common.js` | `agentRunHtml`: 실행 과정 표시 (하단 입력창, 글쓰기 점검 공통) |

## 3. 결정과 이유

### A1. 요청 유형 분류 — 확정

- 결정: structured output으로 5가지 중 하나를 고른다. 로그·화면 표시와 프롬프트 힌트로만 쓰고 도구 선택은 루프의 모델이 한다. "기타"도 막지 않는다.
- 이유: 분류가 도구를 정해 버리면 정해진 종류의 요청밖에 못 받고, 잘못 분류하면 답도 틀린다. 힌트로만 쓰면 분류가 틀려도 루프가 바로잡을 수 있다.
- 실제로 repeat 시연의 "35번 글 핵심이 뭐야?"는 댓글 요약으로 분류됐지만 답변에는 문제가 없었다.

### A2. 루프 직접 작성 — 확정

- 결정: LangChain `create_agent`를 쓰지 않고 `bind_tools`와 반복문으로 직접 쓴다.
- 이유: 도구 선택 → 실행 → 결과 전달이 어떻게 도는지 배우는 게 목적이고, 반복 차단과 실패 처리를 원하는 자리에 넣기 쉽다.

### A3. 반복 방지 — 확정

- 결정: 최대 5단계, 같은 (도구, 입력) 차단, 같은 도구 최대 2번. 차단하면 모델에 이유를 알려 다른 방법을 찾게 한다.
- 입력 비교 전에 `None` 인자를 빼고 `35.0`을 `35`로 바꿔, 표현만 다른 같은 호출도 잡는다.
- 한계: 글 3개 이상을 `get_post`로 읽어 비교하는 요청은 2개까지만 읽는다.

### A4. 실패한 도구는 코드로 표시 — 확정

- 결정: 도구가 실패해도 진행하고, "실패한 도구와 이유"는 모델에 맡기지 않고 코드가 답변 끝에 붙인다.
- 이유: 프롬프트로만 시키면 모델이 빠뜨릴 수 있다.

### A5. 한 실행에서는 예비 모델로 한 번만 전환 — 확정

- 문제: Agent는 한 번에 Gemini를 3번 이상 부른다(분류, 도구 선택, 답변). 호출마다 기본 모델을 15초씩 기다리면 45초가 넘는다.
- 결정: 기본 모델이 한 번 실패하면 그 실행 동안은 예비 모델만 쓴다. 다음 실행은 다시 기본 모델부터 시도한다.

### A6. MCP 서버는 실행마다 새로 띄움 — 확정

- 결정: 실행마다 stdio로 서버를 시작하고 끝나면 닫는다.
- 이유: Chroma는 다른 프로세스가 바꾼 인덱스를 바로 못 볼 수 있다([rag.md](rag.md)). 새로 띄우면 방금 쓴 글도 검색된다. 대신 실행마다 서버 시작 시간이 든다.

### A7. 글쓰기 점검은 순서 고정 — 확정

- 결정: 모델이 도구를 고르게 하지 않고 코드로 순서를 정한다. 도구 호출, 로그, 실패 처리는 질문 처리와 같은 것을 쓴다.
- 이유: 점검은 할 일이 항상 같다. 고정하면 빠지는 항목이 없고 모델 호출도 줄어든다.
- 모델이 검사 결과에 없는 글 번호를 추천하면 버리고, 댓글 제안인데 번호가 없으면 가장 비슷한 글로 채운다.

### A8. AI 도우미는 하단 입력창 하나로 — 확정

- 결정: 별도 탭(`/assistant` 화면)을 없애고 모든 화면 맨 아래 입력창에서 모든 요청을 받아 Agent가 처리한다.
- 이유: 글을 보거나 쓰다가 화면을 옮기지 않고 바로 물어볼 수 있다. 답변 속 글 링크를 눌러도 답변이 남도록 마지막 답변을 저장한다.
- `POST /api/rag/ask`는 API로 남겨 둔다.
- 대가: 단순 질문은 모델 호출이 늘어 RAG만 쓸 때보다 느리다.

### A9. 프롬프트에 오늘 날짜 — 확정

- 문제: "9월에 쓴 malloc 태그 글 찾아줘"에서 모델이 올해가 몇 년인지 몰라 2023년, 2024년 9월을 검색했다. 0개가 나와 다른 도구로 돌아갔고, 4개 중 2개만 찾았다.
- 결정: 실행할 때마다 오늘 날짜를 프롬프트에 넣고, 연도가 없으면 가장 최근에 지난 시기로 보게 한다.
- 결과: 같은 질문 2번 모두 한 번의 `search_posts`로 4개를 찾았다(33, 35, 37, 38번).

## 4. 변경 이력

- 2026-12-15 결정 A1~A8, Agent와 글쓰기 점검 구현, 화면 연결, 시연 8가지 실행
- 2026-12-15 AI 도우미 탭을 없애고 모든 화면 하단 입력창으로 변경 (A8)
- 2026-12-15 프롬프트에 오늘 날짜 추가: 연도 없는 기간 요청이 엉뚱한 해를 검색하던 문제 (A9)
