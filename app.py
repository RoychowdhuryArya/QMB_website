"""
Quizmaniac BEings — Flask Backend
Serves the site and a REST API. With DATABASE_URL set (Vercel), content and
images live in Postgres. Otherwise they live in instance/ (SQLite and files).
A new database is seeded from data/*.yaml.
"""

import hashlib
import http.client
import json
import os
import re
import secrets
import sqlite3
import time
import uuid
from contextlib import closing
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import click
import yaml
from flask import (
    Flask, Response, abort, g, has_request_context, jsonify, render_template,
    request, send_from_directory, session
)
from markupsafe import Markup, escape
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

# ── Config ────────────────────────────────────────────────────────────────────
BASE_DIR   = Path(__file__).resolve().parent
SEED_DIR   = BASE_DIR / "data"
DATA_DIR   = Path(os.environ.get("QMB_DATA_DIR", BASE_DIR / "instance"))
UPLOAD_DIR = DATA_DIR / "uploads"
DB_PATH    = DATA_DIR / "qmb.db"

DATABASE_URL = os.environ.get("DATABASE_URL")
ON_VERCEL    = bool(os.environ.get("VERCEL"))
if ON_VERCEL and not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is missing. Connect a Neon database to this Vercel project.")
if DATABASE_URL:
    import psycopg
    from psycopg.rows import dict_row

ALLOWED_EXTS = {"png", "jpg", "jpeg", "gif", "webp"}
IST = timezone(timedelta(hours=5, minutes=30))  # quiz times are entered in IST

SEED_FILES = {
    "upcoming": "upcoming_quizzes.yaml",
    "past":     "past_events.yaml",
    "team":     "team.yaml",
}

# Every piece of site text the admin can edit, with its starting value.
DEFAULT_SETTINGS = {
    "page_title":        "Quizmaniac BEings — IIEST Shibpur",
    "brand_name":        "Quizmaniac BEings",
    "brand_sub":         "IIEST Shibpur · Est. 2008",
    "logo":              "/static/qmb_logo_white.png",
    "college_logo":      "/static/iiest_logo.png",
    "announcement":      "",
    "facts_of_week":     json.dumps([
        {
            "title": "Venus has a longer day than year",
            "fact": "Venus takes 243 Earth days to rotate once, but only 225 Earth days to orbit the Sun.",
            "source_label": "NASA Science",
            "source_url": "https://science.nasa.gov/venus/venus-facts/",
        },
        {
            "title": "An octopus has three hearts",
            "fact": "Two hearts pump blood through the gills, while a third pumps oxygenated blood around the body; its copper-based blood is blue.",
            "source_label": "Smithsonian Ocean",
            "source_url": "https://ocean.si.edu/ocean-life/invertebrates/octopuses-squids-and-relatives",
        },
        {
            "title": "Wombats make cube-shaped poo",
            "fact": "A wombat's intestine forms its unusually geometric droppings, which can help the animal leave scent-marking piles that do not roll away.",
            "source_label": "CSIRO",
            "source_url": "https://www.csiro.au/en/news/All/Articles/2022/July/10-things-about-wombats",
        },
    ], ensure_ascii=False),
    "hero_eyebrow":      "The Oldest Cultural Society of IIEST Shibpur",
    "hero_title":        "Quizmaniac",
    "hero_title_italic": "BEings",
    "hero_date":         "Founded 9th April, 2008",
    "show_about":        "1",
    "about_label":       "Our Story",
    "about_text": (
        "Founded way back on **9th April, 2008**, **Quizmaniac BEings** is the oldest and most prestigious club of **IIEST Shibpur**. Under the mentorship of **Dr. Indranath Sinha**, the club has come a long way from its humble beginnings in N235, to having already organized the first of its kind and the largest quiz of Kolkata. From Tata Crucible winner Santanu Dey (Class of '89) to Spring Fest winner Shanto Ganguly (Class of '14) to Biz Quiz Runners Up Souvik Maity, Debneel Bagchi, Deepan Das and Shreya Sharma at Kshitij, 2015, Quizmaniac BEings has established itself over the years as a force to be reckoned with in the Calcutta Quizzing Circuit.\n\n"
        "Quizmaniac BEings proudly organized the biggest and the first National Open Quiz Festival by a college in India in 2015 — **Gyandhara**, with the help and support of the Global Alumni Association of Bengal Engineering and Science University (GAABESU), marked by the SWAG quotient of the then \"Prez\" — Swarnava Majumdar (Class of '15), which witnessed high profile quizzers and quizmasters of national repute like Major Chandrakanth Nair, Mr. Souvik Basu and Mr. Somnath Chanda. The event boasted of a net footfall of 1200 quizzers from top universities and colleges across India.\n\n"
        "The most unique aspect of Quizmaniac BEings among all the IIEST student clubs/societies is the active participation and contribution of the club alumni, who passionately follow weekly sessions of the club and come down all the way to participate in the round-the-year quizzes organized by the club.\n\n"
        "Quizmaniac BEings has had the privilege of hosting and organizing the first competitive event for the freshers every year, in the form of **Nascent Quizzogen — The Freshers' Quiz**. This year witnessed a record participation from the recently admitted first-year students, and the next crop of Quizmaniac BEings are being readied to take on the city and national quizzing circuit legends."
    ),
    "show_upcoming":     "1",
    "upcoming_nav":      "Upcoming",
    "upcoming_title":    "Upcoming Quizzes",
    "upcoming_subtitle": "Competitions & Events",
    "upcoming_empty":    "No upcoming quizzes at the moment. Check back soon.",
    "show_past":         "1",
    "past_nav":          "Past Events",
    "past_title":        "Past Events",
    "past_subtitle":     "Our Legacy",
    "show_team":         "1",
    "team_nav":          "Team",
    "team_title":        "Current Team",
    "team_subtitle":     "The Minds Behind QMB",
    "footer_tagline":    "The oldest and most prestigious cultural society of IIEST Shibpur. Established 2008.",
    "phone1":            "",
    "phone2":            "",
    "email":             "qmb.iiest@gmail.com",
    "location":          "2nd Floor, Amenities\nIIEST Shibpur, Howrah\nWest Bengal, India",
    "copyright":         "© 2024 Quizmaniac BEings, IIEST Shibpur",
    "footer_note":       "Est. 9th April, 2008",
}
IMAGE_SETTINGS = {"logo", "college_logo"}

