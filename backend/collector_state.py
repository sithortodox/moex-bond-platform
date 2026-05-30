import threading

collector_status = {
    "running": False,
    "task": None,
    "started_at": None,
    "progress": "",
    "last_error": None,
}
collector_lock = threading.Lock()
