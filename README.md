# AI 게시판 도우미

게시판 데이터를 활용해 RAG, MCP, Agent를 학습하고 구현하는 개인 프로젝트입니다.

## 사용 기술

- Backend: Flask (JSON API)
- Frontend: HTML + CSS + JavaScript (`fetch`로 API 호출)
- Database: MongoDB
- LLM API: Gemini API (LangChain `init_chat_model`로 호출)
- 벡터 검색: 구현 예정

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
python -m seed.seed            # MongoDB에 seed 게시글 48개 넣기 (기존 posts는 지움)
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

## 화면

| 경로 | 화면 | 기능 |
| --- | --- | --- |
| `/` | 게시글 목록 | 제목, 작성자, 태그, 작성일, 페이지당 10개. 태그를 누르면 해당 태그 글만 보기 |
| `/posts/<id>` | 게시글 상세 | 본문, 댓글 목록/작성, AI 요약 버튼 |
| `/write` | 게시글 작성 | 제목, 본문, 태그 입력 후 저장, "AI로 점검" 버튼 |
| `/assistant` | AI 도우미 | 질문 입력, 답변, 참고 게시글 |

## API

| Method | Path | 역할 |
| --- | --- | --- |
| GET | `/api/posts` | 게시글 목록, 최신순 (`?tag=` 필터, `?page=`·`?size=` 페이지네이션, 기본 10개) → `{posts, total, page, size, pages}` |
| GET | `/api/posts/<id>` | 게시글 상세 (본문, 댓글) |
| POST | `/api/posts` | 게시글 작성 (`title`, `body`, `author`, `tags`) |
| POST | `/api/posts/<id>/comments` | 댓글 작성 (`author`, `body`) |
| POST | `/api/rag/ask` | 게시판 데이터 기반 질문 답변 (구현 예정) |
| POST | `/api/agent/run` | 자연어 요청을 받아 Agent 실행 (구현 예정) |

## 데이터 구조

MongoDB `posts` 컬렉션 문서 하나가 게시글 하나이며, 댓글은 글 안에 배열로 저장합니다.

```json
{
  "_id": 36,
  "title": "[C] malloc은 왜 같은 청크를 재사용했을까?",
  "body": "...",
  "author": "jihyun",
  "tags": ["C", "memory", "malloc"],
  "comments": [{"author": "yjs", "body": "...", "created_at": "2026-09-18T10:00:00"}],
  "created_at": "2026-09-18T...",
  "source_url": "https://ryongcoding.tistory.com/49"
}
```

### Seed 데이터

직접 쓴 공부 블로그(ryongcoding.tistory.com)의 공개 글 중 회고/WIL을 제외한 48개를 사용했습니다. 알고리즘, C 메모리, Pintos, Mini GPT(LLM) 글이 섞여 있습니다. 댓글 기능 시연을 위해 일부 글에 팀원 질문 형태의 예시 댓글 24개를 넣었습니다. 재귀 피보나치 / 메모이제이션 피보나치, malloc과 free / malloc 청크 재사용처럼 주제가 겹치는 글이 있어 중복 탐지 시연에 씁니다.

## 진행 상태

- [x] 게시판 API와 화면, seed 데이터
- [ ] Gemini 연결, RAG
- [ ] MCP tool
- [ ] Agent와 "AI로 점검" 통합 시나리오

