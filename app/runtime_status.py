from threading import Lock

_lock = Lock()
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


def update(chat_id, **values):
    with _lock:
        _state(chat_id).update(values)


def mark_success(chat_id, next_run, result_count):
    update(
        chat_id,
        funda_ok=True,
        last_success=__import__("datetime").datetime.now(__import__("datetime").timezone.utc),
        next_run=next_run,
        last_error=None,
        failures=0,
        result_count=result_count,
    )


def mark_failure(chat_id, next_run, error, failures):
    update(
        chat_id,
        funda_ok=False,
        next_run=next_run,
        last_error=str(error),
        failures=failures,
    )


def get(chat_id):
    with _lock:
        return dict(_state(chat_id))
