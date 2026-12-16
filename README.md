# AI 게시판 도우미

개발 공부 게시판의 글을 근거로 질문에 답하고, 글을 올리기 전에 중복과 제목·태그를 점검해 주는 AI 도우미입니다. RAG, MCP, Agent를 직접 구현하며 배우는 개인 프로젝트입니다.

## 한눈에 보기

- **무엇을**: 직접 쓴 공부 블로그 글 48개를 게시판에 담고, AI가 그 글을 찾아 출처와 함께 답합니다.
- **어떻게**: RAG가 글을 찾고, 게시판 기능을 MCP 도구 6개로 만들고, Agent가 필요한 도구를 골라 씁니다. Agent 루프는 프레임워크 없이 직접 작성했습니다.
- **시연 순서**
  1. 챗봇에 "스택 카나리는 어떤 공격을 막아?" → 출처 `[36]`과 실행 과정 확인
  2. 챗봇에 "9월에 쓴 malloc 태그 글 찾아줘" → 질문에 따라 다른 도구를 고르는 것 확인
  3. 글쓰기에서 "AI로 점검" → 중복 가능성, 새 글/댓글 제안, 추천 제목·태그

| 챗봇 답변 | AI로 점검 |
| --- | --- |
| ![챗봇 답변과 실행 과정](docs/images/chatbot.png) | ![글쓰기 AI 점검 결과](docs/images/check-draft.png) |

## 전체 구조

```mermaid
flowchart LR
  UI["화면<br/>목록 · 글 · 글쓰기 · 챗봇"] --> F["Flask API"]
  F --> A["Agent<br/>도구 선택 루프 / 글쓰기 점검"]
  F --> DB[("MongoDB<br/>글 · 댓글")]
  A -->|"MCP (stdio)"| M["MCP 서버<br/>도구 6개"]
  A -->|"분류 · 도구 선택 · 답변"| G["Gemini API"]
  M --> DB
  M --> C[("Chroma<br/>벡터")]
  M -->|"임베딩 · 태그 · 요약"| G
```

글·댓글을 저장할 때는 Flask가 Gemini 임베딩으로 벡터를 만들어 Chroma에 바로 반영합니다.

## 사용 기술

- Backend: Flask (JSON API)
- Frontend: HTML + CSS + JavaScript (`fetch`로 API 호출)
- Database: MongoDB
- LLM API: Gemini API (LangChain `init_chat_model`로 호출)
- 벡터 검색: Chroma (로컬 `chroma_db/`), 임베딩은 Gemini `gemini-embedding-001`
- MCP: 공식 `mcp` 파이썬 SDK의 FastMCP (stdio 서버)
- Agent: 직접 작성한 도구 선택 루프 (`bind_tools`), 도구 호출은 `langchain-mcp-adapters`

## 실행 방법

```bash
python -m venv venv
venv\Scripts\activate          # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
copy .env.example .env         # macOS/Linux: cp .env.example .env  → GOOGLE_API_KEY 채우기
python -m seed.seed            # MongoDB에 seed 게시글 48개 넣기 (기존 posts는 지움) + 벡터 인덱스 생성 (몇 분 걸림)
python app.py                  # http://localhost:5000
```

MongoDB가 로컬에서 실행 중이어야 합니다 (`MONGO_URI` 기본값 `mongodb://localhost:27017`).

### 환경 변수

| 이름 | 설명 |
| --- | --- |
| `MONGO_URI` | MongoDB 주소 |
| `MONGO_DB` | DB 이름 (기본 `ai_board`) |
| `GOOGLE_API_KEY` | Google AI Studio에서 발급한 Gemini API 키 |
| `CHAT_MODEL` | LangChain 모델 문자열 (예: `google_genai:<모델 이름>`) |
| `EMBED_MODEL` | 임베딩 모델 (기본 `models/gemini-embedding-001`) |
| `EMBED_DIM` | 임베딩 차원 (기본 768) |
| `RAG_SCORE_THRESHOLD` | 검색 점수(코사인 유사도) 하한, 이보다 낮은 chunk는 버림 (기본 0.6) |
| `CHAT_TIMEOUT` | 답변 모델 시간 제한(초, 10 이상, 기본 15). 넘으면 예비 모델로 |
| `CHAT_MODEL_FALLBACK` | 기본 모델이 혼잡·시간 초과일 때 쓸 예비 모델 (기본 `google_genai:gemini-3.5-flash-lite`, 빈 값이면 사용 안 함) |

## 웹 화면

