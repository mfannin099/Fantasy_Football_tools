"""Showing where the numbered scripts are when they run in the terminal."""

import time
from collections.abc import Iterator
from contextlib import contextmanager

STEPS = 8


@contextmanager
def step(number: int, title: str) -> Iterator[None]:
    """Says which step is running, then how long it took or that it stopped."""
    label = f"[Step {number} of {STEPS}]"
    print(f"\n{label} {title}...", flush=True)
    start = time.perf_counter()
    try:
        yield
    except BaseException:
        took = time.perf_counter() - start
        print(f"\n{label} STOPPED after {took:.0f}s. The reason is below.", flush=True)
        raise
    print(f"{label} Done in {time.perf_counter() - start:.0f}s", flush=True)
