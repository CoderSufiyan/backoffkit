import time
import random
import asyncio
import inspect
import functools
from typing import Any, Callable, Optional, Sequence, Tuple, Type, Union


class RetryError(Exception):
    """Raised when all retry attempts are exhausted."""

    def __init__(self, attempts: int, last_exception: Exception):
        self.attempts = attempts
        self.last_exception = last_exception
        super().__init__(
            f"Failed after {attempts} attempt(s). "
            f"Last error: {type(last_exception).__name__}: {last_exception}"
        )


def retry(
    times: int = 3,
    delay: float = 1.0,
    backoff: str = "exponential",
    jitter: bool = True,
    max_delay: float = 60.0,
    on: Optional[Sequence[Type[Exception]]] = None,
    on_retry: Optional[Callable[[int, Exception], None]] = None,
):
    """
    Decorator to retry a function on failure. Works with both sync and async functions.

    Args:
        times:      Total number of attempts (default: 3)
        delay:      Initial delay in seconds (default: 1.0)
        backoff:    Strategy — "fixed", "linear", or "exponential" (default: "exponential")
        jitter:     Add random noise to delay to avoid thundering herd (default: True)
        max_delay:  Maximum delay cap in seconds (default: 60.0)
        on:         List of exception types to retry on (default: all exceptions)
        on_retry:   Callback called before each retry with (attempt, exception)

    Examples:
        @retry(times=3, backoff="exponential")
        def call_api(): ...

        @retry(times=5, delay=2.0, on=[ConnectionError, TimeoutError])
        async def fetch_data(): ...

        @retry(times=3, on_retry=lambda n, e: print(f"Retry {n}: {e}"))
        def unstable(): ...
    """
    exceptions = tuple(on) if on else (Exception,)

    def decorator(func: Callable) -> Callable:
        if inspect.iscoroutinefunction(func):
            @functools.wraps(func)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                last_exc: Optional[Exception] = None
                for attempt in range(1, times + 1):
                    try:
                        return await func(*args, **kwargs)
                    except exceptions as exc:
                        last_exc = exc
                        if attempt == times:
                            break
                        wait = _calc_delay(delay, backoff, attempt, max_delay, jitter)
                        if on_retry:
                            on_retry(attempt, exc)
                        await asyncio.sleep(wait)
                raise RetryError(times, last_exc)

            return async_wrapper

        @functools.wraps(func)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            last_exc: Optional[Exception] = None
            for attempt in range(1, times + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as exc:
                    last_exc = exc
                    if attempt == times:
                        break
                    wait = _calc_delay(delay, backoff, attempt, max_delay, jitter)
                    if on_retry:
                        on_retry(attempt, exc)
                    time.sleep(wait)
            raise RetryError(times, last_exc)

        return sync_wrapper

    return decorator


def _calc_delay(
    delay: float,
    backoff: str,
    attempt: int,
    max_delay: float,
    jitter: bool,
) -> float:
    if backoff == "fixed":
        wait = delay
    elif backoff == "linear":
        wait = delay * attempt
    elif backoff == "exponential":
        wait = delay * (2 ** (attempt - 1))
    else:
        raise ValueError(
            f"Unknown backoff strategy: {backoff!r}. "
            "Choose from: 'fixed', 'linear', 'exponential'."
        )

    if jitter:
        wait += random.uniform(0, wait * 0.1)

    return min(wait, max_delay)
