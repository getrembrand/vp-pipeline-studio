"""Shared type for long-running calls that report progress."""

from collections.abc import Awaitable, Callable

# Called with a fraction between 0 and 1 and a short human-readable message.
ProgressCallback = Callable[[float, str], Awaitable[None]]