app = Flask(__name__)
app.config.update(
    MAX_CONTENT_LENGTH=32 * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=ON_VERCEL or os.environ.get("QMB_HTTPS") == "1",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
    TEMPLATES_AUTO_RELOAD=True,  # keep the page in step with app.js without a restart
)


# ── Storage ───────────────────────────────────────────────────────────────────

class PgConnection:
    """Makes a Postgres connection behave like the sqlite3 one used here."""

    def __init__(self, keep_open=False):
        # Neon's pooler does not keep prepared statements between transactions.
        self.con = psycopg.connect(DATABASE_URL, row_factory=dict_row,
                                   prepare_threshold=None, connect_timeout=15)
        self.keep_open = keep_open

    def execute(self, sql, params=()):
        return self.con.execute(sql.replace("?", "%s"), params)

    def executemany(self, sql, rows):
        with self.con.cursor() as cur:
            cur.executemany(sql.replace("?", "%s"), rows)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, *_):
        if exc_type:
            self.con.rollback()
        else:
            self.con.commit()

    def close(self):
        if self.keep_open:
            self.con.rollback()  # end any read transaction; committed work is safe
        else:
            self.con.close()


@app.teardown_appcontext
def close_pg(_exc):
    con = g.pop("pg", None)
    if con:
        con.con.close()


def db():
    """Open a connection. Use as `with closing(db()) as con, con:` to commit."""
    if DATABASE_URL:
        if not has_request_context():
            return PgConnection()
        if "pg" not in g:  # connecting is slow, so share one per request
            g.pg = PgConnection(keep_open=True)
        return g.pg
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    return con


def get_meta(con, key, default=None):
    row = con.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_meta(con, key, value):
    con.execute("INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT (key) DO UPDATE SET value = excluded.value", (key, value))


