"""The languages a thought can be carried into: the 11 that Mayura and Bulbul share."""

NAMES = {
    "en-IN": "English",
    "hi-IN": "हिन्दी",
    "bn-IN": "বাংলা",
    "gu-IN": "ગુજરાતી",
    "kn-IN": "ಕನ್ನಡ",
    "ml-IN": "മലയാളം",
    "mr-IN": "मराठी",
    "od-IN": "ଓଡ଼ିଆ",
    "pa-IN": "ਪੰਜਾਬੀ",
    "ta-IN": "தமிழ்",
    "te-IN": "తెలుగు",
}

# First and last code point of each script. Devanagari is shared, so it is handled below.
_SCRIPTS = {
    "bn-IN": (0x0980, 0x09FF),
    "pa-IN": (0x0A00, 0x0A7F),
    "gu-IN": (0x0A80, 0x0AFF),
    "od-IN": (0x0B00, 0x0B7F),
    "ta-IN": (0x0B80, 0x0BFF),
    "te-IN": (0x0C00, 0x0C7F),
    "kn-IN": (0x0C80, 0x0CFF),
    "ml-IN": (0x0D00, 0x0D7F),
}


def normalise(code: str | None) -> str | None:
    """Turn "hi", "hi_IN" or "or-IN" into a Sarvam code. None if it cannot be carried."""
    if not code:
        return None
    base = code.replace("_", "-").split("-")[0].lower()
    base = {"or": "od"}.get(base, base)
    full = f"{base}-IN"
    return full if full in NAMES else None


def language_of_script(text: str, target: str) -> str | None:
    """Read the language from the script. None for Latin letters, which may be Hinglish.

    Hindi and Marathi share Devanagari, so the reader's own language breaks the tie.
    """
    counts: dict[str, int] = {}
    for char in text:
        point = ord(char)
        if 0x0900 <= point <= 0x097F:
            code = "mr-IN" if target == "mr-IN" else "hi-IN"
        else:
            code = next((c for c, (a, b) in _SCRIPTS.items() if a <= point <= b), None)
            if code is None and char.isalpha():
                code = "latin"
        if code:
            counts[code] = counts.get(code, 0) + 1
    if not counts:
        return None
    best = max(counts, key=counts.__getitem__)
    return None if best == "latin" else best
