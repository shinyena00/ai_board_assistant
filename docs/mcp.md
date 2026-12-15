# MCP 도구

## 1. 개요

게시판 기능을 MCP(Model Context Protocol) 도구 6개로 노출합니다. 진짜 MCP 서버(FastMCP, stdio)라서 Agent([agent.md](agent.md))나 다른 MCP 클라이언트(Claude Desktop 등)가 서버를 띄워 도구를 고르고 호출할 수 있습니다. 도구 로직은 순수 함수로 분리해 Flask API(상세 페이지 "AI 요약")도 같은 함수를 씁니다.

```
MCP 클라이언트(Agent, demo_client) ──stdio──▶ board_mcp/server.py (FastMCP, 호출 로그)
                                                   │
Flask (/api/posts/<id>/summary) ─────────────▶ board_mcp/tools.py (검증, 순수 함수)
                                                   ├─ MongoDB (검색·조회·요약 캐시)
                                                   ├─ Chroma board_posts (중복 탐지)
                                                   └─ Gemini (태그 추천·요약, llm.py)
```

| 도구 | 하는 일 | 외부 호출 |
| --- | --- | --- |
| `search_posts` | 제목·본문 키워드 + 태그 + 기간으로 글 찾기 | MongoDB |
| `search_semantic` | 질문의 뜻과 비슷한 글 찾기 (RAG 검색 결과만) | Gemini 임베딩, Chroma |
| `get_post` | 글 하나(본문·댓글) | MongoDB |
| `detect_duplicate` | 작성 중인 글과 비슷한 기존 글 (중복 / 관련) | Gemini 임베딩, Chroma |
| `suggest_tags` | 기존 태그 목록에서 태그 추천, 새 태그 최대 1개 | Gemini |
| `summarize_thread` | 글 본문과 댓글 요약 (캐시) | Gemini, MongoDB |

## 2. 명세 (현재 상태)

### 실행

```bash
python -m board_mcp.server        # MCP 서버 (stdio). 보통은 MCP 클라이언트가 이 명령으로 띄운다
python -m board_mcp.demo_client   # 시연/테스트: 도구마다 정상 1번 + 오류 1번 호출
python -m board_mcp.demo_client get_post   # 도구 하나만
```

- MongoDB가 켜져 있어야 하고, `detect_duplicate`는 글 단위 벡터(`board_posts`)가 있어야 한다. 없으면 `python -m rag.reindex --posts` (→ [rag.md](rag.md) R9)
- 다른 MCP 클라이언트에 등록할 때: command `<프로젝트>/venv/Scripts/python.exe`, args `["-m", "board_mcp.server"]`, cwd 프로젝트 폴더
- stdio 서버라 stdout은 MCP 메시지 전용이다. 서버 코드에서 `print` 금지, 로그는 stderr와 `logs/mcp.jsonl`로만 (→ M2)

### 응답 형식 (→ M5)

```json
{"ok": true, "data": { ... }}
{"ok": false, "error": {"code": "NOT_FOUND", "message": "9999번 게시글이 없습니다"}}
```

| 코드 | 언제 | Flask로 쓸 때 |
| --- | --- | --- |
| `INVALID_ARGUMENT` | 타입·범위·길이·날짜 형식이 틀림, 모르는 인자 | 400 |
| `NOT_FOUND` | 없는 글 번호 | 404 |
| `UPSTREAM_ERROR` | Gemini(채팅·임베딩) 실패: 혼잡, 시간 초과, 무료 한도(429) | 503 |
| `INTERNAL` | 그 밖의 서버 오류 (DB 연결 등) | 500 |

### 도구

#### `search_posts(query?, tags?, date_from?, date_to?, limit=10)` (→ M3)

| 인자 | 규칙 |
| --- | --- |
| `query` | 문자열, 100자 이하. 제목 또는 본문에 들어 있는 글 (부분 일치, 대소문자 무시, 정규식 특수문자는 글자 그대로) |
| `tags` | 문자열 리스트, 최대 10개, 각 30자 이하. 태그를 **모두** 가진 글 |
| `date_from`, `date_to` | `YYYY-MM-DD`, 둘 다 그날 포함. `date_from > date_to`면 오류 |
| `limit` | 정수 1~20 |

