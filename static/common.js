// 모든 화면에서 쓰는 공통 함수
async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `요청 실패 (${res.status})`);
  return data;
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function fmtDate(iso) {
  return (iso || "").slice(0, 10);
}

// Agent 실행 결과: 요청 유형, 사용한 도구, 단계별 실행 과정(접기/펼치기) - /assistant와 글쓰기 점검이 같이 쓴다
function agentRunHtml(r) {
  const used = r.tools_used.map(t => `<span class="tool">${esc(t.tool)}${t.count > 1 ? ` ×${t.count}` : ""}</span>`).join("") || "없음";
  const rows = r.calls.map(c => {
    const state = c.blocked ? ["blocked", "차단"] : c.ok ? ["ok", "성공"] : ["fail", "실패"];
    return `<div class="step"><b>${c.step}단계</b> <span class="tool">${esc(c.tool)}</span>
      <span class="state ${state[0]}">${state[1]}</span> <span class="meta">${c.ms}ms</span>
      <div class="snippet">입력: ${esc(JSON.stringify(c.input).slice(0, 200))}</div>
      <div class="snippet">결과: ${esc(c.ok ? c.result : c.error.message)}</div></div>`;
  }).join("") || `<div class="meta">도구를 쓰지 않고 답했습니다</div>`;
  return `<div class="run"><div><span class="meta">요청 유형</span> ${esc(r.request_type.label)}</div>
    <div><span class="meta">사용한 도구</span> ${used}</div>
    <details><summary>실행 과정 보기 (도구 호출 ${r.calls.length}번, ${(r.total_ms / 1000).toFixed(1)}초)</summary>${rows}</details></div>`;
}

function tagsHtml(tags) {
  return (tags || []).map(t => `<a class="tag" href="/?tag=${encodeURIComponent(t)}">${esc(t)}</a>`).join("");
}

document.addEventListener("DOMContentLoaded", () => {
  const header = document.createElement("header");
  header.innerHTML = `<nav>
    <a class="brand" href="/">정글 공부 게시판</a>
    <a href="/">목록</a><a href="/write">글쓰기</a><a href="/assistant">AI 도우미</a>
  </nav>`;
  document.body.prepend(header);
});
