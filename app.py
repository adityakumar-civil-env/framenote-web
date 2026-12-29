import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from datetime import datetime, timezone
from functools import wraps
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from flask import (
    Flask,
    Response,
    jsonify,
    make_response,
    redirect,
    render_template,
    request,
    send_from_directory,
)
from werkzeug.security import check_password_hash, generate_password_hash

try:
    import psycopg2
    import psycopg2.extras
    HAS_PG = True
except ImportError:
    HAS_PG = False

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", secrets.token_hex(32))

DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
USE_PG = bool(DATABASE_URL and HAS_PG)
SQLITE_PATH = os.environ.get("SQLITE_PATH", os.path.join(os.path.dirname(__file__), "framenote.db"))
STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")

RAZORPAY_KEY_ID = os.environ.get("RAZORPAY_KEY_ID", "").strip()
RAZORPAY_KEY_SECRET = os.environ.get("RAZORPAY_KEY_SECRET", "").strip()
EXTENSION_STORE_URL = os.environ.get("EXTENSION_STORE_URL", "").strip()

DISCOUNT_CODES = {
    "STUDENT50": 0.50,
    "LAUNCH20": 0.20,
    "FREE100": 1.00,
}

PUBLIC_LECTURES = [
    {
        "slug": "gate-smashers-dbms-normalization",
        "title": "DBMS Normalization (1NF, 2NF, 3NF, BCNF) — Gate Smashers Notes",
        "channel": "Gate Smashers",
        "category": "Computer Science",
        "video_url": "https://www.youtube.com/watch?v=ABwD8W_4M2E",
        "summary": "Slide-by-slide notes covering functional dependencies, lossless joins, and BCNF decomposition rules with exam shortcuts.",
        "frames": [
            {"ts": "02:15", "label": "Important", "heading": "Why Normalization Matters", "note": "Removes insertion, deletion, and update anomalies in relational tables."},
            {"ts": "07:40", "label": "Exam", "heading": "1NF & 2NF Checklist", "note": "No multivalued attributes (1NF) and no partial dependencies on candidate keys (2NF)."},
            {"ts": "14:22", "label": "Exam", "heading": "3NF vs BCNF", "note": "BCNF requires every determinant to be a super key; 3NF allows prime attributes on the RHS."}
        ]
    },
    {
        "slug": "nptel-civil-rc-beam-shear-design",
        "title": "Design of RC Beams: Shear Reinforcement (IS 456:2000)",
        "channel": "NPTEL Civil Engineering",
        "category": "Civil Engineering",
        "video_url": "https://www.youtube.com/results?search_query=NPTEL+RC+beam+shear+design+IS+456",
        "summary": "Step-by-step reinforced concrete shear design notes covering nominal shear stress, permissible τc, and vertical stirrup spacing.",
        "frames": [
            {"ts": "03:05", "label": "Important", "heading": "Nominal Shear Stress (τv)", "note": "Compute τv = Vu / (b × d) and compare against τc,max from IS 456 Table 20."},
            {"ts": "09:18", "label": "Exam", "heading": "Stirrup Spacing Formula", "note": "Use Sv = (0.87 × fy × Asv × d) / Vus; cap at 0.75d or 300 mm whichever is less."},
            {"ts": "16:42", "label": "Revisit", "heading": "Minimum Shear Reinforcement", "note": "Always provide minimum stirrups even when τv ≤ τc for ductile failure."}
        ]
    },
    {
        "slug": "makaut-engineering-geology-folds",
        "title": "Engineering Geology — Structural Folds & Faults (MAKAUT PYQ Focus)",
        "channel": "MAKAUT Civil Prep",
        "category": "Civil Engineering",
        "video_url": "https://www.youtube.com/results?search_query=engineering+geology+folds+and+faults",
        "summary": "Exam-focused breakdown of anticlines, synclines, strike/dip diagrams, and engineering considerations for tunnels and dams.",
        "frames": [
            {"ts": "01:52", "label": "Exam", "heading": "Anticline vs Syncline", "note": "Anticlines arch upward with oldest beds at core; synclines dip inward."},
            {"ts": "08:30", "label": "Important", "heading": "Parts of a Fold", "note": "Remember hinge line, axial plane, crest, trough, and plunge for 5-mark diagram questions."}
        ]
    },
    {
        "slug": "professor-leonard-calculus-1-limits",
        "title": "Calculus 1 — Limits, Continuity & Derivatives",
        "channel": "Professor Leonard",
        "category": "Mathematics",
        "video_url": "https://www.youtube.com/results?search_query=Professor+Leonard+Calculus+1",
        "summary": "Key board snapshots and intuition notes for epsilon-delta limits, squeeze theorem, and chain rule examples.",
        "frames": [
            {"ts": "05:10", "label": "Important", "heading": "When a Limit Exists", "note": "Left-hand limit and right-hand limit must both exist and be equal."},
            {"ts": "19:44", "label": "Exam", "heading": "Squeeze Theorem", "note": "Bound complex trig ratios between two simpler functions converging to the same limit."}
        ]
    }
]

