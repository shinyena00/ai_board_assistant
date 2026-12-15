"""Gemini 채팅 모델 공통 설정 (RAG 답변, MCP 도구 suggest_tags·summarize_thread, Agent가 같이 쓴다).

- 시간 제한 CHAT_TIMEOUT초(10 이상, 기본 15), 재시도 1번: 혼잡(503)할 때 SDK가 몇 분씩 재시도하지 않게
- 기본 모델(CHAT_MODEL)이 실패하면 예비 모델(CHAT_MODEL_FALLBACK, 기본 gemini-3.5-flash-lite)로 한 번 더
  CHAT_MODEL_FALLBACK을 빈 값으로 두면 예비 모델을 쓰지 않는다.
"""
import logging
import os
from functools import lru_cache

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model

load_dotenv()
log = logging.getLogger(__name__)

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


class RunModel:
    """Agent 실행 1번 동안 쓰는 모델. 한 실행에서 Gemini를 여러 번 부르므로,
    기본 모델이 한 번 실패하면 그 실행이 끝날 때까지 예비 모델만 쓴다 (매번 시간 제한까지 기다리지 않게)."""

    def __init__(self, temperature=0.2):
        primary, fallback = _names()
        self.names = [n for n in (primary, fallback) if n]
        self.temperature = temperature

    def invoke(self, messages, tools=None, schema=None):
        while True:
            m = _make(self.names[0], self.temperature)
            if tools:
                m = m.bind_tools(tools)
            elif schema:
                m = m.with_structured_output(schema)
            try:
                out = m.invoke(messages)
                if out is None:  # structured output이 비어서 온 경우
                    raise ValueError("모델이 빈 응답을 돌려줬습니다")
                return out
            except Exception as e:
                if len(self.names) == 1:
                    raise
                log.warning("%s 실패, 이번 실행은 예비 모델로: %s", self.names[0], e)
                self.names = self.names[1:]


def explain_error(e):
    """Gemini 예외 → (HTTP 상태, 사용자 안내 문구). 원인을 모르면 (502, None)."""
    msg = str(e)
    if "RESOURCE_EXHAUSTED" in msg:
        return 429, "Gemini 무료 사용량 한도에 걸렸어요. 1분쯤 뒤에 다시 시도하세요"
    if any(k in msg for k in ("UNAVAILABLE", "503", "504", "DEADLINE", "high demand", "imed out")):
        return 503, "Gemini 서버가 혼잡해서 답변을 못 받았어요. 잠시 뒤에 다시 시도하세요"
    return 502, None


def text_of(msg):
    """AIMessage.content가 문자열이 아니라 파트 목록으로 올 때도 텍스트만 꺼낸다."""
    content = msg.content
    if isinstance(content, str):
        return content
    return "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in content)
