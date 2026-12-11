export async function api(path, options = {}) {
  let response;
  try {
    response = await fetch(`/api${path}`, {
      ...options,
      headers: { 'Content-Type': 'application/json', ...options.headers },
    });
  } catch (error) {
    if (error.name === 'AbortError') throw error;
    throw new Error('서버에 연결할 수 없어요. 백엔드 실행 상태를 확인해 주세요.');
  }

  const data = await response.json().catch(() => null);
  if (!response.ok) {
    if (Array.isArray(data?.detail)) {
      throw new Error('입력값을 확인해 주세요. 제목·본문·작성자와 태그 길이를 확인해 주세요.');
    }
    throw new Error(data?.detail || '요청을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.');
  }
  return data;
}
