// AI 도우미: 모든 화면 맨 아래에 고정된 입력창. 답변은 입력창 위로 펼쳐진다 (POST /api/agent/run)
// 글을 눌러 다른 화면으로 가도 마지막 질문과 답변이 남게 sessionStorage에 저장한다 (브라우저 탭을 닫으면 사라짐)
(() => {
  const KEY = "assistant";

  // 답변 속 [36] 인용을 게시글 링크로 바꾼다 (도구 결과에 나온 글 번호만, 코드의 a[0] 같은 건 그대로)
  function renderAnswer(text, sources) {
    const ids = new Set(sources.map(s => String(s.post_id)));
    const html = DOMPurify.sanitize(marked.parse(text, { breaks: true, gfm: true }));
    return html.replace(/\[(\d+)\](?!\()/g, (m, n) => ids.has(n) ? `<a class="cite" href="/posts/${n}">[${n}]</a>` : m);
  }

  function renderSources(list) {
    return list.map(s => `
      <div class="source">
        <a href="${esc(s.url)}"><b>${s.post_id}번 ${esc(s.title)}</b></a>
        ${s.heading ? `<span class="meta"> · ${esc(s.heading)}</span>` : ""}
        ${s.score != null ? `<span class="meta" title="유사도 점수"> · ${s.score}</span>` : ""}
        ${s.snippet ? `<div class="snippet">${esc(s.snippet)}</div>` : ""}
      </div>`).join("");
  }

  const load = () => { try { return JSON.parse(sessionStorage.getItem(KEY)); } catch { return null; } };
  const save = v => { try { sessionStorage.setItem(KEY, JSON.stringify(v)); } catch { /* 저장 못 해도 동작에는 문제없음 */ } };

  document.addEventListener("DOMContentLoaded", () => {
    const bar = document.createElement("section");
    bar.id = "assistant";
    bar.setAttribute("aria-label", "AI 도우미");
    bar.innerHTML = `
      <div class="panel" id="aiPanel" hidden>
        <div class="panel-head"><b id="aiQuestion"></b><button class="secondary" id="aiClose">접기</button></div>
        <div id="aiResult" aria-live="polite"></div>
      </div>
      <div class="ask">
        <button class="secondary" id="aiOpen" hidden>지난 답변</button>
        <textarea id="aiInput" rows="1" maxlength="2000" aria-label="AI 도우미에게 질문" placeholder="AI 도우미에게 물어보세요 (질문, 중복 글 확인, 제목·태그 추천, 글 요약)"></textarea>
        <button id="aiAsk">질문</button>
      </div>`;
    document.body.append(bar);
    const $ = id => document.getElementById(id);
    const input = $("aiInput"), btn = $("aiAsk"), result = $("aiResult");

    function setOpen(open) {
      $("aiPanel").hidden = !open;
      $("aiOpen").hidden = open || !result.innerHTML;
      const last = load();
      if (last) save({ ...last, open });
    }

    function show(question, r) {
      $("aiQuestion").textContent = question;
      result.innerHTML = `<div class="md">${renderAnswer(r.answer, r.sources)}</div>
        ${r.sources.length ? `<h3>참고한 글</h3>${renderSources(r.sources)}` : ""}
        <h3>실행 정보</h3>${agentRunHtml(r)}`;
    }

    async function ask() {
      const q = input.value.trim();
      if (!q || btn.disabled) return;
      btn.disabled = true;
      sessionStorage.removeItem(KEY);
      $("aiQuestion").textContent = q;
      result.innerHTML = `<span class="meta">도구를 골라 게시판을 조사하는 중... (보통 5~40초, 다른 화면으로 가면 취소돼요)</span>`;
      setOpen(true);
      $("aiPanel").scrollTop = 0;
      try {
        const r = await api("/api/agent/run", { method: "POST", body: JSON.stringify({ question: q }) });
        show(q, r);
        save({ question: q, result: r, open: !$("aiPanel").hidden });
        input.value = ""; resize();
      } catch (e) {
        result.innerHTML = `<span class="error">${esc(e.message)}</span>`;  // 질문은 입력창에 남겨서 다시 보낼 수 있게
      } finally { btn.disabled = false; }
    }

    function resize() {
      input.style.height = "auto";
      input.style.height = Math.min(input.scrollHeight + 2, 140) + "px";
    input.style.overflowY = input.scrollHeight + 2 > 140 ? "auto" : "hidden";
    }

    btn.onclick = ask;
    $("aiClose").onclick = () => setOpen(false);
    $("aiOpen").onclick = () => setOpen(true);
    input.addEventListener("input", resize);
    input.addEventListener("keydown", e => {
      // Enter 전송, Shift+Enter 줄바꿈. 한글 조합 중 Enter는 보내지 않는다
      if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); ask(); }
    });
    // 입력창 높이만큼 본문 아래를 비워서 마지막 내용이 가려지지 않게
    new ResizeObserver(() => { document.body.style.paddingBottom = bar.querySelector(".ask").offsetHeight + 16 + "px"; })
      .observe(bar.querySelector(".ask"));

    const last = load();
    if (last) { show(last.question, last.result); setOpen(last.open); }
    if (location.hash === "#ask") input.focus();
  });
})();