- 인자를 모두 비우면 최신 글 `limit`개. 정렬은 최신순(작성일, 같으면 번호).
- `data`: `{total, count, posts: [{id, title, author, tags, created_at, comment_count, snippet, url}]}`. `total`은 조건에 맞는 전체 개수, `snippet`은 키워드 주변 120자(키워드 없으면 본문 앞).

#### `search_semantic(query, limit=5)` (→ M9)

- `query` 필수 500자 이하, `limit` 정수 1~5.
- RAG와 같은 검색(`rag.store.search`, 임계값 [rag.md](rag.md) R7)을 하고 답변은 만들지 않는다. 임계값을 넘는 글이 없으면 빈 목록.
- `data`: `{count, posts: [{post_id, title, heading, snippet, score, url}]}`, 점수순. `snippet`은 가장 비슷한 chunk의 앞 500자.

#### `get_post(post_id)`

- `post_id`: 1 이상 정수. 없으면 `NOT_FOUND`.
- `data`: 상세 API와 같은 모양 + `url` (`{id, title, author, tags, created_at, comment_count, source_url, body, comments, url}`)

#### `detect_duplicate(title, body, exclude_post_id?)` (→ M4)

- `title` 필수 200자 이하, `body` 필수 50,000자 이하(앞 1500자만 비교에 씀), `exclude_post_id`는 이미 저장된 글을 점검할 때 자기 자신을 빼려고 씀.
- 작성 중인 글을 글 단위 벡터로 임베딩해 `board_posts`에서 가장 가까운 글 5개를 찾고, 점수로 판정한다.

| 점수(코사인 유사도) | `level` | 판정 `label` |
| --- | --- | --- |
| 0.90 이상 | `duplicate` | 중복 가능성 높음 |
| 0.78 ~ 0.90 | `related` | 관련 글 |
| 0.78 미만 | (목록에서 뺌) | 없음 |

- `data`: `{verdict, label, matches: [{post_id, title, score, level, url}], thresholds: {duplicate, related}}`. `verdict`는 가장 높은 글 기준.
- 임계값은 `board_mcp/tools.py`의 `DUPLICATE_THRESHOLD`, `RELATED_THRESHOLD`.

#### `suggest_tags(title, body)` (→ M6)

- `title` 필수 200자 이하, `body` 필수 50,000자 이하(앞 4000자만 Gemini에 보냄).
- 게시판의 기존 태그 전체(`distinct("tags")`)를 프롬프트에 넣고, Gemini가 `with_structured_output`으로 `{tags, new_tag, reason}`을 답한다.
- 후처리: 목록에 없는 태그는 버리고 철자를 기존 태그로 맞춘다(대소문자 무시), 최대 5개. `new_tag`가 사실 기존 태그면 `tags`로 옮긴다. 새 태그는 최대 1개(없으면 `null`).
- `data`: `{tags, new_tag, reason}`

#### `summarize_thread(post_id, use_cache=true)` (→ M7)

- 본문(앞 12,000자)과 댓글 전체를 Gemini에 보내 `with_structured_output`으로 요약한다.
- `data`: `{post_id, title, summary, key_points: [...], comments_summary, comment_count, created_at, cached}`. 댓글이 없으면 `comments_summary`는 `null`.
- 캐시: MongoDB `summaries` 컬렉션 `{_id: post_id, hash, data}`. `hash`는 프롬프트 버전 + 제목 + 본문 + 댓글의 SHA-256. 같으면 Gemini를 부르지 않고 `cached: true`. 댓글이 달리면 해시가 바뀌어 다시 요약한다.

### Gemini 설정

- `suggest_tags`, `summarize_thread`는 RAG 답변과 같은 `llm.py`를 쓴다: 시간 제한 `CHAT_TIMEOUT`(기본 15초), 재시도 1번, 실패하면 예비 모델 `CHAT_MODEL_FALLBACK`(→ [rag.md](rag.md) R11). 혼잡하면 15초 + 예비 모델 시간만큼 걸린다(실측 약 16초).
- `detect_duplicate`의 임베딩은 무료 한도(429)에 걸리면 기다리지 않고 바로 `UPSTREAM_ERROR` (도구 호출이 1분씩 멈추지 않게).

