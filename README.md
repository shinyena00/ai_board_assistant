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
| `RAG_SCORE_THRESHOLD` | 검색 점수(코사인 유사도) 하한, 이보다 낮은 chunk는 버림 (기본 0.55, 평가상 0.6 권장) |
| `CHAT_TIMEOUT` | 답변 모델 시간 제한(초, 10 이상, 기본 60). 넘으면 예비 모델로 |
| `CHAT_MODEL_FALLBACK` | 기본 모델이 혼잡·시간 초과일 때 쓸 예비 모델 (예: `google_genai:gemini-3.5-flash-lite`, 비우면 사용 안 함) |

## 화면

| 경로 | 화면 |
| --- | --- |
| `/` | 게시글 목록 (태그 필터, 10개씩 페이지) |
| `/posts/<id>` | 게시글 상세 (마크다운 본문, 댓글) |
| `/write` | 게시글 작성 |
| `/assistant` | AI 도우미 (게시판 글 근거 질의응답) |

## 자주 쓰는 명령

```bash
python -m seed.seed              # seed 글 48개 다시 넣기 + 벡터 인덱스 재생성 (--no-index로 인덱싱 생략)
python -m rag.reindex            # 벡터 인덱스 전체 다시 만들기
python -m rag.reindex --pending  # 저장 때 인덱싱에 실패한 글만 다시
python -m eval.run_eval          # RAG 검색 평가 (--threshold 0.6 으로 비교)
```

## 문서

기능마다 개요 / 명세(현재 상태) / 결정과 이유 / 변경 이력을 한 문서에 정리합니다.

| 문서 | 내용 |
| --- | --- |
| [docs/board.md](docs/board.md) | 게시판: 화면, API, 데이터 구조, seed, 마크다운·페이지네이션 결정 |
| [docs/rag.md](docs/rag.md) | RAG: API, 검색 파라미터, 청킹, 인덱스 동기화, 평가, 결정 R1~R10 |

## 진행 상태

- [x] 게시판 API와 화면, seed 데이터
- [x] Gemini 연결, RAG (검색 평가 포함)
- [ ] RAG 임계값 확정, 평가 질문 검토
- [ ] AI 요약, "AI로 점검" (중복 탐지·추천 제목·추천 태그)
- [ ] MCP tool
- [ ] Agent
