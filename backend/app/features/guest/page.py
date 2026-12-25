"""The HTML behind /g/{token}: the built guest page, plus the tags WhatsApp reads."""

from html import escape
from pathlib import Path

from .wording import Preview

SLOT = "<!--preview-->"


def render(template: Path, preview: Preview, public_url: str) -> str:
    image = f"{public_url.rstrip('/')}/preview.png"
    tags = {
        "og:type": "website",
        "og:site_name": "AI Atlas",
        "og:title": preview.title,
        "og:description": preview.description,
        "og:image": image,
        "og:image:width": "1200",
        "og:image:height": "630",
    }
    head = f"<title>{escape(preview.title)}</title>" + "".join(
        f'<meta property="{name}" content="{escape(value)}">' for name, value in tags.items()
    )
    html = template.read_text(encoding="utf-8")
    return html.replace('lang="en"', f'lang="{preview.language}"', 1).replace(SLOT, head, 1)
