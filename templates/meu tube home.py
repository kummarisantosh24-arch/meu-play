from datetime import datetime
from contextlib import contextmanager

from flask import Flask, flash, request, url_for, render_template_string, session
from flask.helpers import redirect

app = Flask(__name__)

DB_PATH = "videos.db"


@contextmanager
def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def current_user():
    username = session.get("username")
    with db() as con:
        if username:
            user = con.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        else:
            user = con.execute("SELECT * FROM users ORDER BY id LIMIT 1").fetchone()
    if user:
        session["username"] = user["username"]
        return user
    raise RuntimeError("No demo account exists. Create an account first.")


def page(template, **context):
    return render_template_string(template, **context)


def activity_action(con, user_id, video_id, mapped, kind, new):
    if new and kind in {"like", "watchlater", "saved"}:
        con.execute(
            "DELETE FROM activity WHERE user_id=? AND video_id=? AND kind=?",
            (user_id, video_id, mapped)
        )
        flash("Removed from your " + mapped + " list.")
    else:
        con.execute(
            "INSERT OR IGNORE INTO activity(user_id, video_id, kind, created_at) VALUES(?,?,?,?)",
            (user_id, video_id, mapped, datetime.now().isoformat(timespec="seconds"))
        )
        if kind != "history":
            flash("Updated your " + mapped + " list.")

    return redirect(url_for("watch", video_id=video_id))

LIBRARY_TABS = [
    ("saved", "Saved Videos"), ("history", "History"), ("liked", "Liked Videos"),
    ("downloads", "Downloads"), ("watchlater", "Watch Later"), ("sounds", "Saved Sounds/Songs")
]
@app.route("/library")
def library():
    selected = request.args.get("tab", "saved")
    if selected not in {x[0] for x in LIBRARY_TABS}:
        selected = "saved"
    user_id = current_user()["id"]
    with db() as con:
        if selected == "downloads":
            # Browsers cannot report every download to this app; show owned uploads as available downloads.
            videos = con.execute("""SELECT videos.*, users.display_name FROM videos JOIN users ON users.id=videos.user_id
                                    WHERE videos.user_id=? ORDER BY videos.id DESC""", (user_id,)).fetchall()
        elif selected == "sounds":
            videos = []
        else:
            videos = con.execute("""SELECT videos.*, users.display_name FROM videos JOIN users ON users.id=videos.user_id
                JOIN activity ON activity.video_id=videos.id
                WHERE activity.user_id=? AND activity.kind=? ORDER BY activity.id DESC""",
                (user_id, selected)).fetchall()
    if selected == "downloads":
        template = r"""<h1>Downloads</h1><p class="muted">Download files to your device. Browser downloads are not automatically synced to this library.</p>
        {% if videos %}<div class="grid">{% for v in videos %}<article class="card"><div class="thumb">{% if v.media_type=='image' %}<img src="/uploads/{{v.filename}}">{% else %}<video preload="metadata" src="/uploads/{{v.filename}}"></video>{% endif %}</div><h3>{{v.title}}</h3><a class="btn secondary" href="/uploads/{{v.filename}}" download>↓ Download</a></article>{% endfor %}</div>{% else %}<div class="empty">No uploads available to download.</div>{% endif %}"""
        return page(template, videos=videos, title="Downloads")
    if selected == "sounds":
        template = r"""<h1>Saved Sounds/Songs</h1><div class="empty"><h3>Sound bookmarks are not enabled yet</h3><p>Only save audio you own or have permission to use. Add a sound library and licensing workflow to enable this feature.</p></div>"""
        return page(template, title="Saved Sounds")
    template = r"""<h1>Library</h1>
    <nav class="library-tabs">{% for tab, label in tabs %}<a class="{% if selected == tab %}active{% endif %}" href="/library?tab={{ tab }}">{{ label }}</a>{% endfor %}</nav>
    {% if videos %}<div class="grid">{% for v in videos %}<article class="card"><a href="/watch/{{ v.id }}"><div class="thumb">{% if v.media_type == 'image' %}<img src="/uploads/{{ v.filename }}">{% else %}<video preload="metadata" src="/uploads/{{ v.filename }}"></video>{% endif %}</div><h3>{{ v.title }}</h3></a><p>{{ v.display_name }}</p></article>{% endfor %}</div>{% else %}<div class="empty">Nothing saved in this list yet.</div>{% endif %}"""
    return page(template, videos=videos, selected=selected, tabs=LIBRARY_TABS, title="Library")

@app.route("/profile")
def profile():
    user = current_user()
    template = r"""<h1>{{ user.display_name }}</h1><p>@{{ user.username }}</p>{% if user.bio %}<p>{{ user.bio }}</p>{% endif %}<a class="btn secondary" href="{{ url_for('edit_profile') }}">Edit profile</a>"""
    return page(template, user=user, title="Profile")

EDIT_PROFILE_TEMPLATE = r"""<h1>Edit profile</h1>
<form method="post" class="profile-form">
    <label>Username <input name="username" value="{{ user.username }}" required></label>
    <label>Display name <input name="display_name" value="{{ user.display_name }}" required></label>
    <label>Bio <textarea name="bio">{{ user.bio or '' }}</textarea></label>
    <button class="btn" type="submit">Save profile</button>
    <a class="btn secondary" href="{{ url_for('profile') }}">Cancel</a>
</form>"""


