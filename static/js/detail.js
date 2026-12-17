const article = document.getElementById("post");
const postId = article.dataset.postId;
const commentList = document.getElementById("comment-list");
const commentCount = document.getElementById("comment-count");
const commentForm = document.getElementById("comment-form");
const commentError = document.getElementById("comment-error");

function renderComment(comment) {
  const item = el("li", "comment");
  const meta = el("div", "meta");
  meta.append(
    el("span", "", comment.author),
    " · ",
    el("time", "", formatDate(comment.created_at)),
  );
  item.append(meta, el("div", "body", comment.body));
  return item;
}

function updateCommentCount() {
  commentCount.textContent = commentList.children.length;
}

async function loadPost() {
  const status = document.getElementById("status");
  try {
    const post = await api("GET", `/api/posts/${postId}`);
    document.title = `${post.title} · AI 게시판 도우미`;
    document.getElementById("post-title").textContent = post.title;
    document.getElementById("post-author").textContent = post.author;
    document.getElementById("post-date").textContent = formatDate(post.created_at);
    document.getElementById("post-body").textContent = post.body;
    renderTags(document.getElementById("post-tags"), post.tags);
    commentList.replaceChildren(...post.comments.map(renderComment));
    updateCommentCount();
    status.hidden = true;
    article.hidden = false;
  } catch (err) {
    showMessage(status, err.message);
  }
}

commentForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  commentError.hidden = true;
  const button = commentForm.querySelector("button");
  button.disabled = true;
  try {
    const comment = await api("POST", `/api/posts/${postId}/comments`, {
      author: commentForm.author.value,
      body: commentForm.body.value,
    });
    commentList.append(renderComment(comment));
    updateCommentCount();
    commentForm.body.value = "";
  } catch (err) {
    showMessage(commentError, err.message);
  } finally {
    button.disabled = false;
  }
});

// 요약은 LLM API를 연결하는 2단계에서 구현한다.
document.getElementById("summary-button").addEventListener("click", () => {
  showMessage(
    document.getElementById("summary-output"),
    "AI 요약은 LLM 연결 단계에서 구현될 예정입니다.",
  );
});

rememberAuthor(commentForm.author);
loadPost();
