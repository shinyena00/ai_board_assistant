const postForm = document.getElementById("post-form");
const postError = document.getElementById("post-error");

postForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  postError.hidden = true;
  const button = postForm.querySelector("button[type=submit]");
  button.disabled = true;
  try {
    const post = await api("POST", "/api/posts", {
      title: postForm.title.value,
      author: postForm.author.value,
      body: postForm.body.value,
      tags: postForm.tags.value.split(",").map((tag) => tag.trim()).filter(Boolean),
    });
    location.href = `/posts/${post.id}`;
  } catch (err) {
    showMessage(postError, err.message);
    button.disabled = false;
  }
});

rememberAuthor(postForm.author);

// AI로 점검: 초안을 Agent에게 보내 중복 여부와 개선안을 받는다.
const reviewButton = document.getElementById("review-button");
const reviewSection = document.getElementById("review");
const reviewStatus = document.getElementById("review-status");
const reviewResult = document.getElementById("review-result");
let review = null;

function currentTags() {
  return postForm.tags.value.split(",").map((tag) => tag.trim()).filter(Boolean);
}

// Agent는 자연어 요청을 받는다. 입력란의 내용을 한 덩어리의 글로 만든다.
function buildRequest() {
  const lines = ["게시판에 올리려는 글의 초안입니다. 올려도 될지 점검해 주세요."];
  if (postForm.title.value.trim()) lines.push(`[제목] ${postForm.title.value.trim()}`);
  if (currentTags().length) lines.push(`[태그] ${currentTags().join(", ")}`);
  lines.push(`[본문]\n${postForm.body.value.trim()}`);
  return lines.join("\n");
}

function renderRelated(post) {
  const item = el("li", "post-item");
  const link = el("a", "post-title", post.title);
  link.href = `/posts/${post.id}`;
  // 새 탭으로 연다. 같은 탭에서 열면 작성 중인 초안이 사라진다.
  link.target = "_blank";
  link.rel = "noopener";
  item.append(link, el("p", "meta", post.reason));
  return item;
}

function renderTool(tool) {
  const args = Object.entries(tool.arguments)
    .map(([key, value]) => `${key}=${JSON.stringify(value)}`)
    .join(", ");
  const item = el("li");
  item.append(el("code", "", `${tool.name}(${args})`));
  return item;
}

function renderReview(data) {
  const level = document.getElementById("review-level");
  level.textContent = data.duplicate.level;
  level.dataset.level = data.duplicate.level;
  document.getElementById("review-duplicate").textContent = data.duplicate.reason;

  document.getElementById("review-action").textContent = data.action.type;
  document.getElementById("review-action-reason").textContent = data.action.reason;
  const target = document.getElementById("review-target");
  target.hidden = !data.action.post;
  if (data.action.post) {
    const link = document.getElementById("review-target-link");
    link.textContent = data.action.post.title;
    link.href = `/posts/${data.action.post.id}`;
  }

  const related = data.related_posts.map(renderRelated);
  document.getElementById("review-related").replaceChildren(
    ...(related.length ? related : [el("li", "muted", "관련 게시글을 찾지 못했습니다.")]),
  );

  document.getElementById("review-title").textContent = data.title;
  renderTags(document.getElementById("review-tags"), data.tags);
  document.getElementById("apply-tags").hidden = !data.tags.length;
  document.getElementById("review-tools").replaceChildren(...data.tools_used.map(renderTool));
}

reviewButton.addEventListener("click", async () => {
  postError.hidden = true;
  if (!postForm.body.value.trim()) {
    showMessage(postError, "점검할 본문을 먼저 입력해 주세요.");
    postForm.body.focus();
    return;
  }
  reviewButton.disabled = true;
  reviewSection.hidden = false;
  reviewResult.hidden = true;
  reviewStatus.className = "status";
  showMessage(reviewStatus, "비슷한 글이 있는지 확인하는 중… 10~20초쯤 걸립니다.");
  try {
    review = await api("POST", "/api/agent/run", { request: buildRequest() });
    renderReview(review);
    reviewStatus.hidden = true;
    reviewResult.hidden = false;
  } catch (err) {
    reviewStatus.className = "error";
    showMessage(reviewStatus, err.message);
  } finally {
    reviewButton.disabled = false;
  }
});

document.getElementById("apply-title").addEventListener("click", () => {
  if (review) postForm.title.value = review.title;
});

document.getElementById("apply-tags").addEventListener("click", () => {
  if (review) postForm.tags.value = review.tags.join(", ");
});
