# AI 게시판 도우미

게시판 데이터를 활용해 RAG, MCP, Agent를 학습하고 구현하는 개인 프로젝트입니다.

## 사용 기술

- Backend: Flask (JSON API)
- Frontend: HTML + CSS + JavaScript (`fetch`로 API 호출)
- Database: MongoDB
- LLM API: Gemini API (LangChain `init_chat_model`로 호출)
- 벡터 검색: Chroma (로컬 `chroma_db/`), 임베딩은 Gemini `gemini-embedding-001`
- MCP: 공식 `mcp` 파이썬 SDK의 FastMCP (stdio 서버)
- Agent: 직접 작성한 도구 선택 루프 (`bind_tools`), 도구 호출은 `langchain-mcp-adapters`

## 구현 목표

- 게시글 목록, 상세 조회, 작성 및 댓글 작성
- 게시글과 댓글을 검색하고 출처를 제시하는 RAG 질의응답
- 게시판 기능을 노출하는 MCP tool
- 도구를 선택하고 실행하는 Agent
- 작성 중인 글의 중복 가능성, 추천 제목, 추천 태그를 제안하는 AI 점검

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

## 화면

| 경로 | 화면 |
| --- | --- |
| `/` | 게시글 목록 (태그 필터, 10개씩 페이지) |
| `/posts/<id>` | 게시글 상세 (마크다운 본문, 댓글, AI 요약) |
| `/write` | 게시글 작성 ("AI로 점검": 중복 가능성, 추천 제목·태그) |
| 모든 화면 오른쪽 아래 | AI 도우미 챗봇 창 (Agent가 도구를 골라 답변, 사용한 도구와 실행 과정 표시) |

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
- [x] Gemini 연결, RAG (검색 평가 포함)
- [ ] RAG 임계값 확정, 평가 질문 검토
- [x] MCP tool 6개 (FastMCP stdio 서버, 시연 스크립트)
- [x] AI 요약 (상세 페이지)
- [x] Agent (도구 선택 루프, AI 도우미 챗봇 창)
- [x] "AI로 점검" (중복 탐지·추천 제목·추천 태그)