def init_storage():
    """Create the database if needed and import the YAML files once."""
    if DATABASE_URL:
        id_type = "INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY"
    else:
        id_type = "INTEGER PRIMARY KEY AUTOINCREMENT"
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    with closing(db()) as con, con:
        if DATABASE_URL:
            # Only one server instance at a time may create and seed.
            con.execute("SELECT pg_advisory_xact_lock(20080409)")
            con.execute("CREATE TABLE IF NOT EXISTS uploads (name TEXT PRIMARY KEY, data BYTEA NOT NULL)")
        con.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        con.execute(
            "CREATE TABLE IF NOT EXISTS items ("
            f"id {id_type}, kind TEXT NOT NULL, pos INTEGER NOT NULL, "
            "visible INTEGER NOT NULL DEFAULT 1, data TEXT NOT NULL)"
        )
        if not DATABASE_URL:
            # Take the write lock so two server workers cannot both seed.
            con.commit()
            con.execute("BEGIN IMMEDIATE")
        if get_meta(con, "_seeded") is None:
            for kind, filename in SEED_FILES.items():
                path = SEED_DIR / filename
                rows = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else []
                for pos, row in enumerate(rows or []):
                    insert_item(con, kind, seed_row(kind, row), pos=pos)
            set_meta(con, "_seeded", "1")
        if get_meta(con, "_secret_key") is None:
            set_meta(con, "_secret_key", secrets.token_hex(32))
        env_pass = os.environ.get("QMB_ADMIN_PASS")
        if get_meta(con, "_admin_hash") is None and env_pass:
            set_meta(con, "_admin_user", os.environ.get("QMB_ADMIN_USER", "qmb_admin"))
            set_meta(con, "_admin_hash", generate_password_hash(env_pass))
        app.secret_key = os.environ.get("QMB_SECRET") or get_meta(con, "_secret_key")


def seed_row(kind, row):
    """Convert one YAML entry to the stored shape."""
    if kind == "upcoming":
        link = row.get("reg_link") or ""
        # The YAML held bare "https://forms.gle/" placeholders, which lead nowhere.
        if not urlsplit(link).path.strip("/"):
            link = ""
        return {"title": row["title"], "description": row.get("description") or "",
                "reg_link": link, "form_link": "", "poster_url": row.get("poster_url") or "",
                "starts_at": "", "ends_at": "", "mode": "schedule"}
    if kind == "past":
        return {"title": row["title"], "description": row.get("description") or "",
                "photos": []}
    return {"name": row["name"], "role": row.get("role") or "", "photo": row.get("photo") or ""}


def insert_item(con, kind, data, visible=1, pos=None):
    if pos is None:
        pos = con.execute(
            "SELECT COALESCE(MAX(pos), -1) + 1 AS pos FROM items WHERE kind = ?", (kind,)
        ).fetchone()["pos"]
    return con.execute(
        "INSERT INTO items (kind, pos, visible, data) VALUES (?, ?, ?, ?) RETURNING id",
        (kind, pos, visible, json.dumps(data)),
    ).fetchone()["id"]


def get_item(con, kind, item_id):
    row = con.execute(
        "SELECT * FROM items WHERE id = ? AND kind = ?", (item_id, kind)
    ).fetchone()
    if row is None:
        abort(404, "Not found")
    return row


def load_settings():
    with closing(db()) as con:
        rows = con.execute("SELECT key, value FROM settings").fetchall()
    saved = {r["key"]: r["value"] for r in rows if r["key"] in DEFAULT_SETTINGS}
    return {**DEFAULT_SETTINGS, **saved}


# ── Uploads ───────────────────────────────────────────────────────────────────

def save_file(f):
    ext = f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
    if ext not in ALLOWED_EXTS:
        abort(400, f"'{f.filename}' is not supported. Use PNG, JPG, GIF or WEBP.")
    name = f"{uuid.uuid4().hex}.{ext}"
    if DATABASE_URL:
        with closing(db()) as con, con:
            con.execute("INSERT INTO uploads (name, data) VALUES (?, ?)", (name, f.read()))
    else:
        f.save(UPLOAD_DIR / name)
    return f"/uploads/{name}"


def single_image(field, current):
    """New upload replaces the image; remove_<field>=1 clears it; otherwise keep."""
    f = request.files.get(field)
    if f and f.filename:
        return save_file(f)
    return "" if request.form.get(f"remove_{field}") == "1" else current


