# AI 게시판 도우미

게시판 데이터를 활용해 RAG, MCP, Agent를 학습하고 구현하는 개인 프로젝트입니다.

## 사용 기술

- Backend: Flask
- Frontend: HTML + CSS + JavaScript (fetch 기반 AJAX)
- Database: MongoDB
- LLM API: OpenAI (임베딩 `text-embedding-3-small`)
- Vector Store: Chroma (로컬 폴더 `chroma_data/`)
- MCP: `mcp` Python SDK 2.x (stdio)

## 구현 목표

- 게시글 목록, 상세 조회, 작성 및 댓글 작성
- 게시글과 댓글을 검색하고 출처를 제시하는 RAG 질의응답
- 게시판 기능을 노출하는 MCP tool
- 도구를 선택하고 실행하는 Agent
- 작성 중인 글의 중복 가능성, 추천 제목, 추천 태그를 제안하는 AI 점검

## 실행 방법

MongoDB가 로컬에서 실행 중이어야 하고, 프로젝트 폴더의 `.env`에 `OPENAI_API_KEY=...`가 있어야 합니다.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python seed.py      # 시드 게시글 넣기 (다시 넣으려면 --reset)
.venv/bin/python index.py     # 게시글·댓글을 임베딩해서 Chroma에 색인
.venv/bin/python app.py       # http://localhost:5000
```

글이나 댓글이 추가되면 `index.py`를 다시 실행해야 검색에 반영됩니다. 바뀐 부분만 임베딩합니다.

### 환경 변수

| 이름 | 기본값 | 설명 |
| --- | --- | --- |
| `MONGO_URI` | `mongodb://localhost:27017` | MongoDB 접속 주소 |
| `MONGO_DB` | `ai_board_assistant` | 사용할 데이터베이스 이름 |
| `PORT` | `5000` | `python app.py`로 실행할 때의 포트 |

## 화면

| 경로 | 화면 |
| --- | --- |
| `/` | 게시글 목록 |
| `/posts/<id>` | 게시글 상세, 댓글, AI 요약 버튼 |
| `/write` | 게시글 작성, AI로 점검 버튼 |
| `/assistant` | AI 도우미 |

## API

| Method | Path | 역할 | 상태 |
| --- | --- | --- | --- |
| GET | `/api/posts` | 게시글 목록 조회 (최신순, 본문 제외) | 구현 |
| GET | `/api/posts/<id>` | 게시글 상세 조회 | 구현 |
| POST | `/api/posts` | 게시글 작성 (`title`, `body`, `author`, `tags`) | 구현 |
| POST | `/api/posts/<id>/comments` | 댓글 작성 (`author`, `body`) | 구현 |
| POST | `/api/rag/ask` | 게시판 데이터 기반 질문 답변 (`question`) | 구현 |
| POST | `/api/agent/run` | 게시글 초안을 받아 Agent가 점검 (`request`) | 구현 |

오류는 `{"error": "메시지"}` 형식으로 응답합니다. 시간은 오프셋 없는 KST 문자열(`2026-08-05T09:30:00`)로 주고받고, DB에는 UTC로 저장합니다.

## 구조

```
app.py        Flask 앱과 화면 라우트
api.py        게시판 JSON API
db.py         MongoDB 연결, 직렬화
seed.py       seed/posts.json을 DB에 넣는 스크립트
index.py      MongoDB의 게시글·댓글을 Chroma에 색인하는 스크립트
rag.py        검색(search)과 RAG 질의응답(ask)
mcp_server.py 게시판 기능을 MCP tool로 제공하는 서버
agent.py      MCP tool을 쓰는 Agent 반복문
seed/         시드 게시글 (블로그 TIL 포스팅 기반 Q&A)
templates/    화면 HTML
static/       CSS, JavaScript
tests/        API 테스트
```

## 테스트

로컬 MongoDB의 `ai_board_assistant_test` 데이터베이스를 만들어 쓰고, 끝나면 지웁니다.

```bash
.venv/bin/python -m pytest
```

## 진행 상태

| 순서 | 목표 | 상태 |
| --- | --- | --- |
| 1 | 게시판 웹앱 기본 구현 | 완료 |
| 2 | LLM API 연결과 RAG 준비 | 완료 |
| 3 | RAG 질의응답 구현 | 완료 |
| 4 | MCP tool 구현 | 완료 |
| 5 | Agent와 통합 시나리오 구현 | 완료 |

게시글 상세의 AI 요약 버튼은 아직 자리만 잡혀 있습니다.

## AI 기능의 구성

```
AI 도우미 화면 ─ POST /api/rag/ask ─ rag.ask ─ rag.search ─ Chroma
                                              └ OpenAI (답변 생성 1회)

글쓰기 화면 ─ POST /api/agent/run ─ agent.run ─ OpenAI (어떤 tool을 부를지 결정, 반복)
                                              └ MCP 클라이언트 ─ stdio ─ mcp_server.py
                                                                          ├ search_posts    (rag.search)
                                                                          ├ get_post        (MongoDB)
                                                                          └ recommend_tags  (rag.search + MongoDB)
```

MCP 서버는 요청마다 자식 프로세스로 띄웁니다. 서버만 따로 확인하려면 `.venv/bin/mcp dev mcp_server.py`(Node.js 필요)를 쓰고, Agent만 화면 없이 실행하려면 `.venv/bin/python agent.py "초안 내용"`을 씁니다.