### 호출 로그 (→ M8)

MCP 서버로 들어온 호출마다 `logs/mcp.jsonl`에 한 줄 (`logs/`는 git 제외). Flask API에서 직접 부른 것은 남지 않는다.

```json
{"time": "2026-12-14T21:38:42", "tool": "get_post", "input": {"post_id": 9999}, "ok": false, "duration_ms": 4,
 "error": {"code": "NOT_FOUND", "message": "9999번 게시글이 없습니다"}}
```

- `input`의 문자열은 300자까지만 남긴다(본문 전체가 로그에 쌓이지 않게).

### 화면 연결: AI 요약

- 상세 페이지(`/posts/<id>`) "AI 요약" 버튼 → `POST /api/posts/<id>/summary` → `summarize_thread`
- 응답 `200`: `summarize_thread`의 `data` 그대로. 오류는 위 표의 상태 코드와 `{error: message}`.
- 화면: 요약, 핵심 내용 목록, 댓글 요약. 저장된 요약이면 "저장된 요약" 표시. 요청 중에는 버튼 비활성화.

### 시연/테스트 스크립트 결과 (2026-12-14, `search_semantic`은 2026-12-15)

`python -m board_mcp.demo_client` — 실제 MCP 클라이언트(stdio)로 서버를 띄워 호출, 12/12 기대대로 동작.

| 도구 | 정상 호출 | 결과 | 오류 호출 | 결과 |
| --- | --- | --- | --- | --- |
| `search_posts` | `malloc` + 태그 `C` + 2026-09 | 3개(38, 35, 33), 52ms | `limit: 50` | `INVALID_ARGUMENT` |
| `search_semantic` | "free 한 뒤에 다시 할당하면 왜 같은 주소가 나와?" | 성공, 1.0초 | 빈 질문 | `INVALID_ARGUMENT` |
| `get_post` | 35 | 본문 3437자, 댓글 3개, 5ms | 9999 | `NOT_FOUND` |
| `detect_duplicate` | 35번과 거의 같은 초안 | 중복 가능성 높음: 35(0.915), 관련 39·33·37, 0.9초 | 빈 제목 | `INVALID_ARGUMENT` |
| `suggest_tags` | malloc 초안 | `malloc, memory, security`, 새 태그 없음, 1.5초 | `body: 123` | `INVALID_ARGUMENT` |
| `summarize_thread` | 35 | 요약 + 핵심 4개 + 댓글 요약, 16초(예비 모델) | `post_id: "abc"` | `INVALID_ARGUMENT` |

### 코드 위치

| 파일 | 역할 |
| --- | --- |
| `board_mcp/tools.py` | 도구 로직(순수 함수), 입력 검증, 오류 코드, 요약 캐시 |
| `board_mcp/server.py` | FastMCP 서버(stdio), 도구 등록·인자 스키마, 호출 로그 |
| `board_mcp/demo_client.py` | 시연/테스트 MCP 클라이언트 |
| `llm.py` | Gemini 채팅 모델 공통 설정 (시간 제한, 예비 모델, structured output) |
| `rag/store.py` | 글 단위 벡터 `board_posts`, `similar_posts` |
| `app.py` | `POST /api/posts/<id>/summary` |

## 3. 결정과 이유

### M1. 도구 5개 — 확정 (2026-12-15 M9로 6개)

- 결정: `search_posts`, `get_post`, `detect_duplicate`, `suggest_tags`, `summarize_thread`
- 뺀 것: `create_post_draft`(Gemini가 글 초안 작성). 게시판 데이터를 쓰는 도구가 아니라 LLM 글쓰기 자체라 Agent가 직접 하면 되고, 도구로 두면 Agent가 불필요하게 고를 수 있다.

### M2. 진짜 MCP 서버(FastMCP, stdio) + 순수 함수 — 확정

