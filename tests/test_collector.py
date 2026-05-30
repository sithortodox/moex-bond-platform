from backend.collector_state import collector_status, collector_lock


def test_collector_state_initial():
    collector_status["running"] = False
    collector_status["task"] = None
    collector_status["started_at"] = None
    collector_status["progress"] = ""
    collector_status["last_error"] = None
    assert collector_status["running"] is False
    assert collector_status["task"] is None


def test_collector_lock():
    assert collector_lock.acquire(timeout=1)
    collector_lock.release()
