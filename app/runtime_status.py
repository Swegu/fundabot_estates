import threading
from datetime import datetime, timezone

_lock = threading.Lock()
_states = {}


def _state(chat_id):
    return _states.setdefault(str(chat_id), {
        "funda_ok": None,
        "last_success": None,
        "next_run": None,
        "last_error": None,
        "failures": 0,
        "result_count": None,
    })


def mark_success(chat_id, next_run, result_count):
    with _lock:
        state = _state(chat_id)
        state.update({
            "funda_ok": True,
            "last_success": datetime.now(timezone.utc),
            "next_run": next_run,
            "last_error": None,
            "failures": 0,
            "result_count": result_count,
        })


def mark_failure(chat_id, next_run, error, failures):
    with _lock:
        state = _state(chat_id)
        state.update({
            "funda_ok": False,
            "next_run": next_run,
            "last_error": str(error),
            "failures": failures,
        })


def get(chat_id):
    with _lock:
        return dict(_state(chat_id))
