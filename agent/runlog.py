"""Agent 실행 로그: 실행마다 logs/agent.jsonl에 한 줄."""
import json
import logging
import threading
from datetime import datetime
from pathlib import Path

LOG_FILE = Path(__file__).resolve().parent.parent / "logs" / "agent.jsonl"
LOG_STR_MAX = 300  # 요청·도구 입력 문자열을 남기는 최대 길이 (최종 답변은 전부)
_lock = threading.Lock()


def short(v):
    if isinstance(v, str) and len(v) > LOG_STR_MAX:
        return v[:LOG_STR_MAX] + f"…(+{len(v) - LOG_STR_MAX}자)"
    if isinstance(v, dict):
        return {k: short(x) for k, x in v.items()}
    if isinstance(v, list):
        return [short(x) for x in v]
    return v


def write(run_id, mode, request, request_type, calls, answer, total_ms, models, error=None):
    rec = {
        "time": datetime.now().isoformat(timespec="seconds"), "run_id": run_id, "mode": mode,
        "request": short(request), "request_type": request_type,
        "calls": [{k: short(c[k]) for k in ("step", "tool", "input", "ok", "blocked", "ms", "error")} for c in calls],
        "answer": answer, "total_ms": total_ms, "model": models, "error": error,
    }
    try:
        with _lock:
            LOG_FILE.parent.mkdir(exist_ok=True)
            with LOG_FILE.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:
        logging.exception("Agent 로그 기록 실패")
