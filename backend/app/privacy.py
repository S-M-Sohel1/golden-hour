"""Keeps phone numbers out of everything we store or log."""
import logging
import re
from typing import Any

# Bangladeshi mobile numbers, in English or Bangla digits, also partly masked ones.
PHONE = re.compile(r"(?<![\w-])(?:\+?(?:88|৮৮))?[-\s]?(?:0|০)(?:1|১)[\dXx]{3}[-\s]?[\dXx]{3}[-\s]?[\dXx]{3}(?![\w])")
HIDDEN = "[phone hidden]"


def hide_phones(value: Any) -> Any:
    """Return the same data with every phone number replaced, at any depth."""
    if isinstance(value, str):
        return PHONE.sub(HIDDEN, value)
    if isinstance(value, dict):
        return {key: HIDDEN if key == "phone" else hide_phones(item) for key, item in value.items()}
    if isinstance(value, list):
        return [hide_phones(item) for item in value]
    return value


class PrivateFormatter(logging.Formatter):
    """Formats first and hides afterwards, so tracebacks are covered too."""

    def format(self, record: logging.LogRecord) -> str:
        return hide_phones(super().format(record))


def configure_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(PrivateFormatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
    for noisy in ("httpx", "httpcore"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
