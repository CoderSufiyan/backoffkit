import asyncio
import pytest
from unittest.mock import MagicMock
from backoffkit import retry, RetryError


# --- Helpers ---

def make_flaky(fail_times: int, exc=ValueError):
    """Returns a function that fails `fail_times` times then succeeds."""
    calls = {"count": 0}

    def fn():
        calls["count"] += 1
        if calls["count"] <= fail_times:
            raise exc("flaky error")
        return "ok"

    return fn


# --- Basic retry ---

class TestRetryBasic:
    def test_succeeds_on_first_try(self):
        @retry(times=3, delay=0)
        def fn():
            return "ok"

        assert fn() == "ok"

    def test_succeeds_after_failures(self):
        fn = make_flaky(2)
        decorated = retry(times=3, delay=0)(fn)
        assert decorated() == "ok"

    def test_raises_retry_error_after_all_attempts(self):
        @retry(times=3, delay=0)
        def fn():
            raise ValueError("always fails")

        with pytest.raises(RetryError) as exc:
            fn()
        assert exc.value.attempts == 3
        assert isinstance(exc.value.last_exception, ValueError)

    def test_retry_error_message(self):
        @retry(times=2, delay=0)
        def fn():
            raise RuntimeError("boom")

        with pytest.raises(RetryError) as exc:
            fn()
        assert "2 attempt(s)" in str(exc.value)
        assert "RuntimeError" in str(exc.value)

    def test_preserves_function_name(self):
        @retry(times=3, delay=0)
        def my_function():
            pass

        assert my_function.__name__ == "my_function"


# --- Exception filtering ---

class TestExceptionFiltering:
    def test_retries_on_specified_exception(self):
        calls = {"count": 0}

        @retry(times=3, delay=0, on=[ValueError])
        def fn():
            calls["count"] += 1
            if calls["count"] < 3:
                raise ValueError("retry me")
            return "ok"

        assert fn() == "ok"
        assert calls["count"] == 3

    def test_does_not_retry_unspecified_exception(self):
        @retry(times=3, delay=0, on=[ValueError])
        def fn():
            raise TypeError("don't retry me")

        with pytest.raises(TypeError):
            fn()

    def test_retries_on_multiple_exception_types(self):
        calls = {"count": 0}

        @retry(times=3, delay=0, on=[ValueError, ConnectionError])
        def fn():
            calls["count"] += 1
            if calls["count"] == 1:
                raise ValueError("first")
            if calls["count"] == 2:
                raise ConnectionError("second")
            return "ok"

        assert fn() == "ok"


# --- Backoff strategies ---

class TestBackoffStrategies:
    def test_fixed_backoff(self):
        from backoffkit.core import _calc_delay
        assert _calc_delay(1.0, "fixed", 1, 60, False) == 1.0
        assert _calc_delay(1.0, "fixed", 2, 60, False) == 1.0
        assert _calc_delay(1.0, "fixed", 3, 60, False) == 1.0

    def test_linear_backoff(self):
        from backoffkit.core import _calc_delay
        assert _calc_delay(1.0, "linear", 1, 60, False) == 1.0
        assert _calc_delay(1.0, "linear", 2, 60, False) == 2.0
        assert _calc_delay(1.0, "linear", 3, 60, False) == 3.0

    def test_exponential_backoff(self):
        from backoffkit.core import _calc_delay
        assert _calc_delay(1.0, "exponential", 1, 60, False) == 1.0
        assert _calc_delay(1.0, "exponential", 2, 60, False) == 2.0
        assert _calc_delay(1.0, "exponential", 3, 60, False) == 4.0

    def test_max_delay_cap(self):
        from backoffkit.core import _calc_delay
        assert _calc_delay(1.0, "exponential", 10, 5.0, False) == 5.0

    def test_invalid_backoff_raises(self):
        from backoffkit.core import _calc_delay
        with pytest.raises(ValueError, match="Unknown backoff strategy"):
            _calc_delay(1.0, "invalid", 1, 60, False)

    def test_jitter_adds_noise(self):
        from backoffkit.core import _calc_delay
        results = {_calc_delay(1.0, "fixed", 1, 60, True) for _ in range(20)}
        assert len(results) > 1


# --- on_retry callback ---

class TestOnRetryCallback:
    def test_callback_called_on_each_retry(self):
        callback = MagicMock()
        calls = {"count": 0}

        @retry(times=3, delay=0, on_retry=callback)
        def fn():
            calls["count"] += 1
            if calls["count"] < 3:
                raise ValueError("fail")
            return "ok"

        fn()
        assert callback.call_count == 2

    def test_callback_receives_attempt_and_exception(self):
        received = []

        @retry(times=3, delay=0, on_retry=lambda n, e: received.append((n, e)))
        def fn():
            raise ValueError("oops")

        with pytest.raises(RetryError):
            fn()

        assert received[0][0] == 1
        assert isinstance(received[0][1], ValueError)


# --- Async support ---

class TestAsyncRetry:
    def test_async_succeeds_on_first_try(self):
        @retry(times=3, delay=0)
        async def fn():
            return "ok"

        assert asyncio.run(fn()) == "ok"

    def test_async_retries_on_failure(self):
        calls = {"count": 0}

        @retry(times=3, delay=0)
        async def fn():
            calls["count"] += 1
            if calls["count"] < 3:
                raise ValueError("fail")
            return "ok"

        assert asyncio.run(fn()) == "ok"
        assert calls["count"] == 3

    def test_async_raises_retry_error(self):
        @retry(times=2, delay=0)
        async def fn():
            raise RuntimeError("always fails")

        with pytest.raises(RetryError):
            asyncio.run(fn())
