"""Gemini 채팅 모델 공통 설정 (RAG 답변, MCP 도구 suggest_tags·summarize_thread가 같이 쓴다).

- 시간 제한 CHAT_TIMEOUT초(10 이상, 기본 15), 재시도 1번: 혼잡(503)할 때 SDK가 몇 분씩 재시도하지 않게
- 기본 모델(CHAT_MODEL)이 실패하면 예비 모델(CHAT_MODEL_FALLBACK, 기본 gemini-3.5-flash-lite)로 한 번 더
  CHAT_MODEL_FALLBACK을 빈 값으로 두면 예비 모델을 쓰지 않는다.
"""
import os
from functools import lru_cache

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model

load_dotenv()

DEFAULT_FALLBACK = "google_genai:gemini-3.5-flash-lite"
LLM_TIMEOUT = max(10.0, float(os.getenv("CHAT_TIMEOUT", "15")))  # 초, Gemini는 10초 미만 deadline을 거부함


def _make(name, temperature):
    return init_chat_model(name, temperature=temperature, timeout=LLM_TIMEOUT, max_retries=1)


def _names():
    fallback = os.getenv("CHAT_MODEL_FALLBACK", DEFAULT_FALLBACK)
    return os.environ["CHAT_MODEL"], fallback


@lru_cache
def chat(temperature=0.2):
    """일반 텍스트 답변 모델 (예비 모델 포함)."""
    primary, fallback = _names()
    llm = _make(primary, temperature)
    return llm.with_fallbacks([_make(fallback, temperature)]) if fallback else llm


@lru_cache
def structured(schema, temperature=0.2):
    """pydantic schema 형태로 답하는 모델 (with_structured_output, 예비 모델 포함)."""
    primary, fallback = _names()
    llm = _make(primary, temperature).with_structured_output(schema)
    return llm.with_fallbacks([_make(fallback, temperature).with_structured_output(schema)]) if fallback else llm


def text_of(msg):
    """AIMessage.content가 문자열이 아니라 파트 목록으로 올 때도 텍스트만 꺼낸다."""
    content = msg.content
    if isinstance(content, str):
        return content
    return "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in content)
