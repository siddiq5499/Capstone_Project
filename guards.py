from collections import deque
import re
import pandas as pd


def guard(text):
    if not text.strip():
        return "empty"
    if len(text) > 300:
        return "too_long"
    blocked = (
        "ignore your rules",
        "ignore instructions",
        "system prompt",
        "ignore previous",
    )
    if any(word in text.lower() for word in blocked):
        return "blocked_keyword"
    if re.search(r"(.)\1{7,}", text, re.DOTALL):
        return "repeated_chars"
    return "allow"


class RateLimiter:
    def __init__(self, max_calls=10, window_seconds=60):
        self.max_calls = max_calls
        self.window_seconds = window_seconds
        self.calls = deque()

    def allow(self, timestamp):
        while self.calls and self.calls[0] <= timestamp - self.window_seconds:
            self.calls.popleft()
        if len(self.calls) >= self.max_calls:
            return False
        self.calls.append(timestamp)
        return True


if __name__ == "__main__":
    tests = pd.read_csv("data/guard_tests.csv", keep_default_na=False)
    tests["got"] = tests.text.map(guard)
    tests["pass"] = tests.expected == tests.got
    tests.drop(columns="text").to_csv("outputs/guard_results.csv", index=False)
    limiter = RateLimiter()
    timestamps = [*range(12), 59, 60, 61, 70]
    pd.DataFrame(
        [(i, t, limiter.allow(t)) for i, t in enumerate(timestamps)],
        columns=["index", "timestamp", "allowed"],
    ).to_csv("outputs/rate_limit_results.csv", index=False)
