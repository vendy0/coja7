from flask import Flask, render_template, request, jsonify, abort, send_from_directory
import os
from datetime import datetime, date, timedelta
import calendar as pycalendar
import time
from database import fetch_content_item, get_featured_content, get_recent_items, get_events_for_grid, get_event_detail, create_support_message
from blueprints.communications import bp_communications
from blueprints.emissions import bp_emissions
from blueprints.medias import bp_medias
from blueprints.admins import bp_admins
from rich_text_filter import rich_text
from werkzeug.middleware.proxy_fix import ProxyFix

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)

# Enregistrement du Blueprint
app.register_blueprint(bp_communications)
app.register_blueprint(bp_emissions)
app.register_blueprint(bp_medias)
app.register_blueprint(bp_admins)

app.secret_key = os.environ["FLASK_SECRET_KEY"]

# En production (FLASK_ENV=production dans l'environnement du serveur),
# active les cookies "Secure" (HTTPS obligatoire pour les envoyer) et une
# limite de taille d'upload. En dev/local sans HTTPS, SESSION_COOKIE_SECURE
# doit rester False, sinon la session ne fonctionne plus du tout.
IS_PRODUCTION = os.environ.get("FLASK_ENV") == "production"
app.config.update(
    SESSION_COOKIE_SECURE=IS_PRODUCTION,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    MAX_CONTENT_LENGTH=80 * 1024 * 1024,  # 80 Mo — ajuste selon la taille réelle de tes plus gros fichiers (audio, vidéo)
)

LAST_NEWS_PAGE_SIZE = 9

MOIS_FR = [
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
]

@app.errorhandler(500)
def internal_error(e):
    return render_template("error.html", page_title="Erreur", active_page=""), 500
    
@app.template_filter("date_fr")
def date_fr(value):
    """Formate une date ISO (renvoyée par Supabase) en '27 août 2026'."""
    if not value:
        return ""
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return value
    return f"{dt.day} {MOIS_FR[dt.month - 1]} {dt.year}"

app.add_template_filter(rich_text, "rich_text")

@app.route("/")
def index():
    hero, federation = get_featured_content()

    return render_template(
        "index.html",
        hero=hero,
        federation=federation,
        page_size=LAST_NEWS_PAGE_SIZE,
        recent_items=get_recent_items(),
        active_page="accueil",
        page_title="Accueil",
    )

@app.route("/load_more_news")
def load_more_news():
    """Renvoie le prochain lot de notes en HTML (fragment), pour le bouton 'Charger plus'."""
    offset = request.args.get("offset", default=0, type=int)
    recent_items = get_recent_items(limit=LAST_NEWS_PAGE_SIZE, offset=offset) or []
    html = render_template("_last_news_rows.html", recent_items=recent_items, offset=offset)
    return jsonify(html=html, has_more=len(recent_items) == LAST_NEWS_PAGE_SIZE)


