import re
import nh3
from markupsafe import Markup, escape

_TAGS = {"p", "br", "strong", "em", "u", "h2", "h3", "ul", "ol", "li", "blockquote", "a"}
_ATTRS = {"a": {"href"}, "li": {"data-list"}}
_CLASSES = {"li": {"ql-indent-%d" % i for i in range(1, 9)}}
_SCHEMES = {"http", "https", "mailto"}

_LOOKS_LIKE_HTML = re.compile(
    r"<\s*/?\s*(p|br|h[1-6]|ul|ol|li|strong|em|u|blockquote|a|div|span)\b", re.I
)

# Style appliqué à tout le contenu (hors nettoyage nh3, donc non filtré)
_WRAPPER = '<div style="text-align: justify; hyphens: auto;">%s</div>'


def _wrap(html):
    return Markup(_WRAPPER % html)


def rich_text(value):
    raw = (value or "").replace("\r\n", "\n").strip()
    if not raw:
        return Markup("")

    if _LOOKS_LIKE_HTML.search(raw):
        cleaned = nh3.clean(
            raw,
            tags=_TAGS,
            attributes=_ATTRS,
            allowed_classes=_CLASSES,
            url_schemes=_SCHEMES,
        )
        return _wrap(cleaned)

    parts = []
    for paragraph in re.split(r"\n\s*\n", raw):
        paragraph = paragraph.strip()
        if paragraph:
            parts.append("<p>%s</p>" % str(escape(paragraph)).replace("\n", "<br>"))
    return _wrap("".join(parts))