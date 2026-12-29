"""Keep API keys and other submitted secrets out of user-visible error messages."""
from __future__ import annotations

from urllib.parse import quote, quote_plus


def redact(text: str, secret: str) -> str:
    """Replace an exact nonempty secret and its URL-encoded forms with ***."""
    if not text or not secret:
        return text
    variants = {secret, quote(secret, safe=""), quote_plus(secret)}
    result = text
    for variant in sorted((value for value in variants if value), key=len, reverse=True):
        result = result.replace(variant, "***")
    return result
