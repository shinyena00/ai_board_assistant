"""backend 폴더에서 python -m app.ai.llm [--embed]로 Gemini 호출을 확인합니다."""

import argparse
import json

from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAI

from ..config import settings


class AIError(RuntimeError):
    """API 키와 원본 응답을 포함하지 않는 사용자 안내용 오류입니다."""

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


def create_client() -> OpenAI:
    key = settings.gemini_api_key.get_secret_value().strip()
    if not key:
        raise AIError("backend/.env에 GEMINI_API_KEY를 입력하세요.")
    # OpenAI SDK의 호환 기능을 사용하되 요청은 Google 서버로만 보냅니다.
    return OpenAI(
        api_key=key,
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        timeout=settings.ai_timeout_seconds,
        max_retries=0,
    )


def api_error_message(error: Exception) -> str:
    if isinstance(error, APITimeoutError):
        return "AI API 요청 시간이 초과되었습니다. 잠시 후 다시 시도하세요."
    if isinstance(error, APIConnectionError):
        return "AI API에 연결하지 못했습니다. 네트워크와 인증서 설정을 확인하세요."
    if isinstance(error, APIStatusError):
        messages = {
            400: "Gemini 요청 설정을 확인하세요. API 키, 모델 ID 또는 입력 형식이 잘못되었을 수 있습니다.",
            401: "API 키 인증에 실패했습니다.",
            403: "해당 API 또는 모델에 접근 권한이 없습니다.",
            404: "모델을 찾지 못했습니다. 설정한 모델 ID와 접근 권한을 확인하세요.",
            429: "Gemini 호출 한도에 도달했습니다. AI Studio에서 무료 티어 할당량을 확인하세요.",
        }
        return messages.get(error.status_code, f"AI API 오류가 발생했습니다 (HTTP {error.status_code}).")
    return "AI API 요청에 실패했습니다."


def generate_text(question: str) -> str:
    if not question.strip():
        raise ValueError("질문을 입력하세요.")
    return generate_chat([{"role": "user", "content": question}])


def generate_chat(messages: list[dict[str, str]]) -> str:
    """검증된 대화 기록을 Gemini에 전달해 앞선 맥락을 이어서 답변합니다."""
    if not messages:
        raise ValueError("대화 내용을 입력하세요.")
    if not settings.gemini_model.strip():
        raise AIError("backend/.env의 GEMINI_MODEL에 사용 가능한 모델 ID를 입력하세요.")
    try:
        with create_client() as client:
            response = client.chat.completions.create(
                model=settings.gemini_model,
                messages=[
                    {"role": "system", "content": "한국어로 간결하게 답하세요. 이전 대화를 참고하세요. 게시판 검색 기능은 연결되지 않았습니다. 게시글을 조회했거나 출처를 확인했다고 주장하지 마세요."},
                    *messages,
                ],
                max_tokens=2048,
            )
            answer = response.choices[0].message.content if response.choices else None
            if not answer or not answer.strip():
                raise AIError("텍스트 답변이 없습니다. 출력 토큰 한도와 응답 상태를 확인하세요.")
            return answer
    except (APIConnectionError, APIStatusError) as error:
        raise AIError(api_error_message(error), getattr(error, "status_code", None)) from None


def generate_structured(messages: list[dict[str, str]]) -> dict:
    """RAG의 답변·출처·근거 부족 여부를 하나의 JSON 객체로 받습니다."""
    if not settings.gemini_model.strip():
        raise AIError("backend/.env의 GEMINI_MODEL을 확인하세요.")
    try:
        with create_client() as client:
            response = client.chat.completions.create(
                model=settings.gemini_model,
                messages=messages,
                response_format={"type": "json_object"},
                temperature=0,
                max_tokens=4096,
            )
        content = response.choices[0].message.content if response.choices else None
        if not content:
            raise AIError("AI가 구조화된 답변을 반환하지 않았습니다.")
        try:
            result = json.loads(content)
        except (TypeError, json.JSONDecodeError):
            raise AIError("AI 답변 형식이 올바르지 않습니다. 다시 시도해 주세요.") from None
        if not isinstance(result, dict):
            raise AIError("AI 답변 형식이 올바르지 않습니다.")
        return result
    except (APIConnectionError, APIStatusError) as error:
        raise AIError(api_error_message(error), getattr(error, "status_code", None)) from None


def embed_texts(texts: list[str]) -> list[list[float]]:
    if not texts or any(not text.strip() for text in texts):
        raise ValueError("embedding 입력은 비어 있지 않은 문자열 목록이어야 합니다.")
    vectors = []
    try:
        with create_client() as client:
            # Gemini 호환 응답은 index가 생략될 수 있습니다.
            # Embedding 2가 여러 문자열을 합치지 않도록 한 번에 한 문자열만 보냅니다.
            for text in texts:
                response = client.embeddings.create(
                    model=settings.embedding_model, input=text, encoding_format="float",
                )
                if len(response.data) != 1:
                    raise AIError("텍스트 한 개에 대한 embedding 벡터가 정확히 한 개여야 합니다.")
                vectors.append(response.data[0].embedding)
        dimensions = {len(vector) for vector in vectors}
        if len(dimensions) != 1 or 0 in dimensions:
            raise AIError("embedding 벡터 차원이 일치하지 않습니다.")
        return vectors
    except (APIConnectionError, APIStatusError) as error:
        raise AIError(api_error_message(error), getattr(error, "status_code", None)) from None


def main():
    parser = argparse.ArgumentParser(description="Day 2: 단순 LLM 또는 embedding 호출 확인")
    parser.add_argument("--question", default="프로세스와 스레드의 차이를 세 문장으로 설명해줘.")
    parser.add_argument("--embed", action="store_true", help="답변 대신 질문 한 개의 embedding을 생성")
    args = parser.parse_args()
    try:
        if args.embed:
            vector = embed_texts([args.question])[0]
            print(f"모델: {settings.embedding_model} / 벡터 차원: {len(vector)}")
            print(f"앞 5개 값: {vector[:5]}")
        else:
            print(generate_text(args.question))
    except (AIError, ValueError) as error:
        parser.exit(1, f"실패: {error}\n")


if __name__ == "__main__":
    main()
