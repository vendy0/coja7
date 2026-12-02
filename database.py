from flask import url_for
from connexion import supabase
from collections import Counter

CONTENT_TABLE_MAP = {
    "event": "events",
    "sermon": "sermons",
    "communication": "communications",
    "rubric": "rubrics",
}

def get_recent_items(limit=9, offset=0):
    items = []
    
    # On doit récupérer le cumul (offset + limit) de chaque table pour 
    # garantir un tri chronologique global parfait.
    fetch_limit = offset + limit

    # 1. Sermons
    for s in supabase.table("sermons").select("id,title,published_at").order("published_at", desc=True).limit(fetch_limit).execute().data:
        items.append({
            "type": "sermon", "title": s["title"], "date": s["published_at"],
            "url": url_for("emissions.sermon_detail", sermon_id=s["id"]),
            "eyebrow": "Sermon", "tone": "blue",
        })

    # 2. Communications
    for c in supabase.table("communications").select("id,title,department,federation,published_at", ).order("published_at", desc=True).limit(fetch_limit).execute().data:
        items.append({
            "type": "communication", "title": c["title"], "date": c["published_at"],
            "url": url_for("communications.federation_detail", note_id=c["id"], federation=c["federation"]),
            "eyebrow": c["department"] or "Communiqué", "tone": "gold",
        })

    # 3. Rubriques
    for r in supabase.table("rubrics").select("id,title,category,published_at").order("published_at", desc=True).limit(fetch_limit).execute().data:
        items.append({
            "type": "rubric", "title": r["title"], "date": r["published_at"],
            "url": url_for("emissions.rubrics"),
            "eyebrow": r["category"] or "Rubrique", "tone": "green",
        })

    # 4. Événements
    for e in supabase.table("events").select("id,title,description, hero_media_url, start_date").order("start_date", desc=True).limit(fetch_limit).execute().data:
        items.append({
            "type": "event", "title": e["title"], "date": e["start_date"],
            "url": url_for("calendar_event", event_id=e["id"]),
            "eyebrow": "Événement", "tone": "green", "description": e["description"], "hero_media_url": e["hero_media_url"]
        })

    # Tri global de tous les éléments fusionnés, de la date la plus récente à la plus ancienne
    items.sort(key=lambda i: i["date"] or "", reverse=True)
    
    # On isole et retourne uniquement les éléments de la page actuelle
    return items[offset : offset + limit]

    
def fetch_content_item(content_type: str, content_id: str | int) -> dict | None:
    """Récupère les détails d'un contenu spécifique selon son type et son ID."""
    table = CONTENT_TABLE_MAP.get(content_type)
    if not table:
        return None

    res = supabase.table(table).select("*").eq("id", content_id).execute()
    return res.data[0] if res.data else None


def get_featured_content() -> tuple[dict | None, dict | None]:
    """Récupère et catégorise le contenu mis en avant (hero et fédération)."""
    featured_rows = (
        supabase.table("featured_content")
        .select("*")
        .order("display_order", desc=True)
        .limit(2)
        .execute()
        .data
    )

    hero, federation = None, None

    for row in featured_rows:
        content_type = row["content_type"]
        item_data = fetch_content_item(content_type, row["content_id"])
        
        if not item_data:
            continue

        item = {"type": content_type, "data": item_data}

        if hero is None:
            hero = item
        elif content_type == "communication":
            federation = item

    return hero, federation
    
def get_communications_count_by_federation():
    response = (
        supabase.table("communications")
        .select("federation")
        .execute()
    )
    return dict(Counter(row["federation"] for row in response.data))

def get_federation_news(federation, limit=10, offset=0):
    """Récupère les notes d'une fédération, paginées (limit/offset)."""
    return (
        supabase.table("communications")
        .select("id, reference_number, title, department, download_type, federation, published_at")
        .eq("federation", federation)
        .order("published_at", desc=True)
        .range(offset, offset + limit - 1)
        .execute()
        .data
    )
    
def get_federation_detail(federation, note_id):
    return (
        supabase.table("communications")
        .select("*")
        .eq("federation", federation)
        .eq("id", note_id)
        .single()
        .execute()
        .data
    )
    
