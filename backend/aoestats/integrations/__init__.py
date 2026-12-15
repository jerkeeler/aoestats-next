import logging
from contextlib import contextmanager


@contextmanager
def private_request(message):
    # The worker and standalone tools can run under different root log levels.
    # HTTPX logs URLs at INFO and httpcore traces requests at DEBUG.
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
    # Third-party exceptions can embed full URLs, headers and response bodies.
    try:
        yield
    except Exception:  # noqa: BLE001 - includes provider-specific exceptions
        raise RuntimeError(message) from None
