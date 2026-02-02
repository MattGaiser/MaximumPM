"""Retry utilities for handling transient failures."""

from __future__ import annotations

import functools
import random
import time
from typing import Any, Callable, Sequence, Type, TypeVar

from ..logging_config import get_logger

logger = get_logger(__name__)

T = TypeVar("T")


class RetryExhausted(Exception):
    """Raised when all retry attempts have been exhausted."""

    def __init__(self, message: str, last_exception: Exception | None = None):
        super().__init__(message)
        self.last_exception = last_exception


def retry(
    max_attempts: int = 3,
    delay: float = 1.0,
    backoff: float = 2.0,
    max_delay: float = 60.0,
    jitter: bool = True,
    exceptions: Sequence[Type[Exception]] = (Exception,),
    on_retry: Callable[[Exception, int], None] | None = None,
) -> Callable[[Callable[..., T]], Callable[..., T]]:
    """
    Decorator for retrying a function with exponential backoff.

    Args:
        max_attempts: Maximum number of attempts (including first try)
        delay: Initial delay between retries in seconds
        backoff: Multiplier for delay after each retry
        max_delay: Maximum delay between retries
        jitter: Add random jitter to prevent thundering herd
        exceptions: Tuple of exception types to catch and retry
        on_retry: Optional callback called on each retry with (exception, attempt_number)

    Returns:
        Decorated function that will retry on failure

    Example:
        @retry(max_attempts=3, delay=1.0, exceptions=(APIError, TimeoutError))
        def call_api():
            return api.request()
    """

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> T:
            last_exception: Exception | None = None
            current_delay = delay

            for attempt in range(1, max_attempts + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    last_exception = e

                    if attempt == max_attempts:
                        logger.error(
                            f"{func.__name__} failed after {max_attempts} attempts: {e}"
                        )
                        raise RetryExhausted(
                            f"Failed after {max_attempts} attempts",
                            last_exception=e,
                        ) from e

                    # Calculate sleep time with optional jitter
                    sleep_time = min(current_delay, max_delay)
                    if jitter:
                        sleep_time = sleep_time * (0.5 + random.random())

                    logger.warning(
                        f"{func.__name__} failed (attempt {attempt}/{max_attempts}): {e}. "
                        f"Retrying in {sleep_time:.1f}s..."
                    )

                    if on_retry:
                        on_retry(e, attempt)

                    time.sleep(sleep_time)
                    current_delay *= backoff

            # Should never reach here, but satisfy type checker
            raise RetryExhausted(
                f"Failed after {max_attempts} attempts",
                last_exception=last_exception,
            )

        return wrapper

    return decorator


def retry_with_result(
    max_attempts: int = 3,
    delay: float = 1.0,
    backoff: float = 2.0,
    should_retry: Callable[[Any], bool] | None = None,
) -> Callable[[Callable[..., T]], Callable[..., T | None]]:
    """
    Decorator for retrying based on result value, not just exceptions.

    Args:
        max_attempts: Maximum number of attempts
        delay: Initial delay between retries
        backoff: Multiplier for delay
        should_retry: Function that returns True if result should trigger retry

    Example:
        @retry_with_result(should_retry=lambda r: r is None or r.get('error'))
        def fetch_data():
            return api.get_data()
    """

    def decorator(func: Callable[..., T]) -> Callable[..., T | None]:
        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> T | None:
            current_delay = delay

            for attempt in range(1, max_attempts + 1):
                try:
                    result = func(*args, **kwargs)

                    if should_retry and should_retry(result):
                        if attempt == max_attempts:
                            logger.warning(
                                f"{func.__name__} returned retry-worthy result after "
                                f"{max_attempts} attempts"
                            )
                            return result

                        logger.info(
                            f"{func.__name__} result triggered retry "
                            f"(attempt {attempt}/{max_attempts})"
                        )
                        time.sleep(current_delay)
                        current_delay *= backoff
                        continue

                    return result

                except Exception as e:
                    if attempt == max_attempts:
                        logger.error(f"{func.__name__} failed: {e}")
                        raise
                    logger.warning(f"{func.__name__} error, retrying: {e}")
                    time.sleep(current_delay)
                    current_delay *= backoff

            return None

        return wrapper

    return decorator
