function renderPostItem(post) {
  const item = el("li", "post-item");

  const title = el("a", "post-title", post.title);
  title.href = `/posts/${post.id}`;
  item.append(title);
  if (post.comment_count) {
    item.append(el("span", "comment-badge", `댓글 ${post.comment_count}`));
  }

  const meta = el("div", "meta");
  meta.append(
    el("span", "", post.author),
    " · ",
    el("time", "", formatDate(post.created_at)),
  );
  item.append(meta);

  const tags = el("div", "tags");
  renderTags(tags, post.tags);
  item.append(tags);
  return item;
}

async function loadPosts() {
  const status = document.getElementById("status");
  try {
    const { posts } = await api("GET", "/api/posts");
    document.getElementById("post-count").textContent = posts.length;
    document.getElementById("post-list").replaceChildren(...posts.map(renderPostItem));
    if (posts.length) {
      status.hidden = true;
    } else {
      showMessage(status, "아직 게시글이 없습니다. 첫 글을 작성해 보세요.");
    }
  } catch (err) {
    showMessage(status, err.message);
  }
}

loadPosts();
