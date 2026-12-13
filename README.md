# 경험이음 · 개인 경험 기반 자소서 도우미

개인 프로젝트·경력·학습 경험을 기록하고, 기업정보와 지원 문항에 맞는 근거를 검색하는 게시판입니다.

기존 학습 Q&A는 백업 후 삭제하고 개인 경험·프로필 기록 38개로 교체했습니다. 경험별 출처·확인 사항, pgvector 검색 및 자소서 화면 코드를 추가했습니다. 실제 검색은 별도의 embedding 인덱싱이 필요합니다. MCP·Agent는 아직 학습 과제로 남아 있습니다.

2026-12-13 실제 DB 전환 확인: 기존 게시글 32개·댓글 33개를 삭제하고 게시글·검토 메모·근거 메타데이터 각각 38개로 교체했습니다. 전환 직후 검색 chunk는 0개입니다. 복구용 백업은 `.local/backups/`에 보관합니다.

## 사용 기술

- Backend: Python 3.12+, FastAPI, SQLAlchemy, psycopg, Pydantic
- Frontend: React, React Router, Vite, CSS
- Database: PostgreSQL (DB 이름 `ai_board`, 기본 포트 `5432`)
- AI: Gemini API (Google AI Studio 키, OpenAI SDK 호환 클라이언트)
- Vector Store: PostgreSQL pgvector (`post_chunks`), Day 2 문서 확인용 JSON 별도 지원
- 검증: pytest API 테스트, Vite production build

Node.js는 22.12 이상 또는 24 LTS를 권장합니다. 아래 명령은 Windows PowerShell에서 실행합니다.

## 실행 방법

### 1. PostgreSQL 준비

설치한 PostgreSQL 서버를 실행하고 `ai_board` 데이터베이스가 있는지 확인하세요. 이미 만들었다면 다시 만들지 않습니다. 없다면 pgAdmin Query Tool 등에서 다음 SQL을 한 번 실행합니다.

```sql
CREATE DATABASE ai_board;
```

### 2. 백엔드 설정

저장소 루트에서:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.lock.txt
Copy-Item backend/.env.example backend/.env
```

이미 `.venv`와 `backend/.env`가 있다면 다시 만들거나 덮어쓰지 마세요. `backend/.env`를 열어 PostgreSQL 설치 시 지정한 사용자와 비밀번호를 입력합니다.

`requirements.lock.txt`는 검증한 개발·테스트 의존성 버전을 고정합니다. 의존성을 업데이트할 때는 `requirements-dev.txt`로 설치한 뒤 lock 파일을 갱신하세요.

```dotenv
DB_HOST=127.0.0.1
DB_PORT=5432
DB_NAME=ai_board
DB_USER=postgres
DB_PASSWORD=설치할_때_정한_비밀번호
CORS_ORIGINS=["http://localhost:5173","http://127.0.0.1:5173"]
```

실제 `.env`는 Git에서 제외합니다. 비밀번호의 `#`나 공백이 해석되지 않도록 필요하면 값을 따옴표로 감싸세요. 연결 URL은 코드에서 구성하므로 비밀번호를 URL 인코딩할 필요는 없습니다.

### 3. Seed 데이터와 API 실행