BLOG_POSTS = [
    {
        "slug": "capture-slides-from-youtube-automatically",
        "date": "21 Dec 2026",
        "read_time": "4 min read",
        "title": "How to Capture Slides From a YouTube Video Automatically",
        "excerpt": "Stop pausing every 30 seconds during 90-minute lectures. Learn how smart frame-diffing saves clean final slides and keeps erased boards.",
        "sections": [
            ("Why manual screenshots slow you down", "Taking OS screenshots copies progress bars, mouse cursors, and captions. FrameNote reads frames directly from YouTube's <video> canvas at up to 1920px Full-HD resolution."),
            ("Smart build-up merging", "When a lecturer reveals bullet points one line at a time, auto-capture updates the existing slide card instead of filling your PDF with five half-finished copies."),
            ("Before erase whiteboard protection", "When a teacher wipes a board and writes a new derivation, the earlier board stays saved as its own page tagged Before erase so nothing gets lost.")
        ]
    },
    {
        "slug": "how-to-take-notes-from-youtube-videos",
        "date": "18 Dec 2026",
        "read_time": "5 min read",
        "title": "How to Take Notes From YouTube Videos Without Pausing",
        "excerpt": "A practical four-step workflow: capture the finished frame, write one line in your own words, label it for exams, and keep the timestamp.",
        "sections": [
            ("1. Capture once, keep watching", "Press Alt+Shift+S or click the camera icon in YouTube's player. FrameNote skips ads automatically and rejects black loading frames."),
            ("2. Write what isn't on the slide", "The slide already has the formula. Your note should capture what the professor said aloud — why a step matters or which formula shows up every year."),
            ("3. Label to revise faster", "Use Exam, Important, Revisit, and Understood tags so you can filter a two-hour lecture down to ten key slides right before your exam.")
        ]
    },
    {
        "slug": "youtube-to-pdf-vs-notion-vs-obsidian",
        "date": "12 Dec 2026",
        "read_time": "3 min read",
        "title": "YouTube Notes: PDF vs Notion vs Obsidian — Which Should You Use?",
        "excerpt": "Pick the best export format for exam revision, searchable knowledge graphs, or shareable team handouts.",
        "sections": [
            ("PDF for exam printing & revision", "One clean page per slide with your note underneath and clickable YouTube timestamps works great on tablets and printouts."),
            ("Obsidian for linked long-term notes", "FrameNote exports YAML frontmatter, ![[images/...]] embeds, and your labels as #tags for instant graph connections."),
            ("Notion for collaborative courses", "Import the Notion ZIP bundle directly as one complete page with callout notes, images, and jump-back links.")
        ]
    }
]

GUIDES = {
    "youtube-screenshots-to-pdf": ("YouTube Screenshots to PDF", "Capture clean 1080p frames directly from any YouTube video and export a single ordered PDF with clickable timestamps."),
    "youtube-lecture-to-pdf": ("YouTube Lecture to PDF", "Turn 90-minute college lectures into crisp exam-ready study handouts with Exam, Important, and Revisit tags."),
    "notes-from-youtube-videos": ("Notes from YouTube Videos", "Type notes beside the playing video in a Chrome/Edge side panel without ever switching tabs."),
    "youtube-to-markdown": ("YouTube to Markdown", "Export a portable .md file paired with an images/ folder for GitHub, VS Code, or Logseq."),
    "screenshot-extensions-compared": ("Screenshot Extensions Compared", "See why direct video-canvas capture + smart slide detection beats full-screen snipping tools.")
}


# ---------- DATABASE LAYER (Auto SQLite <-> Neon PostgreSQL) ----------

def get_db():
    if USE_PG:
        url = DATABASE_URL
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://"):]
        return psycopg2.connect(url)
    conn = sqlite3.connect(SQLITE_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def query_all(sql, params=()):
    if USE_PG:
        sql = sql.replace("?", "%s")
    conn = get_db()
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) if USE_PG else conn.cursor()
        cur.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()


def query_one(sql, params=()):
    rows = query_all(sql, params)
    return rows[0] if rows else None


def execute_sql(sql, params=()):
    if USE_PG:
        sql = sql.replace("?", "%s")
    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute(sql, params)
        conn.commit()
    finally:
        conn.close()


def init_db():
    fk = "REFERENCES fn_users(id) ON DELETE CASCADE" if USE_PG else ""
    nb_fk = "REFERENCES fn_notebooks(id) ON DELETE CASCADE" if USE_PG else ""
    stmts = [
        """CREATE TABLE IF NOT EXISTS fn_users (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            plan TEXT NOT NULL DEFAULT 'free',
            created_at TEXT NOT NULL
        )""",
        f"""CREATE TABLE IF NOT EXISTS fn_sessions (
            token TEXT PRIMARY KEY,
            user_id TEXT NOT NULL {fk},
            created_at TEXT NOT NULL
        )""",
        f"""CREATE TABLE IF NOT EXISTS fn_notebooks (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL {fk},
            share_id TEXT UNIQUE NOT NULL,
            video_id TEXT NOT NULL,
            title TEXT NOT NULL,
            channel TEXT DEFAULT '',
            source_url TEXT DEFAULT '',
            primary_tag TEXT DEFAULT 'Important',
            updated_at TEXT NOT NULL
        )""",
        f"""CREATE TABLE IF NOT EXISTS fn_frames (
            id TEXT PRIMARY KEY,
            notebook_id TEXT NOT NULL {nb_fk},
            timestamp_sec REAL NOT NULL,
            image_data TEXT NOT NULL,
            note TEXT DEFAULT '',
            label TEXT DEFAULT '',
            source TEXT DEFAULT 'manual',
            created_at TEXT NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS fn_feedback (
            id TEXT PRIMARY KEY,
            kind TEXT NOT NULL,
            message TEXT NOT NULL,
            user_email TEXT DEFAULT '',
            created_at TEXT NOT NULL
        )"""
    ]
    conn = get_db()
    try:
        cur = conn.cursor()
        for s in stmts:
            cur.execute(s)
        conn.commit()
    finally:
        conn.close()


init_db()


def now_iso():
    return datetime.now(timezone.utc).isoformat()


def get_auth_user():
    token = request.cookies.get("fn_session", "")
    if not token:
        auth_hdr = request.headers.get("Authorization", "")
        if auth_hdr.startswith("Bearer "):
            token = auth_hdr[7:].strip()
    if not token:
        return None
    return query_one(
        "SELECT u.id, u.name, u.email, u.plan, u.created_at FROM fn_sessions s JOIN fn_users u ON u.id = s.user_id WHERE s.token = ?",
        (token,)
    )


