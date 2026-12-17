const askForm = document.getElementById("ask-form");
const answerSection = document.getElementById("answer-section");
const answer = document.getElementById("answer");
const sources = document.getElementById("sources");

// 응답 형식({answer, sources: [{id, title}]})은 RAG 명세가 정해지면 맞춘다.
function renderSource(source) {
  const item = el("li", "post-item");
  const link = el("a", "post-title", source.title);
  link.href = `/posts/${source.id}`;
  item.append(link);
  return item;
}

askForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = askForm.querySelector("button");
  button.disabled = true;
  answer.textContent = "답변을 생성하는 중…";
  sources.replaceChildren();
  answerSection.hidden = false;
  try {
    const data = await api("POST", "/api/rag/ask", {
      question: askForm.question.value,
    });
    answer.textContent = data.answer;
    const items = (data.sources || []).map(renderSource);
    sources.replaceChildren(
      ...(items.length ? items : [el("li", "muted", "참고한 게시글이 없습니다.")]),
    );
  } catch (err) {
    answer.textContent = err.message;
    sources.replaceChildren(el("li", "muted", "참고 게시글이 여기에 표시됩니다."));
  } finally {
    button.disabled = false;
  }
});