```powershell
cd backend
..\.venv\Scripts\python.exe -m app.seed
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- API 문서: <http://127.0.0.1:8000/docs>
- DB 연결 확인: <http://127.0.0.1:8000/api/health>
- seed는 **개인 경험·프로필 게시글 38개와 각 글의 검토 메모 1개**를 추가합니다. 재실행해도 중복 생성하지 않으며 기존 글을 삭제하지 않습니다.
- 시선이음·내비게이터·정글장터·Mini DBMS·Pintos·우리집관리사 등 실제 자료에 기반한 경험과 학력·경력·자격 기록을 포함합니다. 개인 기여와 팀 자료, 확인이 필요한 성과를 구분합니다.
- Day 1에서는 서버 시작/seed 시 없는 테이블을 만듭니다. 기존 테이블 구조를 변경하지는 않습니다. 이후 모델 변경 시 Alembic migration을 도입하세요.

### 4. 프론트엔드 실행

새 터미널을 열고 저장소 루트에서:

```powershell
cd frontend
npm ci
npm run dev
```

<http://127.0.0.1:5173>에 접속합니다. Vite가 `/api` 요청을 백엔드 `127.0.0.1:8000`으로 전달합니다. 프론트만 실행하면 실제 데이터 조회·저장은 동작하지 않습니다.

## 화면과 완료 범위

| 화면 | 주소 | 기능 |
|---|---|---|
| 게시판 | `/` | 제목·본문 검색, 최신순 목록, 작성자·태그·작성일·댓글 수, 페이지 이동 |
| 게시글 상세 | `/posts/:id` | 본문·댓글 조회, 댓글 등록 |
| 게시글 작성 | `/posts/new` | 제목·본문·작성자·쉼표로 구분한 태그 입력 및 저장 |
| AI 도우미 | `/assistant` | 기업정보·직무·문항 입력, 경험 검색·자소서 초안·근거 표시 |

AI 점검과 AI 요약 버튼은 비활성화 상태입니다. 현재 목록 검색은 키워드 검색이며 embedding/RAG가 아닙니다. 로그인과 회원가입은 구현 범위에 포함하지 않습니다.

제목 200자, 작성자 50자, 본문·댓글 20,000자, 태그 최대 10개·각 30자까지 입력할 수 있습니다. 공백만 있는 필수값은 거절하고 태그 양끝 공백과 중복은 제거합니다. 저장 실패 시 작성 중인 입력을 유지합니다. 날짜는 시간대 정보와 함께 저장하고 화면에서는 한국 시간으로 표시합니다.

## API

| Method | Path | 역할 |
|---|---|---|
| GET | `/api/health` | DB 연결 확인 |
| GET | `/api/stats` | 전체 게시글·댓글 수 |
| GET | `/api/posts?q=&page=1&page_size=9` | 목록·검색·페이지 조회 |
| GET | `/api/posts/{id}` | 본문·댓글 상세 조회 |
| POST | `/api/posts` | 게시글 저장 |
| POST | `/api/posts/{id}/comments` | 댓글 저장 |
| POST | `/api/ai/chat` | 이전 대화를 포함한 일반 Gemini 대화 |

목록 응답은 `{items, total, page, page_size}`입니다. `page_size`는 최대 50입니다. 검색은 제목과 본문을 대상으로 하며 `%`, `_`는 와일드카드가 아닌 문자로 검색합니다.

게시글 작성 요청 예시:

```json
{
  "title": "스레드 전환 비용이 궁금합니다",
  "body": "프로세스 전환과 어떤 차이가 있나요?",
  "author": "정글러",
  "tags": ["운영체제", "스레드"]
}
```

댓글 요청은 `{"author": "동료", "body": "댓글 내용"}`입니다. 생성 성공은 201, 없는 글은 404, 잘못된 입력은 422, 실행 중 DB 오류는 503을 반환합니다.

## 데이터 구조와 코드

```text
backend/
  app/
    config.py       # 환경 변수
    database.py     # PostgreSQL 연결, 요청별 세션
    models.py       # posts, comments
    schemas.py      # 요청 검증, 응답 모델
    services.py     # 게시판 로직; MCP에서도 재사용할 지점
    main.py         # FastAPI 경로, 오류 처리, CORS
    seed.py         # 개인 경험·프로필 38개와 검토 메모; 재실행 가능
    migrate_career.py # 백업·기존 데이터 교체·복구
    ai/             # 직접 구현할 RAG, MCP, Agent TODO
  tests/            # 게시판 API 검증
frontend/
  src/
    App.jsx         # 목록, 상세, 작성, 도우미 화면 경로
    Assistant.jsx   # 일반 AI 채팅 화면
    api.js          # API 요청과 오류 메시지
    styles.css      # PC·모바일 스타일