def require_auth(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = get_auth_user()
        if not user:
            return jsonify({"ok": False, "error": "Authentication required"}), 401
        return fn(user, *args, **kwargs)
    return wrapper


@app.after_request
def add_cors_headers(resp):
    origin = request.headers.get("Origin", "")
    if origin.startswith("chrome-extension://") or origin.startswith("extension://") or origin.startswith("https://www.youtube.com"):
        resp.headers["Access-Control-Allow-Origin"] = origin
        resp.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
        resp.headers["Access-Control-Allow-Methods"] = "GET, POST, DELETE, OPTIONS"
        resp.headers["Access-Control-Allow-Credentials"] = "true"
    return resp


def seed_starter_notebooks(user_id):
    for lec in PUBLIC_LECTURES[:2]:
        nb_id = "nb_" + secrets.token_hex(6)
        share_id = secrets.token_urlsafe(7)
        execute_sql(
            """INSERT INTO fn_notebooks (id, user_id, share_id, video_id, title, channel, source_url, primary_tag, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'Exam', ?)""",
            (nb_id, user_id, share_id, lec["slug"][:11], lec["title"], lec["channel"], lec["video_url"], now_iso())
        )


# ---------- AUTH API ----------

@app.route("/api/auth/register", methods=["POST"])
def api_register():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email or "@" not in email:
        return jsonify({"ok": False, "error": "Valid email required"}), 400
    if len(password) < 6:
        return jsonify({"ok": False, "error": "Password must be at least 6 characters"}), 400
    if not name:
        name = email.split("@")[0].replace(".", " ").title()

    if query_one("SELECT id FROM fn_users WHERE email = ?", (email,)):
        return jsonify({"ok": False, "error": "An account with this email already exists"}), 409

    user_id = "u_" + secrets.token_hex(8)
    execute_sql(
        "INSERT INTO fn_users (id, name, email, password_hash, plan, created_at) VALUES (?, ?, ?, ?, 'free', ?)",
        (user_id, name, email, generate_password_hash(password), now_iso())
    )
    seed_starter_notebooks(user_id)

    token = secrets.token_urlsafe(32)
    execute_sql("INSERT INTO fn_sessions (token, user_id, created_at) VALUES (?, ?, ?)", (token, user_id, now_iso()))

    resp = make_response(jsonify({
        "ok": True,
        "token": token,
        "user": {"id": user_id, "name": name, "email": email, "plan": "free"}
    }))
    resp.set_cookie("fn_session", token, httponly=True, samesite="Lax", max_age=60 * 60 * 24 * 30)
    return resp


@app.route("/api/auth/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    user = query_one("SELECT id, name, email, password_hash, plan FROM fn_users WHERE email = ?", (email,))
    if not user or not check_password_hash(user["password_hash"], password):
        return jsonify({"ok": False, "error": "Invalid email or password"}), 401

    token = secrets.token_urlsafe(32)
    execute_sql("INSERT INTO fn_sessions (token, user_id, created_at) VALUES (?, ?, ?)", (token, user["id"], now_iso()))
    resp = make_response(jsonify({
        "ok": True,
        "token": token,
        "user": {"id": user["id"], "name": user["name"], "email": user["email"], "plan": user["plan"]}
    }))
    resp.set_cookie("fn_session", token, httponly=True, samesite="Lax", max_age=60 * 60 * 24 * 30)
    return resp


@app.route("/api/auth/logout", methods=["POST"])
def api_logout():
    token = request.cookies.get("fn_session", "")
    if token:
        execute_sql("DELETE FROM fn_sessions WHERE token = ?", (token,))
    resp = make_response(jsonify({"ok": True}))
    resp.delete_cookie("fn_session")
    return resp


@app.route("/api/auth/me", methods=["GET"])
def api_me():
    user = get_auth_user()
    return jsonify({"ok": bool(user), "user": user})


# ---------- NOTEBOOKS & SYNC API ----------

@app.route("/api/notebooks", methods=["GET"])
@require_auth
def api_list_notebooks(user):
    rows = query_all(
        """SELECT n.id, n.share_id, n.video_id, n.title, n.channel, n.source_url, n.primary_tag, n.updated_at,
                  (SELECT COUNT(*) FROM fn_frames f WHERE f.notebook_id = n.id) AS frames_count,
                  (SELECT COUNT(*) FROM fn_frames f WHERE f.notebook_id = n.id AND f.label = 'Exam') AS exam_count
           FROM fn_notebooks n WHERE n.user_id = ? ORDER BY n.updated_at DESC""",
        (user["id"],)
    )
    return jsonify({"ok": True, "notebooks": rows})


@app.route("/api/notebooks", methods=["POST"])
@require_auth
def api_create_notebook(user):
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip() or "Untitled YouTube Lecture"
    video_id = (data.get("video_id") or secrets.token_hex(5)).strip()
    channel = (data.get("channel") or "").strip()
    source_url = (data.get("source_url") or f"https://www.youtube.com/watch?v={video_id}").strip()
    primary_tag = (data.get("primary_tag") or "Important").strip()
    nb_id = "nb_" + secrets.token_hex(6)
    share_id = secrets.token_urlsafe(7)
    execute_sql(
        """INSERT INTO fn_notebooks (id, user_id, share_id, video_id, title, channel, source_url, primary_tag, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (nb_id, user["id"], share_id, video_id, title, channel, source_url, primary_tag, now_iso())
    )
    return jsonify({"ok": True, "notebook": {"id": nb_id, "share_id": share_id, "title": title, "channel": channel, "primary_tag": primary_tag, "frames_count": 0, "exam_count": 0}}), 201


@app.route("/api/notebooks/<nb_id>", methods=["DELETE"])
@require_auth
def api_delete_notebook(user, nb_id):
    execute_sql("DELETE FROM fn_frames WHERE notebook_id = ? AND EXISTS (SELECT 1 FROM fn_notebooks n WHERE n.id = ? AND n.user_id = ?)", (nb_id, nb_id, user["id"]))
    execute_sql("DELETE FROM fn_notebooks WHERE id = ? AND user_id = ?", (nb_id, user["id"]))
    return jsonify({"ok": True})


@app.route("/api/sync/frame", methods=["POST", "OPTIONS"])
def api_sync_frame():
    if request.method == "OPTIONS":
        return "", 204
    user = get_auth_user()
    if not user:
        return jsonify({"ok": False, "error": "Provide Bearer token or sign in cookie"}), 401
    data = request.get_json(silent=True) or {}
    video_id = (data.get("video_id") or "").strip()
    image_data = data.get("image_data") or ""
    if not video_id or not image_data:
        return jsonify({"ok": False, "error": "video_id and image_data are required"}), 400
    nb = query_one("SELECT id, share_id FROM fn_notebooks WHERE user_id = ? AND video_id = ?", (user["id"], video_id))
    if not nb:
        nb_id = "nb_" + secrets.token_hex(6)
        share_id = secrets.token_urlsafe(7)
        execute_sql(
            """INSERT INTO fn_notebooks (id, user_id, share_id, video_id, title, channel, source_url, primary_tag, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'Important', ?)""",
            (nb_id, user["id"], share_id, video_id, (data.get("video_title") or "YouTube Lecture").strip(), (data.get("channel") or "").strip(), (data.get("source_url") or f"https://www.youtube.com/watch?v={video_id}").strip(), now_iso())
        )
        nb = {"id": nb_id, "share_id": share_id}
    else:
        execute_sql("UPDATE fn_notebooks SET updated_at = ? WHERE id = ?", (now_iso(), nb["id"]))

    frame_id = (data.get("id") or "fr_" + secrets.token_hex(8)).strip()
    ts = float(data.get("timestamp") or 0)
    note = (data.get("note") or "").strip()
    label = (data.get("label") or "").strip()
    source = (data.get("source") or "manual").strip()
    if query_one("SELECT id FROM fn_frames WHERE id = ?", (frame_id,)):
        execute_sql("UPDATE fn_frames SET timestamp_sec = ?, image_data = ?, note = ?, label = ? WHERE id = ?", (ts, image_data, note, label, frame_id))
    else:
        execute_sql(
            "INSERT INTO fn_frames (id, notebook_id, timestamp_sec, image_data, note, label, source, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (frame_id, nb["id"], ts, image_data, note, label, source, now_iso())
        )
    return jsonify({"ok": True, "notebook_id": nb["id"], "share_url": f"/share/{nb['share_id']}"})


@app.route("/api/feedback", methods=["POST"])
def api_feedback():
    data = request.get_json(silent=True) or {}
    msg = (data.get("message") or "").strip()
    if not msg:
        return jsonify({"ok": False, "error": "Message required"}), 400
    user = get_auth_user()
    execute_sql(
        "INSERT INTO fn_feedback (id, kind, message, user_email, created_at) VALUES (?, ?, ?, ?, ?)",
        ("fb_" + secrets.token_hex(6), (data.get("kind") or "General").strip(), msg, user["email"] if user else "", now_iso())
    )
    return jsonify({"ok": True})


# ---------- CHECKOUT & DISCOUNT API ----------

@app.route("/api/checkout/apply-code", methods=["POST"])
def api_apply_code():
    data = request.get_json(silent=True) or {}
    code = (data.get("code") or "").strip().upper()
    if code in DISCOUNT_CODES:
        return jsonify({"ok": True, "code": code, "discount": DISCOUNT_CODES[code]})
    return jsonify({"ok": False, "error": "Invalid code. Try STUDENT50 or LAUNCH20."}), 404


@app.route("/api/checkout/complete", methods=["POST"])
def api_checkout_complete():
    user = get_auth_user()
    data = request.get_json(silent=True) or {}
    plan = "pro_yearly" if data.get("billing") == "yearly" else "pro_monthly"
    if user:
        execute_sql("UPDATE fn_users SET plan = ? WHERE id = ?", (plan, user["id"]))
        return jsonify({"ok": True, "plan": plan, "user": {**user, "plan": plan}})
    return jsonify({"ok": True, "plan": plan, "message": "Demo checkout complete! Sign in to attach Pro to your account."})


# ---------- SHARED PAGE LAYOUT ----------

def _page_shell(title, body_html, active_nav=""):
    def cls(name):
        return "background:#f1efe7;color:#10231c;" if active_nav == name else "color:#3d4f47;"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{title} | FrameNote</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background:#faf9f5; color:#10231c; margin:0; line-height:1.55; }}
    .nav-wrap {{ position:sticky; top:0; z-index:40; padding:12px 16px; }}
    .nav {{ max-width:1100px; margin:0 auto; background:rgba(250,248,244,0.92); backdrop-filter:blur(10px); border:1px solid #dcd9cd; border-radius:999px; height:54px; padding:0 18px; display:flex; align-items:center; justify-content:space-between; }}
    .brand {{ display:flex; align-items:center; gap:9px; text-decoration:none; color:#10231c; font-weight:700; font-size:15px; }}
    .links {{ display:flex; align-items:center; gap:8px; }}
    .links a {{ text-decoration:none; font-size:13px; font-weight:600; padding:6px 12px; border-radius:999px; }}
    .links a:hover {{ color:#10231c; background:#f1efe7; }}
    .cta {{ background:#10231c; color:#faf9f5 !important; padding:7px 15px !important; border-radius:999px; text-decoration:none; font-size:13px; font-weight:600; }}
    .cta:hover {{ background:#d96b27 !important; }}
    .wrap {{ max-width:900px; margin:0 auto; padding:34px 20px 64px; }}
    h1 {{ font-family: Georgia, serif; font-size:38px; line-height:1.1; margin:0 0 12px; }}
    .card {{ background:#fff; border:1px solid #dcd9cd; border-radius:16px; padding:22px; margin-bottom:14px; text-decoration:none; color:inherit; display:block; }}
    .card:hover {{ border-color:#d96b27; }}
    footer {{ background:#10231c; color:#cdc9ba; margin-top:40px; padding:42px 20px; border-top:2px dashed #315b49; }}
    .fgrid {{ max-width:1100px; margin:0 auto; display:grid; grid-template-columns:repeat(auto-fit, minmax(170px,1fr)); gap:28px; }}
    footer a {{ display:block; color:#b8afa3; text-decoration:none; font-size:13px; margin:6px 0; }}
    footer a:hover {{ color:#fff; }}
    @media (max-width:720px) {{ .hide-sm {{ display:none; }} }}
  </style>
</head>
<body>
  <div class="nav-wrap">
    <nav class="nav">
      <a class="brand" href="/">
        <span style="width:28px;height:28px;border-radius:8px;background:#10231c;color:#e87f3d;display:inline-flex;align-items:center;justify-content:center;font-size:12px;">▶</span>
        FrameNote
      </a>
      <div class="links">
        <a class="hide-sm" href="/#features" style="{cls('features')}">Features</a>
        <a class="hide-sm" href="/lectures" style="{cls('lectures')}">Lecture notes</a>
        <a class="hide-sm" href="/checkout" style="{cls('pricing')}">Pricing</a>
        <a class="hide-sm" href="/blog" style="{cls('blog')}">Blog</a>
        <a class="cta" href="/download-extension">＋ Add Extension</a>
      </div>
    </nav>
  </div>
  <div class="wrap">{body_html}</div>
  <footer>
    <div class="fgrid">
      <div>
        <strong style="color:#fff;font-size:16px;">FrameNote</strong>
        <p style="font-family:Georgia,serif;font-style:italic;font-size:18px;color:#faf9f5;margin:10px 0 14px;">Turn YouTube videos into notes you'll actually use.</p>
        <a href="/download-extension" style="display:inline-block;background:#faf9f5;color:#10231c;font-weight:700;padding:8px 16px;border-radius:999px;">Add Extension (Free)</a>
      </div>
      <div>
        <div style="font-size:11px;font-weight:700;letter-spacing:0.08em;color:#6f7d76;margin-bottom:8px;">PRODUCT</div>
        <a href="/#features">Features</a>
        <a href="/#how-it-works">How it works</a>
        <a href="/checkout">Pro Checkout</a>
        <a href="/download-extension">Download Extension ZIP</a>
      </div>
      <div>
        <div style="font-size:11px;font-weight:700;letter-spacing:0.08em;color:#6f7d76;margin-bottom:8px;">GUIDES</div>
        <a href="/guides/youtube-screenshots-to-pdf">YouTube screenshots to PDF</a>
        <a href="/guides/youtube-lecture-to-pdf">YouTube lecture to PDF</a>
        <a href="/guides/notes-from-youtube-videos">Notes from YouTube videos</a>
        <a href="/guides/youtube-to-markdown">YouTube to Markdown</a>
        <a href="/guides/screenshot-extensions-compared">Screenshot extensions compared</a>
      </div>
      <div>
        <div style="font-size:11px;font-weight:700;letter-spacing:0.08em;color:#6f7d76;margin-bottom:8px;">RESOURCES &amp; LEGAL</div>
        <a href="/blog">Blog</a>
        <a href="/lectures">All lecture notes</a>
        <a href="/contact">Contact</a>
        <a href="/privacy">Privacy Policy</a>
        <a href="/terms">Terms of Service</a>
        <a href="/cookies">Cookie Policy</a>
        <a href="/llms.txt">llms.txt</a>
      </div>
    </div>
    <div style="max-width:1100px;margin:28px auto 0;padding-top:16px;border-top:1px solid #2e2721;font-size:12px;color:#6f7d76;">
      © 2026 FrameNote. All rights reserved.
    </div>
  </footer>
</body>
</html>"""


# ---------- ROUTES: DOWNLOAD EXTENSION, CHECKOUT, BLOG, GUIDES, LECTURES, LEGAL ----------

@app.route("/download-extension")
def download_extension():
    if EXTENSION_STORE_URL:
        return redirect(EXTENSION_STORE_URL)
    return send_from_directory(STATIC_DIR, "FrameNote-v3.zip", as_attachment=True, download_name="FrameNote-v3.zip")


@app.route("/install")
def install_page():
    body = """
    <h1>Install FrameNote Extension</h1>
    <p style="color:#4f6058;margin-bottom:20px;">FrameNote v3.0 works on Microsoft Edge and Google Chrome — minimal permissions, 100% local, zero watermark, unlimited PDF / Study Sheet / Obsidian / Notion exports.</p>
    <div class="card">
      <a href="/download-extension" style="display:inline-block;background:#d96b27;color:#fff;font-weight:700;padding:12px 24px;border-radius:999px;text-decoration:none;margin-bottom:16px;">⬇ Download FrameNote-v3.zip (29 KB)</a>
      <ol style="margin:0;padding-left:20px;line-height:1.9;color:#27473a;">
        <li>Extract <strong>FrameNote-v3.zip</strong> into a permanent folder.</li>
        <li>Open <code>edge://extensions</code> (Edge) or <code>chrome://extensions</code> (Chrome).</li>
        <li>Turn ON <strong>Developer mode</strong>.</li>
        <li>Click <strong>Load unpacked</strong> and select the extracted folder directly (<code>manifest.json</code> is at the root!).</li>
        <li>Pin <strong>FrameNote</strong> to your toolbar and open any YouTube lecture.</li>
      </ol>
      <div style="margin-top:16px;padding:12px 14px;background:#f1efe7;border-radius:10px;font-size:13px;color:#3d4f47;">
        <strong>What's new in v3.0:</strong> Toggleable <code>Ctrl+S</code> capture, Shutter sound, Portrait &amp; Landscape PDF export, Printable Study Sheet (<code>.html</code>), live note search, and a dedicated Settings tab.
      </div>
    </div>"""
    return _page_shell("Install Extension", body)


@app.route("/checkout")
def checkout_page():
    billing = request.args.get("billing", "monthly")
    base_price = 708.00 if billing == "yearly" else 99.00
    period = "/yr" if billing == "yearly" else "/mo"
    label = "Pro Yearly" if billing == "yearly" else "Pro Monthly"
    gst = round(base_price * 0.18, 2)
    total = round(base_price + gst, 2)
    user = get_auth_user()
    user_email = user["email"] if user else ""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Checkout — {label} | FrameNote</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{ margin:0; font-family:-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background:#141414; color:#f4f4f5; min-height:100vh; display:flex; align-items:center; justify-content:center; padding:24px; }}
    .shell {{ width:100%; max-width:940px; display:grid; grid-template-columns:1fr 1fr; gap:0; background:#1b1b1b; border:1px solid #2d2d2d; border-radius:20px; overflow:hidden; box-shadow:0 24px 60px rgba(0,0,0,0.55); }}
    .left {{ padding:38px; border-right:1px solid #2a2a2a; background:#171717; }}
    .right {{ padding:38px; background:#1d1d1d; }}
    .brand {{ display:flex; align-items:center; justify-content:space-between; margin-bottom:28px; }}
    .brand a {{ display:flex; align-items:center; gap:9px; color:#fff; text-decoration:none; font-weight:700; font-size:15px; }}
    .cur {{ background:#262626; border:1px solid #383838; color:#e4e4e7; font-size:12px; padding:5px 10px; border-radius:8px; }}
    .plan-row {{ display:flex; justify-content:space-between; align-items:baseline; margin-bottom:8px; }}
    .price {{ font-size:28px; font-weight:700; }}
    .desc {{ font-size:13px; color:#a1a1aa; line-height:1.55; margin-bottom:22px; }}
    .promo {{ display:flex; gap:8px; margin-bottom:24px; background:#202020; border:1px solid #303030; border-radius:10px; padding:6px; }}
    .promo input {{ flex:1; background:transparent; border:none; color:#fff; padding:6px 8px; outline:none; font-size:13px; }}
    .promo button {{ background:#2f2f2f; color:#fff; border:none; border-radius:7px; padding:6px 12px; font-size:12px; font-weight:600; cursor:pointer; }}
    .promo button:hover {{ background:#d96b27; }}
    .line {{ display:flex; justify-content:space-between; font-size:13.5px; color:#a1a1aa; margin:10px 0; }}
    .total {{ display:flex; justify-content:space-between; font-size:16px; font-weight:700; color:#fff; padding-top:14px; margin-top:14px; border-top:1px solid #2e2e2e; }}
    .lbl {{ display:block; font-size:12px; color:#a1a1aa; margin-bottom:6px; }}
    .inp {{ width:100%; background:#141414; border:1px solid #343434; color:#fff; padding:11px 12px; border-radius:10px; font-size:14px; margin-bottom:18px; outline:none; }}
    .inp:focus {{ border-color:#d96b27; }}
    .pm {{ border:1px solid #343434; border-radius:10px; margin-bottom:18px; overflow:hidden; }}
    .pm label {{ display:flex; align-items:center; gap:10px; padding:12px 14px; font-size:13.5px; cursor:pointer; border-bottom:1px solid #2a2a2a; }}
    .pm label:last-child {{ border-bottom:none; }}
    .pay-btn {{ width:100%; background:#d96b27; hover:background:#e87f3d; color:#fff; border:none; padding:13px; border-radius:10px; font-size:14.5px; font-weight:700; cursor:pointer; }}
    .pay-btn:hover {{ background:#e87f3d; }}
    .sec {{ text-align:center; font-size:11.5px; color:#4ade80; margin:14px 0 10px; }}
    .note {{ font-size:11px; color:#71717a; text-align:center; line-height:1.5; }}
    .toggle {{ display:flex; gap:8px; margin-bottom:20px; }}
    .toggle a {{ font-size:12px; text-decoration:none; color:#a1a1aa; padding:4px 10px; border-radius:999px; border:1px solid #343434; }}
    .toggle a.act {{ background:#faf9f5; color:#141414; font-weight:700; border-color:#faf9f5; }}
    @media (max-width:740px) {{ .shell {{ grid-template-columns:1fr; }} .left {{ border-right:none; border-bottom:1px solid #2a2a2a; }} }}
  </style>
</head>
<body>
  <div class="shell">
    <div class="left">
      <div class="brand">
        <a href="/">← FrameNote</a>
        <span class="cur">🇮🇳 Pay in INR</span>
      </div>
      <div class="toggle">
        <a href="/checkout?billing=monthly" class="{'act' if billing == 'monthly' else ''}">Monthly</a>
        <a href="/checkout?billing=yearly" class="{'act' if billing == 'yearly' else ''}">Yearly (-40%)</a>
      </div>
      <div class="plan-row">
        <strong style="font-size:18px;">{label}</strong>
        <span class="price" id="topPrice">₹{base_price:.2f}<small style="font-size:13px;color:#a1a1aa;">{period}</small></span>
      </div>
      <p class="desc">Unlimited exports, larger PDFs up to 100 pages, no watermark, reliable cloud storage, and priority support with early access to new features.</p>

      <div class="promo">
        <input id="codeInput" type="text" placeholder="Have a discount code? (try STUDENT50)" />
        <button id="applyBtn" type="button">Apply</button>
      </div>
      <div id="codeMsg" style="font-size:12px;margin:-16px 0 14px;color:#4ade80;"></div>

      <div class="line"><span>Subtotal</span><span id="subVal">₹{base_price:.2f}</span></div>
      <div class="line" id="discRow" style="display:none;color:#4ade80;"><span>Discount</span><span id="discVal">-₹0.00</span></div>
      <div class="line"><span>GST (18%)</span><span id="gstVal">₹{gst:.2f}</span></div>
      <div class="total"><span>Total</span><span id="totVal">₹{total:.2f}</span></div>
    </div>

    <div class="right">
      <form id="payForm">
        <label class="lbl">Email</label>
        <input class="inp" type="email" id="emailInp" required placeholder="you@example.com" value="{user_email}" />
        <label class="lbl">Payment Method</label>
        <div class="pm">
          <label><input type="radio" name="pm" value="upi" checked /> <strong>UPI</strong> (GPay / PhonePe / Paytm)</label>
          <label><input type="radio" name="pm" value="card" /> <strong>Card</strong> (Debit / Credit)</label>
        </div>
        <button class="pay-btn" id="payBtn" type="submit">Pay ₹{total:.2f}</button>
        <div class="sec">🛡 Secure · PCI DSS Compliant</div>
        <p class="note">Local demo mode is active until <code>RAZORPAY_KEY_ID</code> is added to <code>.env</code>. Completing this form upgrades your signed-in account in the local database.<br /><a href="/privacy" style="color:#a1a1aa;">Privacy</a> · <a href="/terms" style="color:#a1a1aa;">Terms</a></p>
        <div id="payStatus" style="margin-top:14px;text-align:center;font-size:13px;color:#4ade80;"></div>
      </form>
    </div>
  </div>
  <script>
    const base = {base_price};
    let discountRate = 0;
    function recalc() {{
      const disc = +(base * discountRate).toFixed(2);
      const subAfter = +(base - disc).toFixed(2);
      const gst = +(subAfter * 0.18).toFixed(2);
      const tot = +(subAfter + gst).toFixed(2);
      document.getElementById('discRow').style.display = disc > 0 ? 'flex' : 'none';
      document.getElementById('discVal').textContent = '-₹' + disc.toFixed(2);
      document.getElementById('subVal').textContent = '₹' + base.toFixed(2);
      document.getElementById('gstVal').textContent = '₹' + gst.toFixed(2);
      document.getElementById('totVal').textContent = '₹' + tot.toFixed(2);
      document.getElementById('payBtn').textContent = 'Pay ₹' + tot.toFixed(2);
    }}
    document.getElementById('applyBtn').addEventListener('click', async () => {{
      const code = document.getElementById('codeInput').value.trim();
      const msg = document.getElementById('codeMsg');
      const r = await fetch('/api/checkout/apply-code', {{
        method: 'POST', headers: {{'Content-Type':'application/json'}}, body: JSON.stringify({{code}})
      }});
      const d = await r.json();
      if (d.ok) {{
        discountRate = d.discount;
        msg.style.color = '#4ade80';
        msg.textContent = `Applied ${{d.code}} (${{Math.round(d.discount*100)}}% off)!`;
        recalc();
      }} else {{
        msg.style.color = '#f87171';
        msg.textContent = d.error;
      }}
    }});
    document.getElementById('payForm').addEventListener('submit', async (e) => {{
      e.preventDefault();
      const r = await fetch('/api/checkout/complete', {{
        method: 'POST', headers: {{'Content-Type':'application/json'}}, body: JSON.stringify({{billing: '{billing}'}})
      }});
      const d = await r.json();
      const st = document.getElementById('payStatus');
      st.textContent = d.ok ? '✓ Success! Account upgraded to Pro. Redirecting...' : 'Payment error.';
      if (d.ok) setTimeout(() => {{ window.location.href = '/'; }}, 1500);
    }});
  </script>
</body>
</html>"""


@app.route("/blog")
def blog_index():
    cards = ""
    for p in BLOG_POSTS:
        cards += f"""
        <a class="card" href="/blog/{p['slug']}">
          <div style="font-size:11px;font-weight:700;color:#d96b27;text-transform:uppercase;letter-spacing:0.06em;">{p['date']} · {p['read_time']}</div>
          <h3 style="margin:6px 0 6px;font-size:21px;">{p['title']}</h3>
          <p style="margin:0;color:#4f6058;font-size:14px;">{p['excerpt']}</p>
        </a>"""
    return _page_shell("Blog & Guides", f"<h1>Blog</h1><p style='color:#4f6058;margin-bottom:24px;'>Guides on capturing clean YouTube slides and building exam-ready notes.</p>{cards}", "blog")


@app.route("/blog/<slug>")
def blog_detail(slug):
    post = next((p for p in BLOG_POSTS if p["slug"] == slug), None)
    if not post:
        return _page_shell("Post Not Found", "<p>Article not found.</p>"), 404
    secs = "".join(f"<div class='card'><h3 style='margin-top:0;'>{h}</h3><p style='margin:0;color:#27473a;'>{b}</p></div>" for h, b in post["sections"])
    return _page_shell(post["title"], f"<a href='/blog' style='color:#d96b27;font-weight:600;text-decoration:none;font-size:13px;'>← All articles</a><h1 style='margin-top:10px;'>{post['title']}</h1><p style='color:#4f6058;margin-bottom:20px;'>{post['date']} · {post['read_time']}</p>{secs}", "blog")


@app.route("/guides/<slug>")
def guide_page(slug):
    g = GUIDES.get(slug)
    if not g:
        return _page_shell("Guide Not Found", "<p>Guide not found.</p>"), 404
    return _page_shell(g[0], f"<h1>{g[0]}</h1><div class='card'><p style='font-size:15px;'>{g[1]}</p><a href='/install' style='display:inline-block;margin-top:12px;background:#d96b27;color:#fff;padding:10px 20px;border-radius:999px;text-decoration:none;font-weight:700;'>Install FrameNote Extension →</a></div>")


@app.route("/lectures")
def lectures_index():
    cards = ""
    for lec in PUBLIC_LECTURES:
        cards += f"""
        <a class="card" href="/lectures/{lec['slug']}">
          <span style="font-size:11px;font-weight:700;color:#d96b27;text-transform:uppercase;letter-spacing:0.06em;">{lec['category']} · {lec['channel']}</span>
          <h3 style="font-size:20px;margin:6px 0 6px;">{lec['title']}</h3>
          <p style="font-size:13.5px;color:#4f6058;margin:0;">{lec['summary']}</p>
        </a>"""
    return _page_shell("Lecture Notes Library", f"<h1>Public Lecture Notes</h1><p style='color:#4f6058;margin-bottom:20px;'>Sample YouTube study notes curated with FrameNote v2.</p>{cards}", "lectures")


@app.route("/lectures/<slug>")
def lecture_detail(slug):
    lec = next((x for x in PUBLIC_LECTURES if x["slug"] == slug), None)
    if not lec:
        return _page_shell("Lecture Not Found", "<p>This lecture note does not exist.</p>"), 404
    items = "".join(f"<div class='card'><div style='display:flex;justify-content:space-between;margin-bottom:6px;'><strong style='color:#d96b27;'>▶ {f['ts']} — {f['heading']}</strong><span style='font-size:11px;background:#f1efe7;padding:2px 8px;border-radius:999px;font-weight:700;'>{f['label']}</span></div><p style='margin:0;color:#27473a;'>{f['note']}</p></div>" for f in lec["frames"])
    return _page_shell(lec["title"], f"<a href='/lectures' style='color:#d96b27;font-weight:600;text-decoration:none;font-size:13px;'>← All lecture notes</a><h1 style='margin-top:10px;'>{lec['title']}</h1><p style='color:#4f6058;'>{lec['channel']} · <a href='{lec['video_url']}' target='_blank' style='color:#d96b27;'>Watch on YouTube ↗</a></p><p>{lec['summary']}</p>{items}", "lectures")


@app.route("/share/<share_id>")
def public_share_page(share_id):
    nb = query_one("SELECT id, title, channel, source_url FROM fn_notebooks WHERE share_id = ?", (share_id,))
    if not nb:
        return _page_shell("Notebook Not Found", "<p>This share link does not exist.</p>"), 404
    frames = query_all("SELECT timestamp_sec, image_data, note, label FROM fn_frames WHERE notebook_id = ? ORDER BY timestamp_sec ASC", (nb["id"],))
    cards = ""
    for i, f in enumerate(frames, 1):
        ts_str = f"{int(f['timestamp_sec']//60)}:{int(f['timestamp_sec']%60):02d}"
        badge = f"<span style='background:#f9ebe2;color:#d96b27;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:700;'>{f['label']}</span>" if f["label"] else ""
        cards += f"<div class='card'><div style='display:flex;justify-content:space-between;margin-bottom:8px;'><strong style='color:#d96b27;'>▶ Frame {i} · {ts_str}</strong>{badge}</div><img src='{f['image_data']}' style='width:100%;border-radius:10px;' /><p>{f['note'] or '<em>No note added.</em>'}</p></div>"
    return _page_shell(nb["title"], f"<h1>{nb['title']}</h1><p style='color:#4f6058;'>{nb['channel']} · {len(frames)} frame(s)</p>{cards or '<div class=card>No frames synced yet.</div>'}")


@app.route("/privacy")
def privacy_page():
    return _page_shell("Privacy Policy", "<h1>Privacy Policy</h1><div class='card'><p><strong>Local-First:</strong> Captures and notes stay inside your browser (IndexedDB) unless you sign in and sync.</p><p><strong>No Selling Data:</strong> We never sell your notes, email, or browsing history to third parties.</p></div>")


@app.route("/terms")
def terms_page():
    return _page_shell("Terms of Service", "<h1>Terms of Service</h1><div class='card'><p>FrameNote is for personal study and educational revision. Respect content creators' rights when sharing notes.</p></div>")


@app.route("/cookies")
def cookies_page():
    return _page_shell("Cookie Policy", "<h1>Cookie Policy</h1><div class='card'><p>FrameNote uses only one essential HTTP-only session cookie (<code>fn_session</code>) when you sign in. No third-party ad tracking cookies.</p></div>")


@app.route("/contact")
def contact_page():
    return _page_shell("Contact & Support", "<h1>Contact</h1><div class='card'><p>Use the Feedback button on the homepage or email <strong>support@framenote.app</strong>.</p></div>")


@app.route("/llms.txt")
def llms_txt():
    return Response("# FrameNote\nYouTube frames & notes to PDF/Obsidian/Notion/Markdown.\n- /lectures\n- /blog\n- /checkout\n- /install\n- /privacy\n- /terms\n", mimetype="text/plain")


@app.route("/robots.txt")
def robots_txt():
    return Response("User-agent: *\nAllow: /\nSitemap: /sitemap.xml\n", mimetype="text/plain")


@app.route("/sitemap.xml")
def sitemap_xml():
    base = request.url_root.rstrip("/")
    urls = ["/", "/lectures", "/blog", "/install", "/checkout", "/privacy", "/terms", "/cookies", "/contact"] + [f"/lectures/{l['slug']}" for l in PUBLIC_LECTURES] + [f"/blog/{p['slug']}" for p in BLOG_POSTS]
    items = "".join(f"<url><loc>{base}{u}</loc></url>" for u in urls)
    return Response(f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{items}</urlset>', mimetype="application/xml")


@app.route("/")
def home():
    return render_template("index.html")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=os.environ.get("FLASK_DEBUG") == "1")