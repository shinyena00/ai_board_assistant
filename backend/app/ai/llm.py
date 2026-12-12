"""Run from backend/: python -m app.ai.llm [--embed]."""

import argparse

from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAI

from ..config import settings


class AIError(RuntimeError):
    """Safe, user-facing error; never includes API keys or raw responses."""


def create_client() -> OpenAI:
    key = settings.openai_api_key.get_secret_value().strip()
    if not key:
        raise AIError("backend/.env에 OPENAI_API_KEY를 입력하세요.")
    return OpenAI(api_key=key, timeout=settings.ai_timeout_seconds, max_retries=0)


def api_error_message(error: Exception) -> str:
    if isinstance(error, APITimeoutError):
        return "AI API 요청 시간이 초과되었습니다. 잠시 후 다시 시도하세요."
    if isinstance(error, APIConnectionError):
        return "AI API에 연결하지 못했습니다. 네트워크와 인증서 설정을 확인하세요."
    if isinstance(error, APIStatusError):
        messages = {
            401: "API 키 인증에 실패했습니다.",
            403: "해당 API 또는 모델에 접근 권한이 없습니다.",
            404: "모델을 찾지 못했습니다. 설정한 모델 ID와 접근 권한을 확인하세요.",
            429: "호출 한도 또는 API 사용 잔액을 확인하세요.",
        }
        return messages.get(error.status_code, f"AI API 오류가 발생했습니다 (HTTP {error.status_code}).")
    return "AI API 요청에 실패했습니다."


def generate_text(question: str) -> str:
    if not question.strip():
        raise ValueError("질문을 입력하세요.")
    if not settings.openai_model.strip():
        raise AIError("backend/.env의 OPENAI_MODEL에 사용 가능한 모델 ID를 입력하세요.")
    try:
        with create_client() as client:
            response = client.responses.create(
                model=settings.openai_model,
                instructions="한국어로 간결하게 답하세요. 이 호출에는 게시판 검색 근거가 제공되지 않았습니다.",
                input=question,
                max_output_tokens=1024,
                store=False,
            )
            if not response.output_text.strip():
                raise AIError("텍스트 답변이 없습니다. 출력 토큰 한도와 응답 상태를 확인하세요.")
            return response.output_text
    except (APIConnectionError, APIStatusError) as error:
        raise AIError(api_error_message(error)) from None


def embed_texts(texts: list[str]) -> list[list[float]]:
    if not texts or any(not text.strip() for text in texts):
        raise ValueError("embedding 입력은 비어 있지 않은 문자열 목록이어야 합니다.")
    vectors = []
    try:
        with create_client() as client:
            # Small batches make failures and ordering easier to inspect in Day 2.
            for start in range(0, len(texts), 16):
                batch = texts[start:start + 16]
                response = client.embeddings.create(
                    model=settings.embedding_model, input=batch, encoding_format="float",
                )
                data = sorted(response.data, key=lambda item: item.index)
                if [item.index for item in data] != list(range(len(batch))):
                    raise AIError("embedding 응답 개수 또는 순서가 입력과 일치하지 않습니다.")
                vectors.extend(item.embedding for item in data)
        dimensions = {len(vector) for vector in vectors}
        if len(dimensions) != 1 or 0 in dimensions:
            raise AIError("embedding 벡터 차원이 일치하지 않습니다.")
        return vectors
    except (APIConnectionError, APIStatusError) as error:
        raise AIError(api_error_message(error)) from None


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
