"""Pages anyone can open."""
import secrets

from flask import (Blueprint, abort, current_app, flash, redirect, render_template, request,
                   send_from_directory, session, url_for)

from . import limits, services
from .db import get_db
from .i18n import LANGUAGES, translate as _
from .services import to_int

bp = Blueprint("public", __name__)
# No 0/O or 1/I, so a reference can be read out over the phone.
REF_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


@bp.get("/")
def home():
    districts = get_db().execute(
        "SELECT d.*, COUNT(DISTINCT m.id) AS mandals, COUNT(v.id) AS villages "
        "FROM districts d LEFT JOIN mandals m ON m.district_id = d.id "
        "LEFT JOIN villages v ON v.mandal_id = m.id GROUP BY d.id ORDER BY d.name").fetchall()
    return render_template("home.html", districts=districts)


@bp.get("/find")
def find():
    """Open the most specific place that was picked."""
    for key in ("village", "mandal", "district"):
        value = to_int(request.args.get(key))
        if value:
            return redirect(url_for(f"public.{key}", item_id=value))
    flash(_("Choose a district first."), "error")
    return redirect(url_for("public.home"))


@bp.get("/districts/<int:item_id>")
def district(item_id):
    db = get_db()
    row = db.execute("SELECT * FROM districts WHERE id = ?", (item_id,)).fetchone() or abort(404)
    villages = db.execute(
        "SELECT v.id, v.name, v.mandal_id FROM villages v JOIN mandals m ON m.id = v.mandal_id "
        "WHERE m.district_id = ? ORDER BY v.name", (item_id,)).fetchall()
    mandals = db.execute("SELECT * FROM mandals WHERE district_id = ? ORDER BY name",
                         (item_id,)).fetchall()
    return render_template("district.html", district=row, mandals=mandals, villages=villages)


@bp.get("/mandals/<int:item_id>")
def mandal(item_id):
    db = get_db()
    row = db.execute("SELECT m.*, d.name AS district FROM mandals m "
                     "JOIN districts d ON d.id = m.district_id WHERE m.id = ?",
                     (item_id,)).fetchone() or abort(404)
    leaders = {r["role"]: r for r in db.execute(
        services.REP_SELECT + " WHERE r.mandal_id = ? AND r.role IN ('mpp', 'zptc')", (item_id,))}
    members = {r["segment_id"]: r for r in db.execute(
        services.REP_SELECT + " WHERE r.mandal_id = ? AND r.role = 'mptc'", (item_id,))}
    segments = db.execute("SELECT * FROM segments WHERE mandal_id = ? ORDER BY name",
                          (item_id,)).fetchall()
    villages = db.execute("SELECT * FROM villages WHERE mandal_id = ? ORDER BY name",
                          (item_id,)).fetchall()
    return render_template("mandal.html", mandal=row, leaders=leaders, members=members,
                           segments=segments, villages=villages)


@bp.get("/villages/<int:item_id>")
def village(item_id):
    db = get_db()
    row = services.get_village(db, item_id) or abort(404)
    seats, wards = services.village_reps(db, row)
    return render_template("village.html", village=row, seats=seats, wards=wards)


@bp.get("/representatives/<int:item_id>")
def representative(item_id):
    db = get_db()
    rep = services.get_rep(db, item_id) or abort(404)
    achievements = db.execute("SELECT * FROM achievements WHERE rep_id = ? "
                              "ORDER BY year IS NULL, year DESC, id DESC", (item_id,)).fetchall()
    media = db.execute("SELECT * FROM media WHERE rep_id = ? ORDER BY id DESC", (item_id,)).fetchall()
    # Shared links need full addresses. The hosting proxy hides that visitors use HTTPS.
    scheme = "https" if current_app.config["SESSION_COOKIE_SECURE"] else request.scheme
    page_url = url_for("public.representative", item_id=item_id, _external=True, _scheme=scheme)
    photo_url = rep["photo"] and url_for("public.photo", name=rep["photo"], _external=True, _scheme=scheme)
    return render_template("representative.html", rep=rep, achievements=achievements,
                           page_url=page_url, photo_url=photo_url,
                           images=[m for m in media if m["kind"] == "image"],
                           videos=[m for m in media if m["kind"] != "image"])


@bp.get("/search")
def search():
    q = request.args.get("q", "").strip()[:80]
    role = request.args.get("role", "")
    role = role if role in services.ROLES else ""
    district_id = to_int(request.args.get("district"))
    page = min(to_int(request.args.get("page")) or 1, 10_000)
    rows, total = services.search_reps(get_db(), q, role, district_id, page=page)
    districts = get_db().execute("SELECT id, name FROM districts ORDER BY name").fetchall()
    return render_template("search.html", reps=rows, total=total, page=page, q=q, role=role,
                           district_id=district_id, districts=districts,
                           pages=max(1, -(-total // services.PAGE_SIZE)))


@bp.route("/grievances/new", methods=["GET", "POST"])
def new_grievance():
    db = get_db()
    village_id = to_int(request.values.get("village"))
    place = services.get_village(db, village_id) if village_id else None
    errors = []
    if request.method == "POST":
        name = " ".join(request.form.get("name", "").split())
        phone = services.clean_phone(request.form.get("phone"))
        category = request.form.get("category")
        description = request.form.get("description", "").strip()
        limit_key = ("grievance", request.remote_addr)
        if not place:
            errors.append(_("Choose your village."))
        if not 2 <= len(name) <= 100:
            errors.append(_("Enter your name."))
        if not phone:
            errors.append(_("Enter a 10-digit mobile number."))
        if category not in services.CATEGORIES:
            errors.append(_("Choose what the problem is about."))
        if not 10 <= len(description) <= 2000:
            errors.append(_("Describe the problem in 10 to 2000 characters."))
        if not errors:
            if limits.is_limited(limit_key, 5, 3600):
                abort(429, "Too many grievances sent from this connection. Try again in an hour.")
            ref = "".join(secrets.choice(REF_ALPHABET) for _i in range(10))
            with db:
                db.execute("INSERT INTO grievances (ref, village_id, name, phone, category, description) "
                           "VALUES (?, ?, ?, ?, ?, ?)",
                           (ref, place["id"], name, phone, category, description))
            limits.record(limit_key)
            flash(_("Grievance sent. Write down the reference number to check it later."), "success")
            return redirect(url_for("public.track_grievance", ref=ref))
    districts = db.execute("SELECT id, name FROM districts ORDER BY name").fetchall()
    return render_template("grievance_new.html", place=place, errors=errors,
                           districts=districts), 400 if errors else 200


@bp.get("/grievances/track")
def track_grievance():
    ref = request.args.get("ref", "").strip().upper()
    grievance = None
    if ref:
        # Name, phone and description stay private; a reference shows progress only.
        grievance = get_db().execute(
            "SELECT g.ref, g.category, g.status, g.response, g.created_at, g.updated_at, "
            "v.name AS village FROM grievances g JOIN villages v ON v.id = g.village_id "
            "WHERE g.ref = ?", (ref,)).fetchone()
    return render_template("grievance_track.html", ref=ref, grievance=grievance)


@bp.get("/language/<code>")
def language(code):
    if code not in LANGUAGES:
        abort(404)
    session["lang"] = code
    target = request.args.get("next", "/")
    # Only follow paths on this site.
    if not target.startswith("/") or target.startswith("//") or "\\" in target:
        target = "/"
    return redirect(target)


@bp.get("/photos/<name>")
def photo(name):
    return send_from_directory(current_app.config["UPLOADS"], name, max_age=86400)
