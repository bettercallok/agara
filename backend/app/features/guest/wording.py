"""The few words that WhatsApp shows before the guest page opens."""

from dataclasses import dataclass

from app.features.thoughts.models import Kind
from app.voice.context import Person


@dataclass(frozen=True)
class Preview:
    language: str
    title: str
    description: str


_TITLE = {"hi": "{nickname}, {name} ने आपके लिए कुछ भेजा है", "en": "{nickname}, something from {name}"}
_ACTION: dict[str, dict[Kind, str]] = {
    "hi": {
        "voice": "सुनने के लिए छुएँ।",
        "photo": "देखने के लिए छुएँ।",
        "text": "पढ़ने के लिए छुएँ।",
    },
    "en": {"voice": "Tap to listen.", "photo": "Tap to see.", "text": "Tap to read."},
}
_NO_APP = {"hi": "कोई ऐप नहीं चाहिए।", "en": "No app needed."}
_SHARE = {"hi": "{nickname}, यह आपके लिए है 💙", "en": "{nickname}, this is for you 💙"}

# For a link that no longer works, so the preview gives nothing away.
CLOSED = Preview("en", "AI Atlas", "Small thoughts between people who love each other.")


def _interface(language: str) -> str:
    return "hi" if language == "hi-IN" else "en"


def share_message(person: Person, url: str) -> str:
    return f"{_SHARE[_interface(person.language)].format(nickname=person.nickname)}\n{url}"


def preview(sender_name: str, nickname: str, language: str, kind: Kind) -> Preview:
    """Says who it is from and never what was said: a preview shows on a locked phone."""
    code = _interface(language)
    return Preview(
        language=code,
        title=_TITLE[code].format(nickname=nickname, name=sender_name),
        description=f"{_ACTION[code][kind]} {_NO_APP[code]}",
    )