def delete_uploads(urls):
    names = [Path(url).name for url in urls if url and url.startswith("/uploads/")]
    if DATABASE_URL:
        if names:
            with closing(db()) as con, con:
                con.executemany("DELETE FROM uploads WHERE name = ?", [(n,) for n in names])
    else:
        for name in names:
            (UPLOAD_DIR / name).unlink(missing_ok=True)


def item_images(data):
    return {data.get("poster_url"), data.get("photo"), *data.get("photos", [])} - {None, ""}


# ── Validation ────────────────────────────────────────────────────────────────

def text(name, required=None):
    value = request.form.get(name, "").strip()
    if required and not value:
        abort(400, f"{required} is required")
    return value


def web_link(value, label):
    if value:
        parts = urlsplit(value)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            abort(400, f"{label} must start with https://")
    return value


def resolve_short_form(url):
    """Expand a forms.gle link to its docs.google.com address, or return it as is."""
    con = http.client.HTTPSConnection("forms.gle", timeout=5)
    try:
        con.request("GET", urlsplit(url).path, headers={"User-Agent": "Mozilla/5.0"})
        target = con.getresponse().getheader("Location") or ""
    except (OSError, http.client.HTTPException):
        return url
    finally:
        con.close()
    return target if urlsplit(target).hostname == "docs.google.com" else url


def google_form_link(value):
    """Accept only a respondent link to a Google Form."""
    if not value:
        return ""
    parts = urlsplit(value)
    if parts.scheme == "https" and parts.hostname == "forms.gle" and parts.path.strip("/"):
        value = resolve_short_form(value)
        parts = urlsplit(value)
        if parts.hostname == "forms.gle":
            return value
    if parts.scheme != "https" or parts.hostname != "docs.google.com" \
            or not parts.path.startswith("/forms/"):
        abort(400, "Quiz form must be a Google Forms link (docs.google.com/forms/… or forms.gle/…)")
    if not parts.path.rstrip("/").endswith("/viewform"):
        abort(400, "That is not the link participants use. In Google Forms, click Publish/Send, "
                   "then copy the responder link (it ends in /viewform).")
    return value


def embed_link(form_link):
    """Address that Google allows inside a page; short links cannot be embedded."""
    parts = urlsplit(form_link)
    if parts.hostname != "docs.google.com":
        return ""
    query = [(k, v) for k, v in parse_qsl(parts.query) if k not in ("embedded", "usp")]
    return urlunsplit(parts._replace(query=urlencode(query + [("embedded", "true")]), fragment=""))


def quiz_time(name):
    value = text(name)
    if value:
        try:
            value = datetime.strptime(value, "%Y-%m-%dT%H:%M").strftime("%Y-%m-%dT%H:%M")
        except ValueError:
            abort(400, "Enter a valid date and time")
    return value


# ── Quiz status ───────────────────────────────────────────────────────────────

def quiz_status(q, now=None):
    """upcoming, live or closed. A manual mode wins over the schedule."""
    if q["mode"] in ("live", "closed"):
        return q["mode"]
    now = now or datetime.now(IST).strftime("%Y-%m-%dT%H:%M")
    if not q["starts_at"] or now < q["starts_at"]:
        return "upcoming"
    return "closed" if q["ends_at"] and now >= q["ends_at"] else "live"


def present(row, admin):
    """Row as sent to the browser. Visitors get the quiz form only while it is live."""
    item = {"id": row["id"], **json.loads(row["data"])}
    if row["kind"] == "upcoming":
        item["status"] = quiz_status(item)
        if item["status"] == "live":
            item["embed_link"] = embed_link(item["form_link"])
        elif not admin:
            del item["form_link"]
    if admin:
        item["visible"] = bool(row["visible"])
    return item


# ── Auth ──────────────────────────────────────────────────────────────────────

MAX_FAILURES, FAILURE_WINDOW = 10, 300


def recent_failures(con):
    """Recent failed logins as {address: [times]}, shared by all server instances."""
    cutoff = time.time() - FAILURE_WINDOW
    saved = json.loads(get_meta(con, "_failed_logins", "{}"))
    recent = {a: [t for t in times if t > cutoff] for a, times in saved.items()}
    return {a: times for a, times in recent.items() if times}


