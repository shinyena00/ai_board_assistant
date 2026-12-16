# 게시판

## 1. 개요

공부 블로그 글을 모아 둔 게시판입니다. 글 목록(태그 필터, 페이지네이션), 상세(마크다운 본문, 댓글), 글쓰기를 제공합니다. Flask가 JSON API를 제공하고, 화면(`static/*.html`)은 `fetch`로 API를 호출해 그립니다. RAG·Agent가 쓰는 데이터의 원천입니다.

## 2. 명세 (현재 상태)

### 화면

| 경로 | 화면 | 동작 |
| --- | --- | --- |
| `/` | 게시글 목록 | 번호, 제목(댓글 수), 작성자, 태그, 작성일. 최신순 10개씩 (→ B3). 아래에 `이전 1 2 3 4 5 다음` 버튼, 현재 페이지 강조. 주소에 페이지 유지(`/?page=3`). 태그를 누르면 그 태그 글만(`/?tag=C`), 태그 필터와 페이지 함께 동작(`/?tag=C&page=2`). 없는 페이지면 마지막 페이지로 이동 |
| `/posts/<id>` | 게시글 상세 | 제목, 번호·작성자·작성일·원문 링크, 태그. 본문과 댓글은 마크다운으로 렌더링 (→ B1). 댓글 작성(작성자 선택, 내용 필수). "AI 요약" 버튼: 요약·핵심 내용·댓글 요약 표시, 글이 안 바뀌면 저장된 요약 (→ [mcp.md](mcp.md) M7) |
| `/write` | 게시글 작성 | 제목, 작성자, 태그(쉼표 구분), 본문 입력 → 저장하면 상세 페이지로 이동. "AI로 점검" 버튼: 중복 가능성, 관련 글, 새 글/댓글 제안, 추천 제목·태그(누르면 입력칸에 들어감) (→ [agent.md](agent.md)) |
| 모든 화면 오른쪽 아래 | AI 도우미 챗봇 창 | 동그란 버튼을 누르면 창이 열림. 질문하면 Agent가 답하고, 화면을 옮겨도 대화와 기다리던 답변이 유지됨 (→ [agent.md](agent.md)) |

### API

| Method | Path | 요청 | 응답 |
| --- | --- | --- | --- |
| GET | `/api/posts` | `?tag=` 태그 필터, `?page=` (기본 1), `?size=` (기본 10, 최대 100) | `200 {posts: [목록 항목], total, page, size, pages}` |
| GET | `/api/posts/<id>` | | `200 상세` / `404` |
| POST | `/api/posts` | `{title, body, author?, tags?}` | `201 상세` |
| POST | `/api/posts/<id>/comments` | `{body, author?}` | `201 {author, body, created_at}` / `404` |
| POST | `/api/posts/<id>/summary` | | `200 요약` / `404` / `503`(Gemini 실패) — MCP `summarize_thread`와 같은 함수 ([mcp.md](mcp.md)) |

- 목록 항목: `{id, title, author, tags, created_at, source_url, comment_count}` (본문 제외)
- 상세: 목록 항목 + `body`, `comments`
- 정렬: `created_at` 내림차순, 같으면 `id` 내림차순
- 입력 규칙 (어기면 `400 {error}`)
  - 제목 필수, 200자 이하 / 본문 필수, 50,000자 이하
  - 작성자 비우면 `anonymous`
  - 태그: `"a, b"` 문자열 또는 `["a","b"]`, 공백 제거·중복 제거, 최대 10개
  - 댓글 내용 필수
  - `page` 1 이상, `size` 1~100
- 글·댓글을 저장하면 그 글의 RAG 인덱스를 다시 만든다 (→ [rag.md](rag.md) R5). 인덱싱이 실패해도 저장은 성공한다.

### 데이터 구조

MongoDB `posts` 컬렉션 문서 하나가 게시글 하나이며, 댓글은 글 안에 배열로 저장합니다. 글 번호는 `counters` 컬렉션(`_id: "posts"`)의 `seq`로 1씩 늘립니다.

```json
{
  "_id": 35,
  "title": "[C] malloc은 왜 같은 청크를 재사용했을까?",
  "body": "마크다운 본문",
  "author": "jihyun",
  "tags": ["C", "memory", "malloc"],
  "comments": [{"author": "yjs", "body": "...", "created_at": "2026-09-18T10:00:00"}],
  "created_at": "2026-09-18T09:00:00",
  "source_url": "https://ryongcoding.tistory.com/...",
  "rag_pending": true
}
```

