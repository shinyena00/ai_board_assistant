# AI 게시판 도우미

게시판 데이터를 활용해 RAG, MCP, Agent를 학습하고 구현하는 개인 프로젝트입니다.

## 사용 기술

- Backend: Flask (JSON API)
- Frontend: HTML + CSS + JavaScript (`fetch`로 API 호출)
- Database: MongoDB
- LLM API: Gemini API (LangChain `init_chat_model`로 호출)
- 벡터 검색: Chroma (로컬 `chroma_db/`), 임베딩은 Gemini `gemini-embedding-001`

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
| `RAG_SCORE_THRESHOLD` | 검색 점수(코사인 유사도) 하한, 이보다 낮은 chunk는 버림 (기본 0.55) |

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
| POST | `/api/rag/ask` | 게시판 데이터 기반 질문 답변 (`question`) → `{answer, sources}` |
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

## RAG 구조

결정 이유와 고려한 다른 방식은 [docs/decisions.md](docs/decisions.md)에 정리했습니다.

```
질문 → Gemini 임베딩 → Chroma에서 chunk 10개 검색 → 점수 0.55 미만 버림
     → 같은 글 chunk 묶어서 상위 글 5개 → Gemini가 그 글만 근거로 답변 ([36]처럼 인용)
     → 답변이 인용한 글만 sources로 반환
```

- 청킹 (`rag/chunking.py`): 본문을 마크다운 헤딩 기준으로 나누고, 1000자보다 긴 섹션은 문단/코드 블록 경계에서 다시 자릅니다. 헤딩만 있는 섹션은 따로 chunk를 만들지 않고 아래 chunk의 제목 경로로 붙입니다. 모든 chunk 앞에 `글 제목 > 상위 헤딩 > 헤딩`과 태그를 붙이고, 글 하나의 댓글 전체는 chunk 하나로 묶습니다.
- 인덱스 동기화 (`rag/store.py`): seed 때 전체를 만들고, 글/댓글을 저장하면 그 글의 chunk만 지우고 다시 만듭니다. 저장 때 임베딩이 실패하면 글 저장은 성공시키고 `rag_pending` 표시를 남깁니다.
- 무료 구간은 임베딩이 분당 100건으로 제한돼서, 전체 재색인은 90개씩 1분 간격으로 진행합니다.

```bash
python -m rag.reindex            # 벡터 인덱스 전체 다시 만들기 (청킹 변경, 인덱스가 어긋났을 때)
python -m rag.reindex --pending  # 저장 때 인덱싱에 실패한 글만 다시
python -m eval.run_eval          # 검색 평가 (eval/questions.json의 질문과 정답 글 번호로 채점)
python -m eval.run_eval --threshold 0.6   # 임계값을 바꿔서 비교
```

### 검색 평가

`eval/questions.json`에 질문과 정답 글 번호를 적어두고, 검색만 돌려서 채점합니다 (답변 생성 없음).

- Hit@5: 정답 글이 상위 5개 안에 들어온 질문 비율
- MRR: 정답 글이 처음 나온 순위의 역수 평균 (1등 1, 2등 0.5, ...)
- 정답이 없는 질문(게시판에 없는 주제)은 아무 글도 나오지 않아야 맞음

청킹 방식이나 임계값을 바꾸기 전후에 돌려서 숫자로 비교합니다.

## 진행 상태

- [x] 게시판 API와 화면, seed 데이터
- [x] Gemini 연결, RAG (검색 평가 포함)
- [ ] MCP tool
- [ ] Agent와 "AI로 점검" 통합 시나리오

