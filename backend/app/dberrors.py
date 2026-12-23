"""Classify database errors. No engine or session here, so both the platform and the read-only AI CEO use it."""
from __future__ import annotations

_CONN_CODES = ("08", "57P")  # SQLSTATE classes: connection exception, operator intervention (server shutting down)


def is_connection_error(e: BaseException) -> bool:
    """True when the database could not be reached (server down, restarting, network), not a bug in a query."""
    from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError
    if isinstance(e, DBAPIError) and e.connection_invalidated:
        return True
    if isinstance(e, InterfaceError):
        return True
    orig = getattr(e, "orig", None)
    if isinstance(e, OperationalError):
        # SQLite raises OperationalError for "no such table" and similar bugs; only "unable to open" means unreachable
        return "sqlite" not in type(orig).__module__ or "unable to open" in str(orig)
    code = ""
    if orig is not None and getattr(orig, "args", None) and isinstance(orig.args[0], dict):
        code = str(orig.args[0].get("C", ""))  # pg8000 error fields
    return code.startswith(_CONN_CODES)
