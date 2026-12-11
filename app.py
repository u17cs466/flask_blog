"""Simple Flask blog with an admin portal for writing posts."""
import os
import re
import secrets
import sqlite3
from datetime import datetime
from functools import wraps
from dotenv import load_dotenv


from flask import (Flask, abort, flash, g, redirect, render_template, request,
                   session, url_for)

load_dotenv()

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-this-secret-key")
DB_PATH = os.environ.get("DB_PATH", os.path.join(app.root_path, "data", "blog.db"))
ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")
BLOG_NAME = os.environ.get("BLOG_NAME", "Srikanth's DevOps Blog")


# ---------------- Database ----------------
def get_db():
    if "db" not in g:
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    db.execute(
        """CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            slug TEXT UNIQUE NOT NULL,
            summary TEXT,
            content TEXT NOT NULL,
            tags TEXT,
            published INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )"""
    )
    db.commit()


with app.app_context():
    init_db()


def slugify(text):
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "post"


def unique_slug(title, post_id=None):
    base = slugify(title)
    slug, n = base, 2
    while True:
        row = get_db().execute("SELECT id FROM posts WHERE slug = ?", (slug,)).fetchone()
        if row is None or row["id"] == post_id:
            return slug
        slug = f"{base}-{n}"
        n += 1


# ---------------- Template helpers ----------------
@app.template_filter("paragraphs")
def paragraphs(text):
    """Split text on blank lines so posts keep their paragraphs."""
    return [p.strip() for p in re.split(r"\n\s*\n", text or "") if p.strip()]


@app.template_filter("nicedate")
def nicedate(value):
    try:
        return datetime.fromisoformat(value).strftime("%b %d, %Y")
    except (TypeError, ValueError):
        return value


@app.context_processor
def inject_globals():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(16)
    return {"blog_name": BLOG_NAME, "year": datetime.now().year,
            "logged_in": session.get("admin", False), "csrf_token": session["csrf_token"]}


# ---------------- Auth ----------------
def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("admin"):
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def check_csrf():
    if request.form.get("csrf_token") != session.get("csrf_token"):
        abort(400, "Invalid form token. Please reload the page and try again.")


@app.route("/admin/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        check_csrf()
        user_ok = secrets.compare_digest(request.form.get("username", ""), ADMIN_USERNAME)
        pass_ok = secrets.compare_digest(request.form.get("password", ""), ADMIN_PASSWORD)
        if user_ok and pass_ok:
            session["admin"] = True
            flash("Welcome back!", "success")
            nxt = request.args.get("next", "")
            return redirect(nxt if nxt.startswith("/admin") else url_for("dashboard"))
        flash("Wrong username or password.", "error")
    return render_template("admin/login.html")


@app.route("/admin/logout")
def logout():
    session.pop("admin", None)
    flash("You have been logged out.", "success")
    return redirect(url_for("index"))


# ---------------- Public pages ----------------
@app.route("/")
def index():
    q = request.args.get("q", "").strip()
    sql = "SELECT * FROM posts WHERE published = 1"
    params = []
    if q:
        sql += " AND (title LIKE ? OR content LIKE ? OR tags LIKE ?)"
        params = [f"%{q}%"] * 3
    posts = get_db().execute(sql + " ORDER BY created_at DESC", params).fetchall()
    return render_template("index.html", posts=posts, q=q)


@app.route("/post/<slug>")
def post(slug):
    row = get_db().execute("SELECT * FROM posts WHERE slug = ?", (slug,)).fetchone()
    if row is None or (not row["published"] and not session.get("admin")):
        abort(404)
    return render_template("post.html", post=row)


@app.route("/tag/<tag>")
def tag(tag):
    posts = get_db().execute(
        "SELECT * FROM posts WHERE published = 1 AND (',' || REPLACE(tags, ' ', '') || ',') LIKE ? "
        "ORDER BY created_at DESC", (f"%,{tag},%",)).fetchall()
    return render_template("index.html", posts=posts, tag=tag, q="")


@app.route("/about")
def about():
    return render_template("about.html")


@app.route("/health")
def health():
    return {"status": "ok"}


# ---------------- Admin portal ----------------
@app.route("/admin")
@login_required
def dashboard():
    posts = get_db().execute("SELECT * FROM posts ORDER BY created_at DESC").fetchall()
    return render_template("admin/dashboard.html", posts=posts)


def read_form():
    data = {
        "title": request.form.get("title", "").strip(),
        "summary": request.form.get("summary", "").strip(),
        "content": request.form.get("content", "").strip(),
        "tags": ", ".join(t.strip() for t in request.form.get("tags", "").split(",") if t.strip()),
        "published": 1 if request.form.get("published") else 0,
    }
    errors = []
    if not data["title"]:
        errors.append("Title is required.")
    if len(data["title"]) > 200:
        errors.append("Title must be under 200 characters.")
    if not data["content"]:
        errors.append("Content is required.")
    return data, errors


@app.route("/admin/new", methods=["GET", "POST"])
@login_required
def new_post():
    if request.method == "POST":
        check_csrf()
        data, errors = read_form()
        if errors:
            for e in errors:
                flash(e, "error")
            return render_template("admin/editor.html", post=data, mode="new")
        now = datetime.now().isoformat(timespec="seconds")
        slug = unique_slug(data["title"])
        db = get_db()
        db.execute(
            "INSERT INTO posts (title, slug, summary, content, tags, published, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (data["title"], slug, data["summary"], data["content"], data["tags"],
             data["published"], now, now))
        db.commit()
        flash("Post published!" if data["published"] else "Draft saved.", "success")
        return redirect(url_for("dashboard"))
    return render_template("admin/editor.html", post={"published": 1}, mode="new")


@app.route("/admin/edit/<int:post_id>", methods=["GET", "POST"])
@login_required
def edit_post(post_id):
    db = get_db()
    row = db.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
    if row is None:
        abort(404)
    if request.method == "POST":
        check_csrf()
        data, errors = read_form()
        if errors:
            for e in errors:
                flash(e, "error")
            data["id"] = post_id
            return render_template("admin/editor.html", post=data, mode="edit")
        db.execute(
            "UPDATE posts SET title=?, slug=?, summary=?, content=?, tags=?, published=?, updated_at=? "
            "WHERE id=?",
            (data["title"], unique_slug(data["title"], post_id), data["summary"], data["content"],
             data["tags"], data["published"], datetime.now().isoformat(timespec="seconds"), post_id))
        db.commit()
        flash("Post updated.", "success")
        return redirect(url_for("dashboard"))
    return render_template("admin/editor.html", post=row, mode="edit")


@app.route("/admin/delete/<int:post_id>", methods=["POST"])
@login_required
def delete_post(post_id):
    check_csrf()
    db = get_db()
    db.execute("DELETE FROM posts WHERE id = ?", (post_id,))
    db.commit()
    flash("Post deleted.", "success")
    return redirect(url_for("dashboard"))


@app.errorhandler(404)
def not_found(_e):
    return render_template("404.html"), 404


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5050))
    app.run(host="0.0.0.0", port=port, debug=os.environ.get("FLASK_DEBUG") == "1")

