// 모든 화면이 함께 쓰는 AJAX 호출과 DOM 도우미.

async function api(method, path, body) {
  const options = { method, headers: {} };
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  let response;
  try {
    response = await fetch(path, options);
  } catch (err) {
    throw new Error("서버에 연결할 수 없습니다.");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(data.error || `요청에 실패했습니다. (${response.status})`);
    error.status = response.status;
    throw error;
  }
  return data;
}

// 사용자 입력은 항상 textContent로 넣는다. innerHTML을 쓰지 않는다.
function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

// "2026-08-05T09:30:00" -> "2026-08-05 09:30"
function formatDate(iso) {
  return iso.slice(0, 16).replace("T", " ");
}

function renderTags(container, tags) {
  container.replaceChildren(...tags.map((tag) => el("span", "tag", tag)));
}

function showMessage(node, message) {
  node.textContent = message;
  node.hidden = false;
}

// 로그인이 없으므로 마지막에 쓴 작성자 이름을 기억해 둔다.
function rememberAuthor(input) {
  const saved = localStorage.getItem("author");
  if (saved && !input.value) input.value = saved;
  input.form.addEventListener("submit", () => {
    if (input.value.trim()) localStorage.setItem("author", input.value.trim());
  });
}
