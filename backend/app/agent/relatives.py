"""Relatives whose words differ by one sound. The AI once took दादाजी (grandfather) for Dadi
(grandmother), and a message to the wrong grandparent is the worst mistake this app can make."""

import re

_SAME = [
    {"dada", "दादा"},
    {"dadi", "दादी"},
    {"nana", "नाना"},
    {"nani", "नानी"},
    {"chacha", "chachu", "चाचा", "चाचू"},
    {"chachi", "चाची"},
    {"mama", "mamu", "मामा", "मामू"},
    {"mami", "मामी"},
    {"mausa", "मौसा"},
    {"mausi", "masi", "मौसी", "मासी"},
    {"tau", "taya", "ताऊ", "ताया"},
    {"tai", "ताई"},
]


def are_different(said: str, nickname: str) -> bool:
    """True when both are words for relatives, and not for the same one."""
    one, other = _relative(said), _relative(nickname)
    return one is not None and other is not None and one != other


def is_someone_else(said: str, nickname: str) -> bool:
    """True when they said a word for a relative, and this person is not that relative."""
    return _relative(said) is not None and _relative(said) != _relative(nickname)


def _relative(name: str) -> int | None:
    # "Dada ji", "Dadaji" and "दादाजी" are all Dada.
    word = re.sub(r"[\s-]*(ji|जी)$", "", name.strip().casefold())
    return next((number for number, words in enumerate(_SAME) if word in words), None)
