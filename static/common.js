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