| 경로 | 화면 |
| --- | --- |
| `/` | 게시글 목록 (태그 필터, 10개씩 페이지) |
| `/posts/<id>` | 게시글 상세 (마크다운 본문, 댓글, AI 요약) |
| `/write` | 게시글 작성 ("AI로 점검": 중복 가능성, 추천 제목·태그) |
| 모든 화면 오른쪽 아래 | AI 도우미 챗봇 창 (사용한 도구와 실행 과정 표시, 화면을 옮겨도 대화 유지) |

![게시글 목록](docs/images/list.png)

## API 목록

| Method | Path | 하는 일 |
| --- | --- | --- |
| GET | `/api/posts?tag=&page=&size=` | 글 목록 |
| GET | `/api/posts/<id>` | 글 상세 (댓글 포함) |
| POST | `/api/posts` | 글 작성 |
| POST | `/api/posts/<id>/comments` | 댓글 작성 |
| POST | `/api/posts/<id>/summary` | 글·댓글 AI 요약 (글이 그대로면 저장된 요약) |
| POST | `/api/agent/run` | Agent 실행: 질문(`mode=ask`), 글쓰기 점검(`mode=check_draft`) |
| GET | `/api/agent/results/<request_id>` | 비동기로 실행한 Agent 결과 확인 |
| POST | `/api/rag/ask` | RAG만으로 질문에 답하기 |

요청·응답 형식: [board.md](docs/board.md), [agent.md](docs/agent.md), [rag.md](docs/rag.md)

## 데이터 구조

| 저장소 | 이름 | 내용 |
| --- | --- | --- |
| MongoDB | `posts` | `_id`(글 번호), `title`, `body`, `author`, `tags[]`, `comments[{author, body, created_at}]`, `created_at`, `source_url` |
| MongoDB | `counters`, `summaries` | 글 번호 발급, AI 요약 캐시 |
| Chroma | `board_chunks` | 검색용 조각. 메타데이터: `post_id`, `title`, `heading`, `kind`(body/comment), `tags`, `source_url`, `chunk_index` |
| Chroma | `board_posts` | 중복 탐지용, 글 하나에 벡터 하나. 메타데이터: `post_id`, `title` |

## RAG 구현 방식

```mermaid
flowchart LR
  P["글 · 댓글"] --> K["제목(헤딩) 단위로<br/>조각 나누기"] --> E["Gemini 임베딩<br/>768차원"] --> C[("Chroma")]
  Q["질문"] --> S["조각 10개 검색"]
  C --> S --> T["유사도 0.6 미만 버리기<br/>같은 글끼리 묶기"] --> R["상위 글 5개"] --> L["Gemini 답변<br/>+ 출처 번호"]
```

- 긴 조각(1000자 초과)은 문단·코드 블록 경계에서 다시 나누고, 조각마다 글 제목과 상위 제목을 붙입니다.
- 검색 평가(질문 12개, 2026-12-14): 정답이 있는 10개는 모두 상위 5개 안에서 찾았고, 게시판에 없는 주제 2개는 결과 없음으로 걸러서 12/12.
- 자세히: [docs/rag.md](docs/rag.md)

## MCP 도구

`board_mcp/server.py` (FastMCP, stdio). 응답은 `{ok: true, data}` 또는 `{ok: false, error: {code, message}}` (`INVALID_ARGUMENT` / `NOT_FOUND` / `UPSTREAM_ERROR` / `INTERNAL`). 자세한 명세는 [docs/mcp.md](docs/mcp.md).

| 도구 | 하는 일 |
| --- | --- |
| `search_posts(query?, tags?, date_from?, date_to?, limit=10)` | 제목·본문 키워드 + 태그 + 작성 기간으로 글 찾기 (최대 20개). 의미 검색은 `search_semantic` |
| `search_semantic(query, limit=5)` | 질문의 뜻과 비슷한 글 찾기 (RAG 검색 결과만, 최대 5개) |
| `get_post(post_id)` | 글 하나 (본문, 댓글) |
| `detect_duplicate(title, body)` | 작성 중인 글과 비슷한 글: 0.90 이상 "중복 가능성 높음", 0.78~0.90 "관련 글" |
| `suggest_tags(title, body)` | 기존 태그 목록에서 추천, 새 태그는 최대 1개 |
| `summarize_thread(post_id)` | 글과 댓글 요약 (글이 안 바뀌면 저장된 요약). 상세 페이지 "AI 요약" 버튼과 같은 로직 |

다른 MCP 클라이언트에 등록할 때: command `venv/Scripts/python.exe`(macOS/Linux `venv/bin/python`), args `-m board_mcp.server`, 작업 폴더는 프로젝트 폴더.