TODO.md             # 학습 과제 4개와 완료 기준
```

- `posts`: id, title, body, author, tags(JSONB 문자열 배열), created_at, seed_key
- `comments`: id, post_id(FK), author, body, created_at
- `seed_key`는 seed 중복 생성을 막는 내부 필드로 사용자 API 응답에 노출하지 않습니다.
- 별도의 태그 테이블과 벡터 테이블은 아직 없습니다.

## 검증 방법

백엔드 API 테스트:

```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest -q
```

기본 테스트는 격리된 메모리 SQLite를 사용하며 실제 `ai_board` DB에 연결하지 않습니다. 글 생성→조회→댓글, 검색·페이지 이동, 잘못된 입력, 없는 게시글, seed 재실행을 확인합니다. 앱 실행 시 DB는 항상 PostgreSQL입니다.

실제 PostgreSQL에서도 같은 테스트를 실행할 수 있습니다. `TEST_DATABASE_URL`은 **테이블이 없는 전용 테스트 DB**로만 지정하세요. 테스트는 테이블을 만들고 끝나면 제거합니다. 테이블이 이미 있으면 시작을 거절합니다. `ai_board` 주소는 사용하지 마세요.

프론트 빌드:

```powershell
cd frontend
npm run build
```

구현 시 검증 결과:

- API 테스트 6개 통과. 메모리 SQLite와 별도의 PostgreSQL 19 테스트 DB에서 확인했습니다.
- seed 첫 실행 32개 추가, 재실행 0개 추가를 확인했습니다.
- 프론트 production build 성공.
- Chrome에서 목록·검색·페이지 이동·글 작성·댓글 저장·새로고침 유지·없는 글 처리와 모바일 390px 화면을 확인했습니다.
- 검증은 전용 DB에서 수행했습니다. 실제 `ai_board`에는 `.env` 설정 후 seed 명령을 실행해야 합니다.

수동 확인 순서:

1. seed 실행 후 목록과 페이지 이동, 검색 결과를 확인합니다.
2. 새 글을 작성하고 상세 화면에서 제목·본문·작성자·태그를 확인합니다.
3. 댓글을 추가하고 새로고침 후 유지되는지 확인합니다.
4. 존재하지 않는 게시글과 검색 결과가 없는 경우를 확인합니다.
5. 모바일 너비에서 작성 폼과 목록이 화면 밖으로 넘치지 않는지 확인합니다.

## 이후 학습과 발표 기록

### Day 2 실행 순서

웹에서 대화하려면 백엔드와 프론트엔드를 실행하고 <http://127.0.0.1:5173/assistant>에 접속하세요. 백엔드의 `backend/.env`에 Gemini 키가 설정되어 있어야 합니다. 이전에 서버를 켜뒀다면 코드 반영 후 재시작하거나 `--reload`의 재시작 완료를 확인하세요.

웹은 `지원 정보·질문 → POST /api/ai/chat → pgvector 경험 검색 → 근거 기반 답변/초안` 흐름입니다. 먼저 `python -m app.ai.vector_store`로 개인 경험 embedding을 생성해야 합니다. 현재 인덱스가 없으면 근거 부족을 안내합니다. 대화는 새로고침하거나 화면을 떠나면 초기화됩니다. 질문은 4,000자, 기업정보는 10,000자, 직무는 200자까지 입력할 수 있습니다. AI 점검과 AI 요약 버튼은 아직 다음 단계 기능입니다.

요청 예시:

```json
{
  "question": "동시성 문제를 해결한 경험을 찾아줘",
  "purpose": "qa",
  "history": []
}
```

응답은 `{answer, model, mode: "rag", references, insufficient_evidence, follow_up_questions}`입니다. 자소서는 `purpose: "draft"`, `company_info`, `job_role`과 함께 문항을 전달합니다. 잘못된 형식은 422, AI 호출 실패는 503으로 안내합니다.

아래 명령은 `backend`에서 실행합니다. 가상환경이 없다면 먼저 위의 설치 과정을 진행하세요.

1. **문서 변환 먼저 확인 (API 키·DB 접속 불필요)**

```powershell
..\.venv\Scripts\python.exe -m app.ai.index_posts --seed
```

게시글·댓글을 합쳐 chunk로 나누고 저장소 루트의 `.local/day2-documents.json`에 저장합니다. `--seed`의 게시글 ID는 예제용으로 실제 DB ID와 다를 수 있습니다. 이 파일은 Git에서 제외됩니다.

```powershell
# 실제 PostgreSQL 데이터를 읽으려면 --seed 생략
..\.venv\Scripts\python.exe -m app.ai.index_posts
# 분할 크기와 overlap 비교
..\.venv\Scripts\python.exe -m app.ai.index_posts --seed --chunk-size 500 --overlap 100
```

분할 크기는 본문·댓글 문자열의 문자 수 기준입니다. 제목·태그 헤더는 각 chunk에 추가하므로 최종 `text`는 해당 크기보다 길 수 있습니다. 토큰 기준 분할이나 문단 경계 처리는 아직 구현하지 않았습니다.

2. **기존 `backend/.env`에 AI 설정 추가** — DB 비밀번호를 덮어쓰지 마세요.

```dotenv
GEMINI_API_KEY=Google_AI_Studio에서_발급한_API_키
GEMINI_MODEL=gemini-3.5-flash-lite
EMBEDDING_MODEL=gemini-embedding-2
AI_TIMEOUT_SECONDS=30
```

Google AI Studio에서 발급한 키를 사용합니다. OpenAI SDK를 클라이언트로 재사용하지만 `base_url`을 Google의 호환 API로 고정하여 텍스트 생성과 embedding을 모두 Google 서버에 요청합니다. 생성은 Chat Completions 호환 API를 사용합니다. [Google 호환 API 문서](https://ai.google.dev/gemini-api/docs/openai), [무료 티어 요금표](https://ai.google.dev/gemini-api/docs/pricing)를 참고하세요. 무료 사용 가능 여부와 할당량은 해당 프로젝트의 AI Studio에서 확인하세요. 기존 `OPENAI_API_KEY`, `OPENAI_MODEL` 대신 `GEMINI_API_KEY`, `GEMINI_MODEL`을 사용하세요.

3. **단순 LLM 호출과 embedding 한 개 확인 (외부 API 사용)**

```powershell
..\.venv\Scripts\python.exe -m app.ai.llm
..\.venv\Scripts\python.exe -m app.ai.llm --question "문맥 교환이 뭐야?"
..\.venv\Scripts\python.exe -m app.ai.llm --embed
```

LLM 답변은 아직 게시판 검색을 거치지 않습니다. API 호출에는 사용 요금이 발생할 수 있습니다. 키·모델 누락, 인증·연결·시간 초과 오류는 안전한 메시지로 표시합니다.

4. **게시글 한 개의 chunk를 embedding하여 저장**

```powershell
..\.venv\Scripts\python.exe -m app.ai.index_posts --limit 1 --embed
```

결과는 `.local/day2-index.json`에 문서·출처·embedding 모델·벡터와 함께 저장됩니다. 전체 게시글을 처리하려면 `--limit 1`을 생략합니다. 재실행하면 해당 snapshot을 교체하며, `--embed` 실행은 매번 embedding을 새로 생성합니다. 벡터 DB 저장·top-k 검색·출처가 있는 답변·변경 글 자동 재인덱싱은 Day 3 이후 과제입니다.

Gemini 호환 API의 `index` 필드에 의존하지 않고 입력 문자열 한 개당 벡터 한 개를 생성합니다. 이는 Embedding 2에서 여러 입력이 하나의 벡터로 합쳐지는 것을 방지합니다. chunk 수만큼 API를 호출하므로 처음에는 `--limit 1`로 확인하세요. 대량 처리와 호출 한도에 맞춘 재시도는 이후 개선할 항목입니다.

관련 코드:

- `app/ai/llm.py`: 단순 텍스트 생성, embedding 생성, API 오류 처리
- `app/ai/rag.py`: 문서 구성과 chunk 분할
- `app/ai/index_posts.py`: 데이터 조회 → 문서 변환 → 선택적 embedding → 로컬 JSON 저장
- `tests/test_day2.py`: 분할 누락·출처·응답 순서·오류 처리 테스트 (외부 API 호출 없음)
- `tests/test_chat.py`: 채팅 API의 대화 기록 전달, 입력 검증, AI 실패 응답 테스트 (외부 API 호출 없음)

### 남은 학습 과제

[TODO.md](TODO.md)의 네 과제를 진행하며 아래 항목을 추가하세요.

- RAG 문서 구조, chunk 기준, embedding·검색 방식, 출처 및 근거 부족 처리
- MCP tool 목록, 입력 검증, 오류 응답, 호출 예시
- Agent 요청 분류, 도구 실행 루프, 종료 조건, 실행 로그
- 작성 초안 → AI 점검 → 제안 확인 → 게시글 저장 통합 시나리오
- 테스트 질문 5개와 실제 실행 결과
- 배운 점, 한계점과 개선 아이디어