- 결정: 공식 `mcp` 파이썬 SDK의 FastMCP로 stdio 서버를 만든다. 도구 로직은 `board_mcp/tools.py` 순수 함수로 분리하고, 서버는 등록과 로그만 한다.
- 이유: 다음 단계 Agent가 MCP 클라이언트로 서버를 띄워 도구 목록을 받고 호출하는 실제 구조를 그대로 써 보기 위해. 순수 함수라 Flask API(AI 요약)와 테스트에서 MCP 없이도 같은 로직을 쓴다.
- SDK 버전: `mcp>=1.24,<2`. mcp 2.x는 FastMCP 이름이 `MCPServer`로 바뀌었고, Agent 단계에서 쓸 `langchain-mcp-adapters`가 `mcp<2`를 요구한다.
- stdio 주의: stdout에 MCP 메시지 말고 다른 글자가 섞이면 클라이언트가 깨진다. `print` 금지, 로그는 stderr·파일로.
- 인자 검증 위치: 타입 검증까지 `tools.py`가 해서 `INVALID_ARGUMENT`로 답한다. MCP SDK의 자동 검증(pydantic)을 그대로 두면 타입이 틀릴 때 SDK 오류 문자열(`isError`)이 나가 응답 형식이 둘로 갈라지기 때문에, 서버 인자는 `Any` + `WithJsonSchema`로 클라이언트에 보여줄 스키마만 붙였다.

### M3. search_posts는 키워드 검색 — 확정

- 결정: 제목·본문 문자열 부분 일치 + 태그 + 기간 필터. 의미 검색은 RAG가 담당한다(도구로는 `search_semantic`, M9).
- 이유: RAG는 "질문의 뜻"으로 찾지만 "9월에 쓴 malloc 태그 글", "제목에 Pintos 들어간 글"처럼 정확한 조건 검색은 못 한다. Agent가 두 가지를 골라 쓸 수 있게 역할을 나눴다.
- 태그는 "모두 포함"(AND). `limit` 최대 20은 Agent 컨텍스트가 너무 커지지 않게.

### M4. detect_duplicate 임계값 — 확정 (0.85/0.75 → 0.90/0.78)

- 방식: 글 단위 벡터(글 하나 = 벡터 하나, 제목 + 태그 + 본문 앞 1500자, `task_type=SEMANTIC_SIMILARITY`) 코사인 유사도 (→ [rag.md](rag.md) R9)
- 처음 안: 0.85 이상 중복, 0.75~0.85 관련
- 실측 (2026-12-14, 글 48개)

| 비교 | 점수 |
| --- | --- |
| 재귀 피보나치 5 ↔ 메모이제이션 25 | 0.836 |
| malloc과 free 33 ↔ 청크 재사용 35 | 0.839 |
| 33 ↔ malloc 구현 39 / 35 ↔ heap overflow 37 | 0.822 / 0.840 |
| 메모이제이션 25 ↔ 계단 오르기 26 | 0.867 |
| Mini GPT 연재 44 ↔ 45 / 46 ↔ 47 | 0.886 / 0.902 |
| 다른 주제 (5 ↔ 33, 1 ↔ 12, 12 ↔ 44) | 0.705 / 0.709 / 0.655 |
| 기존 글끼리 전체 1128쌍 | 중간값 0.704, 상위 5% 0.817, 최대 0.902, 0.85 이상 28쌍 |
| 25번을 다시 쓴 초안 → 25 | **0.914** |
| 35번을 다시 쓴 초안 → 35 | **0.915** |
| 질문 "재귀 피보나치가 너무 느려요" → 5 / 25 | 0.812 / 0.800 |
| 질문 "malloc이랑 free 쓸 때 주의할 점" → 33 | 0.872 |
| 게시판에 없는 주제(React, 도커) → 가장 높은 글 | 0.709 / 0.731 |