def client_address():
    # Vercel sets X-Real-IP itself, so visitors cannot fake it there.
    return (ON_VERCEL and request.headers.get("X-Real-IP")) or request.remote_addr


def is_admin():
    """The session carries a password fingerprint, so changing it logs others out."""
    mark = session.get("admin")
    if not mark:
        return False
    with closing(db()) as con:
        stored = get_meta(con, "_admin_hash", "")
    return bool(stored) and secrets.compare_digest(mark, stored[-24:])


def require_admin(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not is_admin():
            abort(401, "Please log in as admin")
        return f(*args, **kwargs)
    return decorated


@app.before_request
def block_cross_site_writes():
    if request.method not in ("GET", "HEAD", "OPTIONS") and \
            request.headers.get("Sec-Fetch-Site") in ("cross-site", "same-site"):
        abort(403, "Cross-site request blocked")


@app.after_request
def security_headers(resp):
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "SAMEORIGIN"
    if request.path.startswith("/api/") or request.path == "/":
        resp.headers["Cache-Control"] = "no-store"
    elif request.path.startswith("/static/") and resp.status_code == 200:
        # Vercel's CDN may keep these until the next deployment.
        resp.headers["Cache-Control"] = "public, max-age=0, s-maxage=86400"
    return resp


@app.errorhandler(HTTPException)
def json_errors(err):
    if not request.path.startswith("/api/"):
        return err
    message = "Upload too large (32 MB limit)" if err.code == 413 else err.description
    return jsonify({"error": message}), err.code


@app.route("/api/login", methods=["POST"])
def login():
    addr = client_address()
    with closing(db()) as con:
        failures = recent_failures(con)
    if len(failures.get(addr, [])) >= MAX_FAILURES:
        abort(429, "Too many attempts. Wait 5 minutes.")
    body = request.get_json(silent=True)
    body = body if isinstance(body, dict) else {}
    with closing(db()) as con:
        user, stored = get_meta(con, "_admin_user", ""), get_meta(con, "_admin_hash")
    if not stored:
        abort(503, "No admin password set yet. On the server run: flask --app app set-password")
    password_ok = check_password_hash(stored, str(body.get("password", "")))
    if not (password_ok and str(body.get("username", "")) == user):
        with closing(db()) as con, con:
            failures = recent_failures(con)
            failures.setdefault(addr, []).append(time.time())
            set_meta(con, "_failed_logins", json.dumps(failures))
        abort(401, "Invalid credentials. Please try again.")
    session.clear()
    session.permanent = True
    session["admin"] = stored[-24:]
    return jsonify({"ok": True})


@app.route("/api/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"ok": True})


@app.route("/api/me")
def me():
    return jsonify({"is_admin": is_admin()})


@app.route("/api/password", methods=["POST"])
@require_admin
def change_password():
    body = request.get_json(silent=True)
    body = body if isinstance(body, dict) else {}
    new = str(body.get("new", ""))
    if len(new) < 10:
        abort(400, "New password needs at least 10 characters")
    with closing(db()) as con, con:
        if not check_password_hash(get_meta(con, "_admin_hash"), str(body.get("current", ""))):
            abort(400, "Current password is wrong")
        hashed = generate_password_hash(new)
        set_meta(con, "_admin_hash", hashed)
    session["admin"] = hashed[-24:]
    return jsonify({"ok": True})


@app.cli.command("set-password")
@click.option("--user", prompt="Admin username", default="qmb_admin")
@click.password_option()
def set_password_command(user, password):
    """Set or reset the admin login."""
    if len(password) < 10:
        raise click.ClickException("Password needs at least 10 characters")
    with closing(db()) as con, con:
        set_meta(con, "_admin_user", user)
        set_meta(con, "_admin_hash", generate_password_hash(password))
    click.echo("Admin login saved.")


@app.cli.command("push-local")
def push_local_command():
    """Copy the site in instance/ (content, images, admin login) to DATABASE_URL."""
    if not DATABASE_URL:
        raise click.ClickException("Set DATABASE_URL first")
    click.confirm("This replaces everything in the online database. Continue?", abort=True)
    with closing(sqlite3.connect(DB_PATH)) as local, closing(db()) as con, con:
        con.execute("DELETE FROM items")
        con.execute("DELETE FROM uploads")
        con.execute("DELETE FROM settings WHERE key <> '_secret_key'")
        for key, value in local.execute("SELECT key, value FROM settings"):
            if key not in ("_secret_key", "_failed_logins"):
                set_meta(con, key, value)
        rows = local.execute("SELECT kind, data, visible, pos FROM items ORDER BY kind, pos, id").fetchall()
        for kind, data, visible, pos in rows:
            insert_item(con, kind, json.loads(data), visible, pos)
        files = [f for f in UPLOAD_DIR.glob("*") if f.is_file()]
        for f in files:
            con.execute("INSERT INTO uploads (name, data) VALUES (?, ?)", (f.name, f.read_bytes()))
    click.echo(f"Copied {len(rows)} entries and {len(files)} images.")


# ── Pages ─────────────────────────────────────────────────────────────────────

@app.template_filter("rich")
def rich(value):
    """Escape text, then turn **bold** into <strong>."""
    return Markup(re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", str(escape(value))))


@app.route("/")
def index():
    settings = load_settings()
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", settings["about_text"]) if p.strip()]
    version = hashlib.sha256((BASE_DIR / "static" / "app.js").read_bytes()).hexdigest()[:12]
    return render_template("index.html", s=settings, about=paragraphs, version=version)


@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    if DATABASE_URL:
        with closing(db()) as con:
            row = con.execute("SELECT data FROM uploads WHERE name = ?", (filename,)).fetchone()
        if row is None:
            abort(404)
        ext = filename.rsplit(".", 1)[-1]
        resp = Response(row["data"], mimetype=f"image/{'jpeg' if ext == 'jpg' else ext}")
    else:
        resp = send_from_directory(UPLOAD_DIR, filename)
    # Names are random and never reused, so browsers and the CDN can keep images.
    resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return resp


# ── API: site settings ────────────────────────────────────────────────────────

@app.route("/api/settings")
@require_admin
def get_settings():
    return jsonify(load_settings())


@app.route("/api/settings", methods=["POST"])
@require_admin
def save_settings():
    old, changes = load_settings(), {}
    for key in DEFAULT_SETTINGS:
        if key in IMAGE_SETTINGS:
            # An emptied logo falls back to the built-in one.
            changes[key] = single_image(key, old[key]) or DEFAULT_SETTINGS[key]
        elif key in request.form:
            changes[key] = request.form[key].replace("\r\n", "\n").strip()
    if not changes.get("brand_name", old["brand_name"]):
        abort(400, "Club name is required")
    with closing(db()) as con, con:
        for key, value in changes.items():
            set_meta(con, key, value)
    delete_uploads(old[k] for k in IMAGE_SETTINGS if changes[k] != old[k])
    return jsonify({"ok": True})


# ── API: quizzes, past events, team ───────────────────────────────────────────

def read_form(kind, old):
    """Validate the submitted form. Uploads are saved last, after all checks."""
    if kind == "upcoming":
        data = {
            "title":       text("title", "Title"),
            "description": text("description"),
            "reg_link":    web_link(text("reg_link"), "Registration link"),
            "form_link":   google_form_link(text("form_link")),
            "starts_at":   quiz_time("starts_at"),
            "ends_at":     quiz_time("ends_at"),
            "mode":        old.get("mode", "schedule"),
        }
        if data["ends_at"] and data["ends_at"] <= data["starts_at"]:
            abort(400, "End time must be after the start time")
        if data["ends_at"] and not data["starts_at"]:
            abort(400, "Set a start time as well")
        if not data["form_link"] and (data["starts_at"] or data["mode"] == "live"):
            abort(400, "Add the Google Form link before this quiz can go live")
        data["poster_url"] = single_image("poster", old.get("poster_url", ""))
    elif kind == "past":
        data = {"title": text("title", "Title"), "description": text("description")}
        removed = set(request.form.getlist("remove_photos"))
        data["photos"] = [p for p in old.get("photos", []) if p not in removed]
        data["photos"] += [save_file(f) for f in request.files.getlist("photos") if f.filename]
    else:
        data = {"name": text("name", "Name"), "role": text("role")}
        data["photo"] = single_image("photo", old.get("photo", ""))
    return data


KIND = "<any(upcoming, past, team):kind>"


@app.route(f"/api/{KIND}")
def list_items(kind):
    admin = is_admin()
    if not admin and load_settings()[f"show_{kind}"] != "1":
        return jsonify([])
    with closing(db()) as con:
        rows = con.execute(
            "SELECT * FROM items WHERE kind = ? AND (visible = 1 OR ?) ORDER BY pos, id",
            (kind, admin),
        ).fetchall()
    return jsonify([present(r, admin) for r in rows])


@app.route(f"/api/{KIND}", methods=["POST"])
@require_admin
def add_item(kind):
    data = read_form(kind, {})
    with closing(db()) as con, con:
        item_id = insert_item(con, kind, data, visible=int(request.form.get("visible", "1") == "1"))
    return jsonify({"ok": True, "id": item_id}), 201


@app.route(f"/api/{KIND}/<int:item_id>", methods=["PUT"])
@require_admin
def edit_item(kind, item_id):
    with closing(db()) as con:
        row = get_item(con, kind, item_id)
    old = json.loads(row["data"])
    data = read_form(kind, old)
    visible = int(request.form.get("visible", str(row["visible"])) == "1")
    with closing(db()) as con, con:
        con.execute("UPDATE items SET data = ?, visible = ? WHERE id = ?",
                    (json.dumps(data), visible, item_id))
    delete_uploads(item_images(old) - item_images(data))
    return jsonify({"ok": True})


@app.route(f"/api/{KIND}/<int:item_id>", methods=["DELETE"])
@require_admin
def delete_item(kind, item_id):
    with closing(db()) as con, con:
        row = get_item(con, kind, item_id)
        con.execute("DELETE FROM items WHERE id = ?", (item_id,))
    delete_uploads(item_images(json.loads(row["data"])))
    return jsonify({"ok": True})


@app.route(f"/api/{KIND}/<int:item_id>/visible", methods=["POST"])
@require_admin
def set_visible(kind, item_id):
    body = request.get_json()
    with closing(db()) as con, con:
        get_item(con, kind, item_id)
        con.execute("UPDATE items SET visible = ? WHERE id = ?", (int(bool(body["visible"])), item_id))
    return jsonify({"ok": True})


@app.route(f"/api/{KIND}/<int:item_id>/move", methods=["POST"])
@require_admin
def move_item(kind, item_id):
    step = -1 if request.get_json().get("direction") == "up" else 1
    with closing(db()) as con, con:
        get_item(con, kind, item_id)
        ids = [r["id"] for r in con.execute(
            "SELECT id FROM items WHERE kind = ? ORDER BY pos, id", (kind,))]
        i = ids.index(item_id)
        j = i + step
        if 0 <= j < len(ids):
            ids[i], ids[j] = ids[j], ids[i]
            con.executemany("UPDATE items SET pos = ? WHERE id = ?", list(enumerate(ids)))
    return jsonify({"ok": True})


@app.route("/api/upcoming/<int:item_id>/mode", methods=["POST"])
@require_admin
def set_quiz_mode(item_id):
    """live = open now, closed = shut now, schedule = follow start/end times."""
    mode = request.get_json().get("mode")
    if mode not in ("live", "closed", "schedule"):
        abort(400, "Unknown mode")
    with closing(db()) as con, con:
        row = get_item(con, "upcoming", item_id)
        data = json.loads(row["data"])
        if mode == "live" and not data["form_link"]:
            abort(400, "Add the Google Form link before this quiz can go live")
        data["mode"] = mode
        visible = 1 if mode == "live" else row["visible"]
        con.execute("UPDATE items SET data = ?, visible = ? WHERE id = ?",
                    (json.dumps(data), visible, item_id))
    return jsonify({"ok": True})


init_storage()

# ── Run ───────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print(f"\n  QMB Server → http://localhost:{port}\n")
    app.run(debug=os.environ.get("QMB_DEBUG") == "1",
            host=os.environ.get("HOST", "127.0.0.1"), port=port)
