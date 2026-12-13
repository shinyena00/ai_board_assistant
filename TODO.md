# 직접 채워볼 AI 학습 TODO

Day 1 게시판에 Day 2의 문서 변환·분할, LLM·embedding 호출 스크립트와 웹 일반 채팅을 추가했습니다. `/assistant`에서 Gemini와 대화할 수 있으며 게시글 검색을 사용하는 RAG·MCP·Agent는 아래 순서로 연결하세요.

- [x] **1. RAG 문서 변환과 분할 코드** — `backend/app/ai/rag.py`의 `build_documents`
  - 제목·태그·본문·댓글과 chunk별 `post_id`, `title`을 포함합니다.
  - 800자 단위, 150자 overlap으로 분할합니다. 제목·태그 헤더는 각 chunk에 별도로 추가합니다.
  - `python -m app.ai.index_posts --seed`로 출력 JSON을 확인하고, 분할 크기를 바꾸면서 차이를 비교해보세요.
- [x] **Day 2 실제 API 호출 확인** — `backend/app/ai/llm.py`
  - `.env`에 Google AI Studio 키를 `GEMINI_API_KEY`로, 생성 모델을 `GEMINI_MODEL`로 입력하세요.
  - `python -m app.ai.llm`으로 답변, `python -m app.ai.llm --embed`로 벡터 차원을 확인하세요.
  - 외부 API는 자동 테스트에서 호출하지 않습니다. mock 테스트 통과와 실제 호출 성공은 별개입니다.
- [x] **웹 일반 채팅 연결** — `POST /api/ai/chat`, `frontend/src/Assistant.jsx`
  - 이전 대화를 전달하여 후속 질문을 처리합니다. 화면을 떠나거나 새로고침하면 기록이 초기화됩니다.
  - 현재 답변에는 게시글 검색 근거가 없습니다. 다음 과제에서 RAG 답변을 별도로 연결하세요.
- [ ] **2. Embedding 검색과 근거 기반 답변** — `backend/app/ai/rag.py`의 `retrieve`
  - 문서·질문 embedding, top-k 검색, 관련성 판단을 구현하세요.
  - `POST /api/rag/ask`를 추가하고 프론트의 AI 도우미 화면에 답변·참고 글을 표시하세요.
  - 글·댓글이 추가되었을 때 해당 글을 재인덱싱하세요. Day 1의 `q` 검색은 제목·본문 키워드 검색이며 RAG가 아닙니다.
  - 완료 기준: '프로세스와 스레드 차이'에는 출처가 나오고, 게시판에 없는 주제에는 근거 부족을 표시합니다.
- [ ] **3. MCP tool 최소 3개** — `backend/app/ai/mcp_server.py`
  - 공식 MCP SDK로 실제 서버를 구성하고 `app.services`의 로직을 재사용하세요.
  - 추천 도구: `search_posts`, `get_post`, `suggest_tags`, `summarize_thread`.
  - 검색 도구에는 키워드·태그·기간 조건을 추가하세요. 입력 검증, 오류 응답, 호출 로그를 구현하세요.
  - 완료 기준: 클라이언트 스크립트에서 도구 목록 확인과 호출을 수행하고 없는 ID·잘못된 입력도 확인합니다.
- [ ] **4. Agent와 통합 시연** — `backend/app/ai/agent.py`
  - 질문 답변, 중복 확인, 글쓰기 보조, 댓글 요약을 구분하세요.
  - 도구 선택 → MCP 또는 RAG 호출 → 결과를 모델에 전달 → 최종 답변 루프를 만드세요.
  - 최대 반복·호출 횟수, 같은 도구와 인자 반복 차단, 실패 처리, 사용 도구 목록, 실행 로그 저장을 구현하세요.
  - `POST /api/agent/run`을 추가하고 작성 화면의 AI 점검과 상세 화면의 AI 요약 버튼을 연결하세요.
  - 완료 기준: 작성 초안에서 중복 가능성, 관련 글, 새 글/댓글 제안, 개선 제목, 추천 태그, 사용 도구가 표시됩니다. 테스트 질문 5개와 결과를 README에 기록하세요.

API 키와 비밀번호는 `backend/.env`에만 저장하세요. 프론트 코드나 `VITE_` 환경 변수에는 API 키를 넣지 마세요.