## Agent 처리 흐름

```mermaid
flowchart TD
  Q["질문"] --> K["요청 유형 분류<br/>(힌트로만 사용)"] --> D{"Gemini: 도구가 더 필요한가?"}
  D -->|"예"| G["안전장치 확인 → MCP 도구 실행"] --> D
  D -->|"아니요"| A["답변 + 출처 + 실패한 도구"]
```

- **요청 유형**: 게시판 질문 답변 / 중복 글 확인 / 글쓰기 보조 / 댓글 요약 / 기타
- **안전장치**: 최대 5단계, 같은 도구를 같은 입력으로 다시 부르면 차단, 같은 도구는 최대 2번. 도구가 실패해도 멈추지 않고 답변 끝에 실패한 도구와 이유를 표시합니다.
- **AI로 점검**은 순서를 코드로 고정했습니다: `detect_duplicate` → 관련 글 상위 2개 `get_post` → `suggest_tags` → Gemini가 종합
- 자세히: [docs/agent.md](docs/agent.md)

## 통합 시나리오 실행 결과 ("AI로 점검")

2026-12-16 실행. 추천 제목과 태그는 실행할 때마다 조금 달라집니다.

| | 과제 예시 질문 | 25번 글을 그대로 다시 올리는 경우 |
| --- | --- | --- |
| 입력 | "프로세스와 스레드 차이를 공부했는데 문맥 교환 비용이 아직 헷갈립니다. 이 질문을 게시판에 올려도 될까요?" | 25번 "메모이제이션: 피보나치 수열"의 제목과 본문 |
| 중복 가능성 | 관련 글 | 중복 가능성 높음 |
| 관련 글 (유사도) | 40번 Pintos (0.799) | 25번 (0.993), 26번 (0.859), 5번 (0.836) |
| 제안 | 새 글로 올리기 (주제가 다름) | 25번 글에 댓글로 남기기 (같은 내용) |
| 추천 제목 | 프로세스와 스레드 차이 및 문맥 교환 비용 질문 | 원래 제목 그대로 |
| 추천 태그 | thread, OS, synchronization | DP, fibonacci, recursion, dictionary, big-o |
| 사용한 도구 | `detect_duplicate`, `get_post`, `suggest_tags` | `detect_duplicate`, `get_post` ×2, `suggest_tags` |
| 걸린 시간 | 35.5초 | 36.8초 |

## 테스트 질문 5개와 결과

2026-12-16에 챗봇 창에서 실제로 실행한 결과입니다.

| 질문 | 요청 유형 | 사용한 도구 | 답변 요약 | 시간 |
| --- | --- | --- | --- | --- |
| 스택 카나리는 어떤 공격을 막아? | 게시판 질문 답변 | `search_semantic` | 스택 버퍼 오버플로우. 카나리 값이 바뀐 것을 감지해 강제 종료 [36] | 22.1초 |
| 9월에 쓴 malloc 태그 글 찾아줘 | 게시판 질문 답변 | `search_posts` | 4개: [33][35][37][38] | 21.0초 |
| 메모이제이션으로 피보나치 수열을 빠르게 구하는 방법을 글로 쓰려는데 이미 비슷한 글이 있어? | 중복 글 확인 | `detect_duplicate` | 있음. 25번이 가장 비슷하고 5번, 26번도 관련 | 22.4초 |
| 이 글 제목이랑 태그 추천해줘: calloc은 malloc과 달리… | 글쓰기 보조 | `suggest_tags` | 제목 3개, 태그 malloc, memory | 38.9초 |
| 35번 글 댓글 요약해줘 | 댓글 요약 | `summarize_thread` | 같은 주소가 나오는 이유를 묻는 질문과 tcache/fastbin 답변 [35] | 17.3초 |

- 사용 모델: 기본 모델 `gemini-3.8-flash`가 혼잡해서 다섯 번 모두 예비 모델 `gemini-3.5-flash-lite`가 답했습니다. 시간에는 기본 모델을 기다린 시간(최대 15초)이 들어 있습니다.
- 첫 질문은 처음에 예비 모델까지 503(혼잡)으로 실패해서 다시 실행한 결과입니다.

## 구현하며 배운 점

> (초안: 본인 말로 수정)