- 관찰: 피보나치·malloc 글 쌍(0.836, 0.839)은 같은 주제를 다른 내용으로 쓴 "관련 글"이지 중복이 아니다. 0.85로 두면 서로 다른 연재 글·같은 분야 글 28쌍이 "중복"이 된다. 실제로 같은 내용을 다시 쓴 초안은 0.91 이상.
- 결정: 0.90 이상 "중복 가능성 높음", 0.78~0.90 "관련 글", 0.78 미만 "없음". 0.78은 관련 질문(0.80)과 무관한 주제(최대 0.73) 사이.
- 한계: 같은 연재의 다음 편(46 ↔ 47, 0.902)은 중복으로 나올 수 있다. 판정은 경고일 뿐 저장을 막지 않는다.
- 고려한 것: chunk 인덱스 점수의 글별 최댓값 — 섹션 하나만 겹쳐도 높게 나와서 "글 전체가 같은가"를 보기 어렵다.

### M5. 응답 형식과 오류 코드 — 확정

- 결정: 성공 `{ok: true, data}`, 실패 `{ok: false, error: {code, message}}`, 코드 4개(2. 명세).
- 이유: Agent(LLM)가 실패를 문장으로 이해하고 다음 행동을 고를 수 있게 한다(인자를 고쳐 다시 / 다른 도구 / 사용자에게 안내). 예외를 던지면 SDK 오류 문자열로 바뀌어 원인 구분이 안 된다. `UPSTREAM_ERROR`는 잠시 뒤 다시 하면 되는 오류, `INVALID_ARGUMENT`는 인자를 고쳐야 하는 오류로 구분된다.

### M6. suggest_tags — 확정

- 결정: 기존 태그 목록에서 고르고 새 태그는 최대 1개. `with_structured_output`으로 형식을 강제하고, 목록에 없는 태그는 코드에서 한 번 더 걸러낸다.
- 이유: 자유롭게 만들게 하면 `memory`/`Memory`/`메모리`처럼 비슷한 태그가 늘어 태그 필터가 쓸모없어진다. 새 주제를 위한 여지로 1개만 허용.

### M7. summarize_thread 캐시 — 확정

- 결정: 글·댓글 해시가 같으면 저장된 요약을 돌려준다. `summaries` 컬렉션에 글마다 최신 요약 하나.
- 이유: 요약은 Gemini 호출이 1~16초 걸리고 무료 한도를 쓴다. 글이 안 바뀌면 결과가 같아야 하는 기능이라 캐시해도 손해가 없다. 해시에 프롬프트 버전을 넣어 프롬프트를 바꾸면 자동으로 다시 만든다.

### M8. 호출 로그 — 확정

- 결정: `logs/mcp.jsonl`에 호출마다 한 줄(시간, 도구, 입력, ok, duration_ms, error). `logs/`는 git 제외.
- 이유: Agent가 어떤 도구를 어떤 인자로 몇 번 불렀는지, 어디서 느리거나 실패했는지 확인하려고. JSON Lines라 한 줄씩 추가하기 쉽고 나중에 집계하기도 쉽다.

### M9. search_semantic 추가 — 확정

- 결정: RAG 검색을 MCP 도구로 추가한다. 답변은 만들지 않고 찾은 글과 조각만 돌려준다.
- 이유: Agent가 개념 질문에 답하려면 뜻으로 찾는 검색이 필요하다. 답변은 Agent가 여러 도구 결과를 모아 쓰므로 도구 안에서 또 만들면 Gemini 호출만 늘어난다.
- 조각은 500자: RAG 화면용 150자로는 답할 근거가 부족하다.

## 4. 변경 이력

- 2026-12-14 MCP 결정 M1~M8 (도구 5개, `create_post_draft` 제외)
- 2026-12-14 MCP 서버·도구 5개 구현, 시연 스크립트 10/10
- 2026-12-14 `detect_duplicate` 임계값: 0.85/0.75 → 0.90/0.78 (실측, M4)
- 2026-12-14 상세 페이지 "AI 요약" 버튼 연결 (`POST /api/posts/<id>/summary`, 캐시)
- 2026-12-14 RAG 답변의 Gemini 설정을 `llm.py`로 옮겨 MCP 도구와 같이 씀
- 2026-12-15 `search_semantic` 추가 (도구 6개, M9), 시연 스크립트 12/12
- 2026-12-15 Gemini 오류 안내 문구를 `llm.explain_error`로 모음 (RAG API, MCP 도구, Agent 공통)
