"""Keeps the keys inside links out of the server's own log of requests."""

import logging
import re

# /g/<token>, /v1/guest/<token> and signed file links: each one opens something private.
_SECRETS = re.compile(r"(/g/|/v1/guest/)[^/?\s]+|(/v1/files/)\S+")


def hide_secrets(text: str) -> str:
    return _SECRETS.sub(lambda match: f"{match[1] or match[2]}***", text)


class _HideLinkKeys(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(
                hide_secrets(arg) if isinstance(arg, str) else arg for arg in record.args
            )
        return True


def install_log_filter() -> None:
    access_log = logging.getLogger("uvicorn.access")
    if not any(isinstance(existing, _HideLinkKeys) for existing in access_log.filters):
        access_log.addFilter(_HideLinkKeys())