- **검색이 답변의 질을 정한다.** 관련 글을 못 찾으면 LLM이 좋아도 제대로 답할 수 없다. 그래서 검색만 따로 평가하고, 그 결과로 유사도 기준을 0.55에서 0.6으로 올렸다.
- **기준값은 재 보고 정해야 한다.** 중복 기준을 처음엔 0.85로 잡았는데, 실제로 재 보니 서로 다른 글 28쌍이 0.85를 넘었다. 다시 쓴 초안은 0.91 이상이어서 0.90으로 바꿨다.
- **LLM이 모르는 건 알려줘야 한다.** "9월에 쓴 글"을 물었더니 올해가 몇 년인지 몰라 2023·2024년을 검색했다. 프롬프트에 오늘 날짜를 넣어 해결했다.
- **Agent는 멈추는 조건과 실패 처리가 중요하다.** 반복 차단, 단계 제한, 예비 모델이 있어야 일부가 고장 나도 답이 나온다.
- **MCP로 나누면 같은 도구를 여러 곳에서 쓸 수 있다.** 챗봇과 글쓰기 점검이 같은 도구를 쓰고, 다른 MCP 클라이언트도 연결할 수 있다.

## 한계점과 개선 아이디어

> (초안: 본인 말로 수정)

| 한계점 | 개선 아이디어 |
| --- | --- |
| Gemini 무료 키가 혼잡하면 답변에 15~40초 걸리고 가끔 실패한다 | 검색을 먼저 하고 찾은 글부터 보여주기 (검색은 약 1초) |
| 출처 번호는 확인하지만 답변 내용이 글과 맞는지는 확인하지 않는다 | 답변을 인용한 원문과 대조하는 검증 단계 |
| 챗봇이 앞의 대화를 이어받지 못한다 | 최근 대화를 함께 넘기기 |
| 검색 평가가 이미 12/12라 개선을 측정하기 어렵다 | 더 어려운 평가 질문을 만든 뒤 하이브리드 검색·재정렬 비교 |
| 태그 추천에도 LLM을 부른다 | 비슷한 글들의 태그로 투표(kNN) |
| 게시글 조각이 외부 API(Gemini)로 나간다 | 민감한 글이라면 로컬 임베딩·로컬 LLM |
| Chroma 로컬 저장소를 여러 프로세스가 동시에 쓰는 걸 지원하지 않는다 | Chroma 서버 모드나 다른 벡터 DB |
| 글 수정·삭제 기능이 없다 | API와 화면 추가, 벡터 인덱스도 함께 갱신 |

## 자주 쓰는 명령

```bash
python -m seed.seed              # seed 글 48개 다시 넣기 + 벡터 인덱스 재생성 (--no-index로 인덱싱 생략)
python -m rag.reindex            # 벡터 인덱스 전체 다시 만들기
python -m rag.reindex --pending  # 저장 때 인덱싱에 실패한 글만 다시
python -m rag.reindex --posts    # 중복 탐지용 글 단위 벡터만 다시
python -m eval.run_eval          # RAG 검색 평가 (--threshold 0.6 으로 비교)
python -m board_mcp.server       # MCP 서버 (stdio, 보통은 MCP 클라이언트가 띄움)
python -m board_mcp.demo_client  # MCP 도구 시연: 도구마다 정상 1번 + 오류 1번 (logs/mcp.jsonl에 호출 로그)
python -m agent.demo             # Agent 시연: 유형별 질문, 글쓰기 점검, 반복 방지, 실패 처리 (logs/agent.jsonl에 실행 로그)
```

## 문서

기능마다 개요 / 명세(현재 상태) / 결정과 이유 / 변경 이력을 한 문서에 정리합니다.

| 문서 | 내용 |
| --- | --- |
| [docs/board.md](docs/board.md) | 게시판: 화면, API, 데이터 구조, seed, 마크다운·페이지네이션 결정 |
| [docs/rag.md](docs/rag.md) | RAG: API, 검색 파라미터, 청킹, 인덱스 동기화, 평가, 결정 R1~R11 |
| [docs/mcp.md](docs/mcp.md) | MCP: 도구 6개 명세, 오류 코드, 호출 로그, 중복 탐지 임계값 실측, 결정 M1~M9 |
| [docs/agent.md](docs/agent.md) | Agent: API, 요청 유형, 안전장치, 글쓰기 점검, 실행 로그, 시연 결과, 결정 A1~A9 |

## 진행 상태

- [x] 게시판 API와 화면, seed 데이터
- [x] Gemini 연결, RAG (검색 평가, 임계값 0.6 확정)
- [x] MCP tool 6개 (FastMCP stdio 서버, 시연 스크립트)
- [x] AI 요약 (상세 페이지)
- [x] Agent (도구 선택 루프, AI 도우미 챗봇 창)
- [x] "AI로 점검" (중복 탐지·추천 제목·추천 태그)
- [ ] 평가 질문 12개 직접 검토
