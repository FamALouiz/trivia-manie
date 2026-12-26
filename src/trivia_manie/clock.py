import time


def epoch_ms() -> int:
    """Return wall-clock milliseconds for persistent match deadlines."""
    return time.time_ns() // 1_000_000
