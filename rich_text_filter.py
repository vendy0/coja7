"""
Filtre Jinja `rich_text` : affiche le contenu écrit avec l'éditeur Quill.

- Contenu HTML (écrit avec l'éditeur) : nettoyé avec nh3 en ne gardant que
  les balises autorisées ci-dessous. Tout le reste (script, onclick, liens
  javascript:, iframes...) est supprimé.
- Ancien contenu en texte simple (paragraphes séparés par une ligne vide) :
  échappé puis transformé en <p>, comme avant.

Installation :
    pip install nh3
    pip freeze | grep -i nh3      -> ajoute cette ligne à requirements.txt

Enregistrement (à côté de ton filtre date_fr) :
    from rich_text_filter import rich_text
    app.add_template_filter(rich_text, "rich_text")

Dans les templates, à la place de la boucle sur split('\\n\\n') :
    <div class="body-text">{{ note.content | rich_text }}</div>
"""
import re

import nh3
from markupsafe import Markup, escape

# Ce que l'éditeur peut produire : titres 2 et 3, gras, italique, souligné,
# listes (Quill 2 écrit les puces en <ol> + data-list), retraits (classes
# ql-indent-N), citation, lien.
_TAGS = {"p", "br", "strong", "em", "u", "h2", "h3", "ul", "ol", "li", "blockquote", "a"}
_ATTRS = {"a": {"href"}, "li": {"data-list"}}
_CLASSES = {"li": {"ql-indent-%d" % i for i in range(1, 9)}}
_SCHEMES = {"http", "https", "mailto"}

# Vrai si le texte contient de vraies balises HTML (et pas juste un "<" isolé)
_LOOKS_LIKE_HTML = re.compile(
    r"<\s*/?\s*(p|br|h[1-6]|ul|ol|li|strong|em|u|blockquote|a|div|span)\b", re.I
)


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
        return Markup(cleaned)

    # Ancien contenu : texte simple, paragraphes séparés par une ligne vide
    parts = []
    for paragraph in re.split(r"\n\s*\n", raw):
        paragraph = paragraph.strip()
        if paragraph:
            parts.append("<p>%s</p>" % str(escape(paragraph)).replace("\n", "<br>"))
    return Markup("".join(parts))