@app.route("/profile/edit", methods=["GET", "POST"])
def edit_profile():
    user = current_user()
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        display_name = request.form.get("display_name", "").strip()
        bio = request.form.get("bio", "").strip()
        if not username or not display_name:
            flash("Username and display name are required.")
            return redirect(url_for("edit_profile"))
        try:
            with db() as con:
                con.execute("UPDATE users SET username=?, display_name=?, bio=? WHERE id=?",
                            (username, display_name, bio, user["id"]))
            session["username"] = username
            flash("Profile updated.")
            return redirect(url_for("profile"))
        except sqlite3.IntegrityError:
            flash("That username is already in use.")
            return redirect(url_for("edit_profile"))
    return page(EDIT_PROFILE_TEMPLATE, user=user, title="Edit profile")

SETTINGS_TEMPLATE = r"""<h1>Settings</h1>
<form method="post" class="settings-form">
    <label><input type="checkbox" name="private_profile" value="1" {% if private_profile %}checked{% endif %}> Private profile</label>
    <button class="btn" type="submit">Save preferences</button>
</form>"""


@app.route("/settings", methods=["GET", "POST"])
def settings():
    user_id = current_user()["id"]
    if request.method == "POST":
        value = "1" if request.form.get("private_profile") == "1" else "0"
        with db() as con:
            con.execute("""INSERT INTO settings(user_id,setting_key,setting_value) VALUES(?,?,?)
                           ON CONFLICT(user_id,setting_key) DO UPDATE SET setting_value=excluded.setting_value""",
                        (user_id, "private_profile", value))
        flash("Preferences saved.")
        return redirect(url_for("settings"))
    with db() as con:
        row = con.execute("SELECT setting_value FROM settings WHERE user_id=? AND setting_key='private_profile'",
                          (user_id,)).fetchone()
    return page(SETTINGS_TEMPLATE, private_profile=bool(row and row["setting_value"] == "1"), title="Settings")

ACCOUNTS_TEMPLATE = r"""<h1>Accounts</h1>
<p class="muted">Switch between local demo accounts or create a new one.</p>
{% if accounts %}
<ul class="accounts-list">
    {% for account in accounts %}
    <li>
        <strong>{{ account.display_name }}</strong> (@{{ account.username }})
        <form method="post" action="{{ url_for('switch_account') }}">
            <input type="hidden" name="username" value="{{ account.username }}">
            <button class="btn secondary" type="submit">Switch</button>
        </form>
    </li>
    {% endfor %}
</ul>
{% else %}
<div class="empty">No accounts exist yet.</div>
{% endif %}
<form method="post" action="{{ url_for('create_account') }}" class="account-create">
    <label>Username <input name="username" required></label>
    <label>Display name <input name="display_name" required></label>
    <button class="btn" type="submit">Create account</button>
</form>"""

@app.route("/accounts")
def accounts():
    with db() as con:
        all_accounts = con.execute("SELECT * FROM users ORDER BY id").fetchall()
    return page(ACCOUNTS_TEMPLATE, accounts=all_accounts, title="Accounts")

@app.route("/accounts/switch", methods=["POST"])
def switch_account():
    username = request.form.get("username", "")
    with db() as con:
        found = con.execute("SELECT username FROM users WHERE username=?", (username,)).fetchone()
    if found:
        session["username"] = username
        flash("Switched local demo account.")
    return redirect(url_for("accounts"))

@app.route("/accounts/create", methods=["POST"])
def create_account():
    username = request.form.get("username", "").strip()
    display_name = request.form.get("display_name", "").strip()
    if not username or not display_name:
        flash("Enter a username and display name.")
        return redirect(url_for("accounts"))
    try:
        with db() as con:
            con.execute("INSERT INTO users(username,display_name,bio,created_at) VALUES(?,?,?,?)",
                        (username, display_name, "", datetime.now().isoformat(timespec="seconds")))
        session["username"] = username
        flash("Account created. Add authentication before using this app publicly.")
    except sqlite3.IntegrityError:
        flash("That username already exists.")
    return redirect(url_for("accounts"))

@app.route("/terms")
def terms():
    class TERMS_TEMPLATE:
        ...

    return page(TERMS_TEMPLATE, title="Terms and Conditions")

@app.route("/privacy")
def privacy():
    return page(r"""<h1>Privacy Policy</h1><p>Your privacy information will be displayed here.</p>""", title="Privacy Policy")

@app.errorhandler(413)
def too_large(_error):
    return "Upload is too large. Current demo limit is 500 MB.", 413

from datetime import datetime
from flask import (
    request, redirect, url_for, flash,
    session
)
import sqlite3

DB_PATH = "videos.db"


@app.route("/activity/<int:video_id>/<kind>", methods=["POST"])
def update_activity(video_id, kind):
    user_id = session.get("user_id")

    if not user_id:
        flash("Please log in first.")
        return redirect(url_for("home"))

    allowed_kinds = {
        "history": "history",
        "watch_later": "watch_later",
        "liked": "liked"
    }

    mapped = allowed_kinds.get(kind)

    if mapped is None:
        flash("Invalid activity type.")
        return redirect(url_for("home"))

    with sqlite3.connect(DB_PATH) as con:
        con.execute(
            """
            INSERT OR IGNORE INTO activity
                (user_id, video_id, kind, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (
                user_id,
                video_id,
                mapped,
                datetime.now().isoformat()
            )
        )

    if kind != "history":
        flash("Updated your " + mapped + " list.")

    return redirect(url_for("watch", video_id=video_id))