- `source_url`: seed 글의 원본 블로그 주소 (직접 쓴 글은 `null`)
- `rag_pending`: 저장 때 RAG 인덱싱이 실패한 글에만 붙음
- AI 요약 캐시는 `summaries` 컬렉션 `{_id: 글 번호, hash, data}` (→ [mcp.md](mcp.md) M7)

### Seed 데이터

- `python -m seed.seed`: posts를 지우고 `seed/seed_posts.json`의 글 48개를 넣은 뒤 RAG 인덱스 전체 재생성 (`--no-index`로 인덱싱 건너뜀)
- 직접 쓴 공부 블로그(ryongcoding.tistory.com)의 공개 글 중 회고/WIL을 제외한 48개 (→ B4). 알고리즘, C 메모리, Pintos, Mini GPT(LLM) 글.
- 댓글 기능 시연용 예시 댓글 24개 (팀원 질문 형태)
- 주제가 겹치는 글 쌍(재귀 피보나치 5번 / 메모이제이션 25번, malloc과 free 33번 / 청크 재사용 35번)은 중복 탐지 시연에 씁니다.

## 3. 결정과 이유

### B1. 본문 마크다운 렌더링 — 확정

- 결정: 상세 페이지의 본문과 댓글을 marked(마크다운 → HTML) + DOMPurify(위험한 태그 제거)로 렌더링한다. CDN(jsdelivr)으로 불러온다. 제목·작성자 같은 메타 정보는 이스케이프 그대로 둔다.
- 이유: seed 글이 블로그 마크다운이라 `#`, ```` ``` ````, `**`가 글자로 보였다. 누구나 글을 쓸 수 있으니 XSS 방지(DOMPurify)가 필수다.
- 세부: 줄바꿈 한 번도 줄바꿈으로 보이게 `breaks: true` (블로그 글 모양 유지). 백엔드는 바꾸지 않는다.
- 위치: `static/post.html`, `static/style.css` (`.md`)

### B2. 답댓글 — 보류

- 논의: 한 단계 답글(댓글마다 id, 답글에 `parent_id`, 배열은 평평하게 두고 화면에서 묶기)이면 크지 않은 작업이다. RAG에서 질문-답변 묶음이 문맥으로 쓸모도 있다. 답글의 답글(무한 중첩)은 과하다.
- 결정: 지금은 하지 않는다.

### B3. 목록 페이지네이션 — 확정

- 결정: 페이지 번호 방식, 한 페이지 10개.
- 이유: 글이 48개라 당장 필요하진 않지만, 글이 늘어날 때를 대비하고 게시판다운 모양을 갖춘다.
- 버린 대안: "더 보기"/무한 스크롤(마지막 글 id 기준 커서 방식). 글이 아주 많을 때는 `skip`보다 빠르지만 지금 규모에선 페이지 번호가 단순하고 익숙하다.
- 세부: 응답에 `total`, `pages`를 같이 줘서 화면이 페이지 번호를 그린다. 작성 시각이 같은 글 때문에 페이지 사이 순서가 흔들리지 않게 `id`로 한 번 더 정렬한다.

### B4. seed 글 48개 — 확정

- 블로그 공개 글 중 하나는 일부러 뺐다(중요하지 않은 글).

## 4. 변경 이력

- 2026-12-14 마크다운 렌더링 추가 (B1)
- 2026-12-14 답댓글은 보류 (B2)
- 2026-12-14 목록 페이지네이션 추가, `GET /api/posts` 응답이 배열 → `{posts, total, page, size, pages}`로 바뀜 (B3)
- 2026-12-14 seed 개수 49 → 48로 문서 수정 (B4)
- 2026-12-14 글·댓글 저장 시 RAG 재인덱싱 연결
- 2026-12-14 상세 페이지 "AI 요약" 버튼 연결, `POST /api/posts/<id>/summary` 추가
- 2026-12-15 글쓰기 화면 "AI로 점검" 버튼 연결 (`POST /api/agent/run`, mode=check_draft)
- 2026-12-15 모든 화면에 AI 도우미 챗봇 창 추가 (명세는 [agent.md](agent.md))
