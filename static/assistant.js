// AI 도우미: 모든 화면 오른쪽 아래의 챗봇 창 (POST /api/agent/run)
// 대화 전체, 쓰던 질문, 창 열림 상태를 sessionStorage에 저장해서 다른 화면으로 가도 이어진다 (브라우저 탭을 닫으면 사라짐).
// 질문은 서버가 비동기로 처리하고 GET /api/agent/results/<request_id>로 결과를 확인한다. 화면을 옮기면 새 화면에서 이어서 확인한다.
(() => {
  const KEY = "assistant.chat";
  const POLL_MS = 1500;

  const blank = () => ({ open: false, draft: "", messages: [], pending: null });
  const load = () => { try { return { ...blank(), ...JSON.parse(sessionStorage.getItem(KEY)) }; } catch { return blank(); } };

  // 답변 속 [36] 인용을 게시글 링크로 바꾼다 (도구 결과에 나온 글 번호만, 코드의 a[0] 같은 건 그대로)
  function renderAnswer(text, sources) {
    const ids = new Set(sources.map(s => String(s.post_id)));
    const html = DOMPurify.sanitize(marked.parse(text, { breaks: true, gfm: true }));
    return html.replace(/\[(\d+)\](?!\()/g, (m, n) => ids.has(n) ? `<a class="cite" href="/posts/${n}">[${n}]</a>` : m);
  }

  function renderSources(list) {
    if (!list.length) return "";
    return `<details><summary>참고한 글 ${list.length}개</summary>${list.map(s => `
      <div class="source">
        <a href="${esc(s.url)}"><b>${s.post_id}번 ${esc(s.title)}</b></a>
        ${s.heading ? `<span class="meta"> · ${esc(s.heading)}</span>` : ""}
        ${s.score != null ? `<span class="meta" title="유사도 점수"> · ${s.score}</span>` : ""}
        ${s.snippet ? `<div class="snippet">${esc(s.snippet)}</div>` : ""}
      </div>`).join("")}</details>`;
  }

  function renderMessage(m) {
    if (m.role === "user") return `<div class="msg user">${esc(m.text)}</div>`;
    if (m.error) return `<div class="msg bot error">${esc(m.error)}</div>`;
    const r = m.result;
    return `<div class="msg bot"><div class="md">${renderAnswer(r.answer, r.sources)}</div>${renderSources(r.sources)}${agentRunHtml(r)}</div>`;
  }

  const INTRO = `<div class="msg bot">게시판을 조사해서 답해 드려요. 질문마다 따로 답하니 글 번호나 주제를 함께 적어 주세요.
    <ul><li>스택 카나리는 어떤 공격을 막아?</li><li>9월에 쓴 malloc 태그 글 찾아줘</li><li>35번 글 댓글 요약해줘</li></ul></div>`;

  document.addEventListener("DOMContentLoaded", () => {
    const root = document.createElement("section");
    root.id = "assistant";
    root.setAttribute("aria-label", "AI 도우미");
    root.innerHTML = `
      <div class="chat" id="aiChat" hidden>
        <div class="chat-head"><b>AI 도우미</b>
          <button class="secondary" id="aiClear">대화 지우기</button><button class="secondary" id="aiClose" aria-label="창 닫기">닫기</button></div>
        <div class="chat-log" id="aiLog" aria-live="polite"></div>
        <div class="chat-ask">
          <textarea id="aiInput" rows="1" maxlength="2000" aria-label="AI 도우미에게 질문" placeholder="질문을 입력하세요"></textarea>
          <button id="aiAsk">질문</button>
        </div>
      </div>
      <button class="chat-open" id="aiOpen" title="AI 도우미"><svg viewBox="0 0 32 32" width="32" height="32" aria-hidden="true">
          <path fill="#fff" d="M16 4C9.1 4 3.5 9.1 3.5 15.4c0 3.4 1.6 6.4 4.2 8.5-.1 1.5-.7 2.9-1.7 4-.3.4 0 1 .5.9 2.3-.2 4.4-1 6.1-2.3 1.1.2 2.2.4 3.4.4 6.9 0 12.5-5.1 12.5-11.5S22.9 4 16 4z"/>
          <g fill="#2563eb"><circle cx="10.5" cy="15.4" r="1.8"/><circle cx="16" cy="15.4" r="1.8"/><circle cx="21.5" cy="15.4" r="1.8"/></g></svg><i></i></button>`;
    document.body.append(root);
    const $ = id => document.getElementById(id);
    const input = $("aiInput"), log = $("aiLog");
    let state = load();
    let leaving = false;   // 화면을 떠나며 끊긴 확인 요청을 오류로 기록하지 않게
    let timer = null;

    // 저장 공간(보통 5MB)이 차면 오래된 메시지부터 버린다
    function save() {
      for (;;) {
        try { sessionStorage.setItem(KEY, JSON.stringify(state)); return; }
        catch { if (!state.messages.length) return; state.messages = state.messages.slice(2); }
      }
    }

    function render() {
      $("aiChat").hidden = !state.open;
      $("aiOpen").hidden = state.open;
      $("aiOpen").classList.toggle("busy", !!state.pending);
      $("aiOpen").setAttribute("aria-label", state.pending ? "AI 도우미 열기 (답변 중)" : "AI 도우미 열기");
      document.body.classList.toggle("chat-on", state.open);  // 넓은 화면에서는 본문을 왼쪽으로 밀어 입력칸을 가리지 않는다
      log.innerHTML = (state.messages.length ? state.messages.map(renderMessage).join("") : INTRO)
        + (state.pending ? `<div class="msg bot meta">도구를 골라 게시판을 조사하는 중... (보통 5~40초)</div>` : "");
      $("aiAsk").disabled = $("aiClear").disabled = !!state.pending;
      scroll();
    }

    // 새 답변은 답변의 처음부터 보이게 마지막 질문 위치로 맞춘다
    function scroll() {
      const users = log.querySelectorAll(".msg.user"), last = users[users.length - 1];
      if (last) log.scrollTop = last.offsetTop - 10;
    }

    function resize() {
      input.style.height = "auto";
      input.style.height = Math.min(input.scrollHeight + 2, 120) + "px";
      input.style.overflowY = input.scrollHeight + 2 > 120 ? "auto" : "hidden";
    }

    function setOpen(open) {
      state.open = open; save(); render();
      if (open) { resize(); input.focus(); }
    }

    function finish(id, message) {
      if (leaving || state.pending !== id) return;  // 이미 받은 답변
      state.pending = null;
      state.messages = [...state.messages, message];
      save(); render();
    }

    async function ask() {
      const q = input.value.trim();
      if (!q || state.pending) return;
      const id = Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2, "0")).join("");
      state.messages = [...state.messages, { role: "user", text: q }];
      state.pending = id; state.draft = ""; input.value = "";
      save(); resize(); render();
      try {
        await api("/api/agent/run", { method: "POST", body: JSON.stringify({ question: q, request_id: id }) });
        if (!leaving) poll();
      } catch (e) {
        finish(id, { role: "bot", error: e.message });
      }
    }

    // 기다리는 답변이 있으면 끝날 때까지 확인한다 (다른 화면에서 보낸 질문도)
    async function poll() {
      const id = state.pending;
      if (!id) return;
      clearTimeout(timer);
      try {
        const res = await fetch(`/api/agent/results/${id}`);
        if (res.status === 202) { if (!leaving) timer = setTimeout(poll, POLL_MS); return; }
        const data = await res.json();
        finish(id, res.ok ? { role: "bot", result: data } : { role: "bot", error: data.error });
      } catch { finish(id, { role: "bot", error: "답변을 받지 못했어요. 다시 질문해 주세요" }); }
    }

    $("aiAsk").onclick = ask;
    $("aiOpen").onclick = () => setOpen(true);
    $("aiClose").onclick = () => setOpen(false);
    $("aiClear").onclick = () => { state.messages = []; save(); render(); };
    input.addEventListener("input", () => { state.draft = input.value; save(); resize(); });
    input.addEventListener("keydown", e => {
      // Enter 전송, Shift+Enter 줄바꿈. 한글 조합 중 Enter는 보내지 않는다
      if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); ask(); }
    });
    window.addEventListener("pagehide", () => { leaving = true; clearTimeout(timer); });

    function start() { leaving = false; state = load(); input.value = state.draft; render(); resize(); poll(); }
    window.addEventListener("pageshow", e => { if (e.persisted) start(); });  // 뒤로 가기로 되살아난 화면
    if (location.hash === "#ask") { state.open = true; save(); }
    start();
  });
})();