def get_emissions_count():
    # 1. Sélectionne uniquement la colonne 'federation'
    rubrics = (
        supabase.table("rubrics")
        .select("id", count="exact")
        .execute().count
    )
    sermons = (
        supabase.table("sermons")
        .select("id", count="exact")
        .execute().count
    )
    
    # 2. Compte les occurrences (ex: Counter({'fedchas': 14, 'mipah': 3}))
    return {"rubrics": rubrics, "sermons": sermons}

def get_all_rubrics(limit=9, offset=0):
    """Récupère les rubriques classées par date de publication, paginées (limit/offset)."""
    return (
        supabase.table("rubrics")
        .select("*")
        .order("published_at", desc=True)
        .range(offset, offset + limit - 1)
        .execute()
        .data
    )

def get_all_sermons(limit=10, offset=0):
    """Récupère les sermons classés par date de publication, paginés (limit/offset)."""
    return (
        supabase.table("sermons")
        .select("id, title, subtitle, reference, published_at")
        .order("published_at", desc=True)
        .range(offset, offset + limit - 1)
        .execute()
        .data
    )

def get_sermon_detail(sermon_id):
    """Récupère les détails complets d'un sermon par son ID."""
    return (
        supabase.table("sermons")
        .select("*, event:events(id, title, start_date, location)")
        .eq("id", sermon_id)
        .single()
        .execute()
        .data
    )

def get_rubrics_search_index():
    """Index léger pour la recherche côté client (Fuse.js) — tous les titres, pas de pagination."""
    return (
        supabase.table("rubrics")
        .select("id, title, category, speaker, youtube_id")
        .order("published_at", desc=True)
        .execute()
        .data
    )

def get_sermons_search_index():
    return (
        supabase.table("sermons")
        .select("id, title, subtitle, reference")
        .order("published_at", desc=True)
        .execute()
        .data
    )

def get_galleries_search_index():
    return (
        supabase.table("galleries")
        .select("id, title, department")
        .order("event_date", desc=True)
        .execute()
        .data
    )
    
def get_all_galleries(limit=12, offset=0):
    """Récupère les galeries (avec leurs médias associés pour compter photos/vidéos), paginées (limit/offset)."""
    response = (
        supabase.table("galleries")
        .select("*, media_items(type)")
        .order("event_date", desc=True)
        .range(offset, offset + limit - 1)
        .execute()
    )
    
    galleries = response.data or []
    
    # Calcul du nombre de photos et vidéos par galerie
    for gallery in galleries:
        items = gallery.get("media_items", [])
        gallery["photo_count"] = sum(1 for item in items if item.get("type") == "photo")
        gallery["video_count"] = sum(1 for item in items if item.get("type") == "video")
        
    return galleries

def get_gallery_detail(gallery_id):
    """Récupère une galerie par son UUID ainsi que la liste de tous ses éléments médias ordonnés."""
    gallery = (
        supabase.table("galleries")
        .select("*")
        .eq("id", gallery_id)
        .single()
        .execute()
        .data
    )
    
    if gallery:
        media_items = (
            supabase.table("media_items")
            .select("*")
            .eq("gallery_id", gallery_id)
            .order("display_order", desc=False)
            .execute()
            .data
        )
        gallery["media_items"] = media_items or []
        
    return gallery

def get_events_for_grid(start_date, end_date):
    """
    Récupère uniquement les événements qui chevauchent la grille du calendrier affiché.
    Évite de charger l'intégralité de l'historique de la base de données.
    """
    return (
        supabase.table("events")
        .select("id, title, description, start_date, end_date, time_label, location, department, status")
        .gte("start_date", start_date.isoformat())
        .lte("start_date", end_date.isoformat())
        .order("start_date")
        .execute()
        .data
    )


def get_event_detail(event_id):
    """Récupère un événement par son UUID (page de détail /calendar/event/<id>)."""
    return (
        supabase.table("events")
        .select("*, galleries(id, cover_image_url)")
        .eq("id", event_id)
        .single()
        .execute()
        .data
    )
    
def create_support_message(message, contact=None):
    """Enregistre un message envoyé depuis le bouton de contact public."""
    supabase.table("support_messages").insert(
        {"message": message, "contact": contact}, returning="minimal"
    ).execute()
    return True