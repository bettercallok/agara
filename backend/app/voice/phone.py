"""Phone numbers in the one form that `tel:` and wa.me links both understand."""

import re

_INTERNATIONAL = re.compile(r"\+[1-9]\d{7,14}")


def international(number: str | None) -> str | None:
    """Turn "+91 98765 43210" into "+919876543210". None if it could ring the wrong person.

    A number without its country code is refused, not guessed.
    """
    tidy = re.sub(r"[\s().-]", "", number or "")
    return tidy if _INTERNATIONAL.fullmatch(tidy) else None
