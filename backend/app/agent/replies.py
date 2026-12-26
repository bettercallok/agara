"""A plain yes or no to what the agent just proposed. No AI, so a yes is never guessed."""

import re

_YES = {
    "yes", "yeah", "yep", "yup", "ok", "okay", "sure", "haan", "han", "haa", "ha", "ji", "theek",
    "thik", "हाँ", "हां", "जी", "ठीक",
}  # fmt: skip
_NO = {
    "no", "nope", "nah", "nahi", "nahin", "mat", "cancel", "leave", "rehne", "नहीं", "मत", "रहने",
}  # fmt: skip
# Words that may stand next to a yes or a no without changing it.
_ALSO = {
    "please", "do", "it", "that", "go", "ahead", "send", "thanks", "thank", "you", "hai", "bhej",
    "kar", "karo", "karna", "de", "dijiye", "है", "भेज", "कर", "करो", "दो", "दीजिए", "ना", "na",
}  # fmt: skip


def is_yes(said: str) -> bool:
    words = _words(said)
    return bool(words & _YES) and words <= _YES | _ALSO


def is_no(said: str) -> bool:
    words = _words(said)
    return bool(words & _NO) and words <= _NO | _ALSO


def _words(said: str) -> set[str]:
    return set(re.split(r"[\s.,!?;:'\"“”‘’()।…-]+", said.casefold())) - {""}
