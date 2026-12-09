from datetime import UTC, datetime

from app import runtime_status


def test_runtime_status_tracks_success_and_failure():
    chat_id = "status-test-chat"
    initial = runtime_status.get(chat_id)
    assert initial["funda_ok"] is None
    assert initial["failures"] == 0

    next_run = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    runtime_status.mark_failure(chat_id, next_run, RuntimeError("blocked"), failures=2)
    failed = runtime_status.get(chat_id)
    assert failed["funda_ok"] is False
    assert failed["failures"] == 2
    assert failed["last_error"] == "blocked"
    assert failed["next_run"] == next_run

    runtime_status.mark_success(chat_id, next_run, result_count=4)
    ok = runtime_status.get(chat_id)
    assert ok["funda_ok"] is True
    assert ok["failures"] == 0
    assert ok["last_error"] is None
    assert ok["result_count"] == 4
    assert ok["last_success"] is not None
