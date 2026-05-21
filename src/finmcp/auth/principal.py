"""The authenticated principal and its request-scoped context."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar, Token
from dataclasses import dataclass


@dataclass(frozen=True)
class Principal:
    """An authenticated caller and the RBAC scopes granted to it."""

    subject: str
    role: str
    scopes: frozenset[str]

    def has_scope(self, scope: str) -> bool:
        """Return True if this principal holds ``scope``."""
        return scope in self.scopes


# Request-scoped current principal. Set by the auth middleware (HTTP) or by the
# agent tool gateway, and read by RBAC checks deep in the call stack.
_current_principal: ContextVar[Principal | None] = ContextVar("current_principal", default=None)


def get_current_principal() -> Principal | None:
    """Return the principal bound to the current context, if any."""
    return _current_principal.get()


def set_current_principal(principal: Principal | None) -> Token:
    """Bind ``principal`` to the current context; returns a reset token."""
    return _current_principal.set(principal)


def reset_current_principal(token: Token) -> None:
    """Restore the principal context using a token from :func:`set_current_principal`."""
    _current_principal.reset(token)


@contextmanager
def principal_context(principal: Principal | None) -> Iterator[Principal | None]:
    """Context manager that binds ``principal`` for the duration of the block."""
    token = set_current_principal(principal)
    try:
        yield principal
    finally:
        reset_current_principal(token)
