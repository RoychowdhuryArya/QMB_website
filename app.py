"""
Quizmaniac BEings — Flask Backend
Serves the SPA and exposes a REST API backed by YAML files.
"""

import os
import uuid
from pathlib import Path
from functools import wraps

import yaml
from flask import (
    Flask, jsonify, request, send_from_directory,
    render_template, session, abort
)
from werkzeug.utils import secure_filename

# ── Config ────────────────────────────────────────────────────────────────────
BASE_DIR   = Path(__file__).parent
DATA_DIR   = BASE_DIR / "data"
STATIC_DIR = BASE_DIR / "static"
UPLOAD_DIR = STATIC_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_EXTS = {"png", "jpg", "jpeg", "gif", "webp"}

ADMIN_USER = os.environ.get("QMB_ADMIN_USER", "qmb_admin")
ADMIN_PASS = os.environ.get("QMB_ADMIN_PASS", "quizmaniac2024")

app = Flask(__name__, static_folder="static", template_folder="templates")
app.secret_key = os.environ.get("QMB_SECRET", "qmb-dev-secret-change-in-prod")

# ── YAML helpers ──────────────────────────────────────────────────────────────

def load_yaml(filename: str) -> list:
    path = DATA_DIR / filename
    if not path.exists():
        return []
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return data or []


def save_yaml(filename: str, data: list) -> None:
    path = DATA_DIR / filename
    with open(path, "w", encoding="utf-8") as f:
        yaml.dump(data, f, allow_unicode=True, sort_keys=False, default_flow_style=False)


# ── Auth helpers ──────────────────────────────────────────────────────────────

def require_admin(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("is_admin"):
            return jsonify({"error": "Unauthorized"}), 401
        return f(*args, **kwargs)
    return decorated


def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTS


# ── File upload helper ────────────────────────────────────────────────────────

def save_upload(file_field: str) -> str | None:
    """Save an uploaded file and return its public URL path, or None."""
    if file_field not in request.files:
        return None
    f = request.files[file_field]
    if f.filename == "" or not allowed_file(f.filename):
        return None
    ext = f.filename.rsplit(".", 1)[1].lower()
    filename = f"{uuid.uuid4().hex}.{ext}"
    f.save(UPLOAD_DIR / filename)
    return f"/static/uploads/{filename}"


# ── Routes: SPA ───────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/static/uploads/<path:filename>")
def uploaded_file(filename):
    return send_from_directory(UPLOAD_DIR, filename)


# ── Routes: Auth ──────────────────────────────────────────────────────────────

@app.route("/api/login", methods=["POST"])
def login():
    body = request.get_json(force=True)
    if body.get("username") == ADMIN_USER and body.get("password") == ADMIN_PASS:
        session["is_admin"] = True
        return jsonify({"ok": True})
    return jsonify({"error": "Invalid credentials"}), 401


@app.route("/api/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"ok": True})


@app.route("/api/me")
def me():
    return jsonify({"is_admin": bool(session.get("is_admin"))})


# ── Routes: Upcoming Quizzes ──────────────────────────────────────────────────

@app.route("/api/upcoming", methods=["GET"])
def get_upcoming():
    return jsonify(load_yaml("upcoming_quizzes.yaml"))


@app.route("/api/upcoming", methods=["POST"])
@require_admin
def add_upcoming():
    poster_url = save_upload("poster") or request.form.get("poster_url", "")
    entry = {
        "title":       request.form.get("title", "").strip(),
        "description": request.form.get("description", "").strip(),
        "reg_link":    request.form.get("reg_link", "").strip(),
        "poster_url":  poster_url,
    }
    if not entry["title"]:
        return jsonify({"error": "Title is required"}), 400
    data = load_yaml("upcoming_quizzes.yaml")
    data.append(entry)
    save_yaml("upcoming_quizzes.yaml", data)
    return jsonify({"ok": True, "entry": entry}), 201


@app.route("/api/upcoming/<int:idx>", methods=["DELETE"])
@require_admin
def delete_upcoming(idx):
    data = load_yaml("upcoming_quizzes.yaml")
    if idx < 0 or idx >= len(data):
        return jsonify({"error": "Not found"}), 404
    data.pop(idx)
    save_yaml("upcoming_quizzes.yaml", data)
    return jsonify({"ok": True})


# ── Routes: Past Events ───────────────────────────────────────────────────────

@app.route("/api/past", methods=["GET"])
def get_past():
    return jsonify(load_yaml("past_events.yaml"))


@app.route("/api/past", methods=["POST"])
@require_admin
def add_past():
    # Multiple photo uploads supported
    photos = []
    if "photos" in request.files:
        for f in request.files.getlist("photos"):
            if f.filename and allowed_file(f.filename):
                ext = f.filename.rsplit(".", 1)[1].lower()
                fname = f"{uuid.uuid4().hex}.{ext}"
                f.save(UPLOAD_DIR / fname)
                photos.append(f"/static/uploads/{fname}")

    entry = {
        "title":       request.form.get("title", "").strip(),
        "description": request.form.get("description", "").strip(),
        "photos":      photos,
    }
    if not entry["title"]:
        return jsonify({"error": "Title is required"}), 400
    data = load_yaml("past_events.yaml")
    data.append(entry)
    save_yaml("past_events.yaml", data)
    return jsonify({"ok": True, "entry": entry}), 201


@app.route("/api/past/<int:idx>", methods=["DELETE"])
@require_admin
def delete_past(idx):
    data = load_yaml("past_events.yaml")
    if idx < 0 or idx >= len(data):
        return jsonify({"error": "Not found"}), 404
    data.pop(idx)
    save_yaml("past_events.yaml", data)
    return jsonify({"ok": True})


# ── Routes: Team ──────────────────────────────────────────────────────────────

@app.route("/api/team", methods=["GET"])
def get_team():
    return jsonify(load_yaml("team.yaml"))


@app.route("/api/team", methods=["POST"])
@require_admin
def add_team():
    photo_url = save_upload("photo") or request.form.get("photo_url", "")
    entry = {
        "name":  request.form.get("name", "").strip(),
        "role":  request.form.get("role", "").strip(),
        "photo": photo_url,
    }
    if not entry["name"]:
        return jsonify({"error": "Name is required"}), 400
    data = load_yaml("team.yaml")
    data.append(entry)
    save_yaml("team.yaml", data)
    return jsonify({"ok": True, "entry": entry}), 201


@app.route("/api/team/<int:idx>", methods=["DELETE"])
@require_admin
def delete_team(idx):
    data = load_yaml("team.yaml")
    if idx < 0 or idx >= len(data):
        return jsonify({"error": "Not found"}), 404
    data.pop(idx)
    save_yaml("team.yaml", data)
    return jsonify({"ok": True})


# ── Run ───────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print(f"\n  QMB Server → http://localhost:{port}\n")
    app.run(debug=True, host="0.0.0.0", port=port)