def _parse_event_datetime(value):
    """Parse une date/heure ISO (renvoyée par Supabase) en datetime, ou None."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None


def _build_calendar_context(year, month, day_param):
    """Construit la grille du mois + les événements du jour sélectionné."""
    today = date.today()

    # Normalise un mois hors bornes (navigation < / >) en reportant sur l'année
    if month < 1:
        month, year = 12, year - 1
    elif month > 12:
        month, year = 1, year + 1

    # Grille du mois : semaines de 7 dates (Lundi -> Dimanche)
    month_calendar = pycalendar.Calendar(firstweekday=0)
    month_weeks = month_calendar.monthdatescalendar(year, month)

    # 1. Calculer les bornes exactes de la grille affichée 
    # (du 1er jour de la 1ère semaine au dernier de la dernière)
    grid_start = month_weeks[0][0]
    grid_end = month_weeks[-1][-1]

    # 2. On récupère UNIQUEMENT les événements de cette plage depuis Supabase
    db_events = get_events_for_grid(grid_start, grid_end)

    # Récupère les événements et les indexe par jour
    events_by_day = {}
    for event in db_events:
        start_dt = _parse_event_datetime(event.get("start_date"))
        if not start_dt:
            continue
        end_dt = _parse_event_datetime(event.get("end_date")) or start_dt

        event["_start"] = start_dt
        cursor = start_dt.date()
        last_day = end_dt.date()
        
        while cursor <= last_day:
            # Sécurité: on ne garde en mémoire que les jours inclus dans la grille visible
            if grid_start <= cursor <= grid_end:
                events_by_day.setdefault(cursor, []).append(event)
            cursor += timedelta(days=1)

    weeks = []
    for week in month_weeks:
        cells = []
        for day_date in week:
            cells.append({
                "date": day_date,
                "day": day_date.day,
                "in_month": day_date.month == month,
                "is_today": day_date == today,
                "events": sorted(
                    events_by_day.get(day_date, []),
                    key=lambda e: e["_start"],
                ),
            })
        weeks.append(cells)

    # Jour sélectionné : celui passé en paramètre, sinon aujourd'hui si on est
    # sur le mois courant, sinon le premier jour du mois affiché
    selected_date = None
    if day_param:
        try:
            selected_date = datetime.strptime(day_param, "%Y-%m-%d").date()
        except ValueError:
            selected_date = None
            
    if selected_date is None:
        selected_date = today if (today.year == year and today.month == month) else date(year, month, 1)

    selected_events = sorted(
        events_by_day.get(selected_date, []),
        key=lambda e: e["_start"],
    )

    prev_month, prev_year = (12, year - 1) if month == 1 else (month - 1, year)
    next_month, next_year = (1, year + 1) if month == 12 else (month + 1, year)

    return {
        "weeks": weeks,
        "year": year,
        "month": month,
        "month_label": f"{MOIS_FR[month - 1].capitalize()} {year}",
        "prev_year": prev_year,
        "prev_month": prev_month,
        "next_year": next_year,
        "next_month": next_month,
        "today": today,
        "selected_date": selected_date,
        "selected_date_label": f"{selected_date.day} {MOIS_FR[selected_date.month - 1]}",
        "selected_events": selected_events,
    }



def _event_json(event):
    return {
        "id": event.get("id"),
        "title": event.get("title"),
        "time_label": event.get("time_label"),
        "description": event.get("description"),
        "location": event.get("location"),
        "department": event.get("department"),
        "status": event.get("status"),
    }


@app.route("/calendar")
def calendar():
    today = date.today()
    year = request.args.get("year", type=int) or today.year
    month = request.args.get("month", type=int) or today.month

    ctx = _build_calendar_context(year, month, request.args.get("day"))

    return render_template(
        "calendar.html",
        page_title="Calendrier",
        active_page="calendar",
        **ctx,
    )


@app.route("/calendar/events")
def calendar_events():
    """Même logique que /calendar, mais renvoie du JSON — utilisé par le
    script de navigation du calendrier pour éviter un rechargement de page."""
    today = date.today()
    year = request.args.get("year", type=int) or today.year
    month = request.args.get("month", type=int) or today.month

    ctx = _build_calendar_context(year, month, request.args.get("day"))

    weeks_json = [
        [
            {
                "date": cell["date"].isoformat(),
                "day": cell["day"],
                "in_month": cell["in_month"],
                "is_today": cell["is_today"],
                "events": [_event_json(e) for e in cell["events"]],
            }
            for cell in week
        ]
        for week in ctx["weeks"]
    ]

    return jsonify({
        "year": ctx["year"],
        "month": ctx["month"],
        "month_label": ctx["month_label"],
        "prev_year": ctx["prev_year"],
        "prev_month": ctx["prev_month"],
        "next_year": ctx["next_year"],
        "next_month": ctx["next_month"],
        "today": ctx["today"].isoformat(),
        "selected_date": ctx["selected_date"].isoformat(),
        "selected_date_label": ctx["selected_date_label"],
        "selected_events": [_event_json(e) for e in ctx["selected_events"]],
        "weeks": weeks_json,
    })


@app.route("/calendar/event/<event_id>")
def calendar_event(event_id):
    """Page de détail d'un événement (redirigé depuis la liste du calendrier)."""
    event = get_event_detail(event_id)
    if not event:
        abort(404)

    start_dt = _parse_event_datetime(event.get("start_date"))
    end_dt = _parse_event_datetime(event.get("end_date"))
    is_multi_day = bool(start_dt and end_dt and start_dt.date() != end_dt.date())

    # Lien "retour au calendrier" pointant vers le mois et le jour de l'événement
    back_year = start_dt.year if start_dt else date.today().year
    back_month = start_dt.month if start_dt else date.today().month
    back_day = start_dt.date().isoformat() if start_dt else None

    return render_template(
        "calendar_event.html",
        event=event,
        is_multi_day=is_multi_day,
        back_year=back_year,
        back_month=back_month,
        back_day=back_day,
        page_title=event.get("title", "Événement"),
        active_page="calendar",
    )

@app.route("/about")
def about():
    return render_template(
        "about.html",
        page_title="À propos",
        active_page="about",
    )

_last_message_by_ip = {}  # simple, en mémoire — suffisant pour ce volume de trafic

@app.route("/send-message", methods=["POST"])
def send_message_route():
    # Honeypot : champ invisible pour les humains, rempli par la plupart des bots
    if (request.form.get("website") or "").strip():
        return jsonify(ok=True)  # on fait style que ça a marché, sans rien enregistrer

    # Délai minimum : un envoi en moins de 2s depuis l'ouverture du formulaire est suspect
    opened_at = request.form.get("opened_at", type=float) or 0
    if time.time() - opened_at < 2:
        return jsonify(ok=True)

    # Limite : 1 message par IP toutes les 30 secondes
    ip = request.remote_addr
    now = time.time()
    if now - _last_message_by_ip.get(ip, 0) < 30:
        return jsonify(ok=False, error="Attends un peu avant de renvoyer un message."), 429
    _last_message_by_ip[ip] = now

    message = (request.form.get("message") or "").strip()
    contact = (request.form.get("contact") or "").strip()[:150]
    if not message:
        return jsonify(ok=False, error="Message vide."), 400
    if len(message) > 600:
        return jsonify(ok=False, error="Message trop long."), 400

    try:
        create_support_message(message, contact or None)
        return jsonify(ok=True)
        
    except Exception as e:
        print(f"Erreur send_message_route: {e}")
        return jsonify(ok=False, error="Erreur d'envoi, réessaie plus tard."), 502
        
@app.route("/robots.txt")
def robots_txt():
    return send_from_directory(app.static_folder, "robots.txt")
    