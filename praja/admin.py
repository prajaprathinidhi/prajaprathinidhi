"""Admin panel: representatives, locations, CSV and grievances."""
import csv
import io
import secrets
import sqlite3
from pathlib import Path

from flask import (Blueprint, Response, abort, current_app, flash, g, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from . import limits, services
from .db import get_db
from .services import to_int

bp = Blueprint("admin", __name__)
# Checked when the username is unknown, so both cases take the same time.
DUMMY_HASH = generate_password_hash(secrets.token_hex(16))


@bp.before_request
def require_login():
    g.admin = get_db().execute("SELECT id, username FROM admins WHERE id = ?",
                               (session.get("admin_id"),)).fetchone()
    if g.admin is None and request.endpoint != "admin.login":
        return redirect(url_for("admin.login"))


@bp.after_request
def no_cache(response):
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.admin:
        return redirect(url_for("admin.dashboard"))
    if request.method == "POST":
        key = ("login", request.remote_addr)
        if limits.is_limited(key, 5, 900):
            abort(429, "Too many failed sign-ins. Try again in 15 minutes.")
        row = get_db().execute("SELECT * FROM admins WHERE username = ?",
                               (request.form.get("username", "").strip(),)).fetchone()
        matches = check_password_hash(row["password_hash"] if row else DUMMY_HASH,
                                      request.form.get("password", ""))
        if row and matches:
            limits.reset(key)
            language = session.get("lang")
            session.clear()
            session["admin_id"] = row["id"]
            if language:
                session["lang"] = language
            return redirect(url_for("admin.dashboard"))
        limits.record(key)
        flash("Wrong username or password.", "error")
    no_admin = get_db().execute("SELECT 1 FROM admins LIMIT 1").fetchone() is None
    return render_template("admin/login.html", no_admin=no_admin)


@bp.post("/logout")
def logout():
    session.pop("admin_id", None)
    return redirect(url_for("public.home"))


@bp.get("/")
def dashboard():
    db = get_db()
    counts = dict(db.execute("SELECT status, COUNT(*) FROM grievances GROUP BY status").fetchall())
    expired = db.execute("SELECT COUNT(*) FROM representatives WHERE term_end < date('now')").fetchone()[0]
    return render_template("admin/dashboard.html", coverage=services.coverage(db),
                           counts=counts, expired=expired)


# ---------- representatives ----------

@bp.get("/representatives")
def reps():
    q = request.args.get("q", "").strip()[:80]
    role = request.args.get("role", "")
    page = min(to_int(request.args.get("page")) or 1, 10_000)
    rows, total = services.search_reps(get_db(), q, role, page=page)
    return render_template("admin/reps.html", reps=rows, total=total, q=q, role=role, page=page,
                           pages=max(1, -(-total // services.PAGE_SIZE)))


def image_type(head):
    """The file extension for an image, judged by its first bytes, or None."""
    if head.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return None


def video_type(head):
    if head[4:8] == b"ftyp" and head[8:12] != b"qt  ":
        return "mp4"
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return "webm"
    return None


def store_upload(upload, find_type):
    """Save an upload under a random name. Returns the name, or None if the type is wrong."""
    extension = find_type(upload.stream.read(16))
    if not extension:
        return None
    upload.stream.seek(0)
    name = f"{secrets.token_hex(12)}.{extension}"
    upload.save(Path(current_app.config["UPLOADS"]) / name)
    return name


def chosen_files(field):
    return [upload for upload in request.files.getlist(field) if upload.filename]


def delete_files(names):
    for name in names:
        if name:
            (Path(current_app.config["UPLOADS"]) / name).unlink(missing_ok=True)


@bp.route("/representatives/new", methods=["GET", "POST"])
@bp.route("/representatives/<int:rep_id>", methods=["GET", "POST"])
def edit_rep(rep_id=None):
    db = get_db()
    rep = None
    if rep_id:
        rep = services.get_rep(db, rep_id) or abort(404)
    errors = []
    if request.method == "POST":
        data, errors = services.clean_rep(db, request.form)
        if not errors:
            holder = services.seat_holder(db, data)
            if holder and holder["id"] != rep_id:
                errors.append(f"{holder['name']} already holds this seat. "
                              "Edit or delete that record instead.")
        new_files = []
        if not errors:
            for field, label in (("photo", "photo"), ("cover", "background image")):
                files = chosen_files(field)
                if files:
                    data[field] = store_upload(files[0], image_type)
                    if data[field]:
                        new_files.append(data[field])
                    else:
                        errors.append(f"The {label} must be a JPG, PNG or WebP image.")
                elif request.form.get(f"remove_{field}"):
                    data[field] = None
        if not errors:
            try:
                with db:
                    saved_id = services.save_rep(db, data, rep_id)
            except sqlite3.IntegrityError:
                errors.append("Someone else was just saved in this seat. Reload and check.")
        if errors:
            delete_files(new_files)
        else:
            if rep:
                delete_files(rep[field] for field in ("photo", "cover") if field in data)
            flash(f"Saved {data['name']}.", "success")
            if rep:
                return redirect(url_for("admin.reps"))
            return redirect(url_for("admin.profile", rep_id=saved_id))
    districts = db.execute("SELECT id, name FROM districts ORDER BY name").fetchall()
    values = request.form if request.method == "POST" else (dict(rep) if rep else request.args)
    if request.method == "GET" and rep and rep["is_sample"]:
        # Saving makes the record real, so sample text must not be saved with it.
        values |= dict.fromkeys(services.PROFILE_FIELDS)
    return render_template("admin/rep_form.html", rep=rep, values=values, errors=errors,
                           districts=districts), 400 if errors else 200


@bp.post("/representatives/<int:rep_id>/delete")
def delete_rep(rep_id):
    db = get_db()
    rep = services.get_rep(db, rep_id) or abort(404)
    files = services.rep_files(db, "r.id = ?", rep_id)
    with db:
        db.execute("DELETE FROM representatives WHERE id = ?", (rep_id,))
    delete_files(files)
    flash(f"Deleted {rep['name']}. The seat now shows as vacant.", "success")
    return redirect(url_for("admin.reps"))


# ---------- achievements, photos and videos ----------

@bp.get("/representatives/<int:rep_id>/profile")
def profile(rep_id, errors=(), form=None):
    db = get_db()
    rep = services.get_rep(db, rep_id) or abort(404)
    return render_template(
        "admin/profile.html", rep=rep, errors=errors, form=form or {},
        achievements=db.execute("SELECT * FROM achievements WHERE rep_id = ? "
                                "ORDER BY year IS NULL, year DESC, id DESC", (rep_id,)).fetchall(),
        media=db.execute("SELECT * FROM media WHERE rep_id = ? ORDER BY id DESC", (rep_id,)).fetchall(),
    ), 400 if errors else 200


def touch(db, rep_id):
    db.execute("UPDATE representatives SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (rep_id,))


@bp.post("/representatives/<int:rep_id>/achievements")
def add_achievement(rep_id):
    db = get_db()
    services.get_rep(db, rep_id) or abort(404)
    data, errors = services.clean_achievement(request.form)
    if errors:
        return profile(rep_id, errors, request.form)
    with db:
        db.execute("INSERT INTO achievements (rep_id, title, year, description, link) "
                   "VALUES (?, ?, ?, ?, ?)", (rep_id, *data.values()))
        touch(db, rep_id)
    flash("Achievement added.", "success")
    return redirect(url_for("admin.profile", rep_id=rep_id))


@bp.post("/achievements/<int:item_id>/delete")
def delete_achievement(item_id):
    db = get_db()
    row = db.execute("SELECT rep_id FROM achievements WHERE id = ?", (item_id,)).fetchone() or abort(404)
    with db:
        db.execute("DELETE FROM achievements WHERE id = ?", (item_id,))
        touch(db, row["rep_id"])
    flash("Achievement deleted.", "success")
    return redirect(url_for("admin.profile", rep_id=row["rep_id"]))


@bp.post("/representatives/<int:rep_id>/media")
def add_media(rep_id):
    db = get_db()
    services.get_rep(db, rep_id) or abort(404)
    caption = " ".join(request.form.get("caption", "").split())[:200]
    link = request.form.get("youtube", "").strip()
    images, videos = chosen_files("images"), chosen_files("video")
    items, errors = [], []
    if link:
        video = services.youtube_id(link)
        if video:
            items.append(("youtube", video))
        else:
            errors.append("That is not a YouTube video link. Copy it from the video's Share button.")
    for uploads, kind, find_type, wanted in ((images, "image", image_type, "JPG, PNG or WebP image"),
                                             (videos, "video", video_type, "MP4 or WebM video")):
        for upload in uploads:
            name = None if errors else store_upload(upload, find_type)
            if name:
                items.append((kind, name))
            elif not errors:
                errors.append(f"{upload.filename} is not a {wanted}.")
    if not items and not errors:
        errors.append("Choose a file or paste a YouTube link.")
    if errors:
        delete_files(source for kind, source in items if kind != "youtube")
        return profile(rep_id, errors, request.form)
    with db:
        db.executemany("INSERT INTO media (rep_id, kind, source, caption) VALUES (?, ?, ?, ?)",
                       [(rep_id, kind, source, caption) for kind, source in items])
        touch(db, rep_id)
    flash(f"Added {len(items)} item{'s' if len(items) > 1 else ''}.", "success")
    return redirect(url_for("admin.profile", rep_id=rep_id))


@bp.post("/media/<int:item_id>/delete")
def delete_media(item_id):
    db = get_db()
    row = db.execute("SELECT * FROM media WHERE id = ?", (item_id,)).fetchone() or abort(404)
    with db:
        db.execute("DELETE FROM media WHERE id = ?", (item_id,))
        touch(db, row["rep_id"])
    if row["kind"] != "youtube":
        delete_files([row["source"]])
    flash("Deleted.", "success")
    return redirect(url_for("admin.profile", rep_id=row["rep_id"]))


# ---------- CSV and sample data ----------

@bp.route("/import", methods=["GET", "POST"])
def import_data():
    errors = []
    if request.method == "POST":
        upload = request.files.get("file")
        if not upload or not upload.filename:
            errors = ["Choose a CSV file."]
        else:
            try:
                text = upload.read().decode("utf-8-sig")
            except UnicodeDecodeError:
                errors = ["The file is not UTF-8. In Excel, save it as 'CSV UTF-8'."]
            else:
                saved, errors, old_files = services.import_csv(get_db(), text)
                if not errors and not saved:
                    errors = ["The file has no rows."]
                elif not errors:
                    delete_files(old_files)
                    flash(f"Imported {saved} representatives.", "success")
                    return redirect(url_for("admin.reps"))
    return render_template("admin/import.html", errors=errors,
                           fields=services.CSV_FIELDS), 400 if errors else 200


def csv_download(text, name):
    # The BOM makes Excel read Telugu text correctly.
    return Response("\ufeff" + text, mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename={name}"})


@bp.get("/export.csv")
def export():
    return csv_download(services.export_csv(get_db()), "representatives.csv")


@bp.get("/template.csv")
def template():
    out = io.StringIO()
    csv.writer(out).writerow(services.CSV_FIELDS)
    return csv_download(out.getvalue(), "import-template.csv")


@bp.post("/sample-data/delete")
def delete_sample_data():
    removed, files = services.remove_sample_data(get_db())
    delete_files(files)
    flash(f"Removed {removed} sample representatives and their unused locations.", "success")
    return redirect(url_for("admin.dashboard"))


# ---------- locations ----------

@bp.route("/locations", methods=["GET", "POST"])
def locations():
    db = get_db()
    errors = []
    if request.method == "POST":
        get = lambda key: " ".join(request.form.get(key, "").split())[:80]
        wards, pincode = get("ward_count"), get("pincode")
        if not get("district"):
            errors.append("Enter a district.")
        if (get("village") or get("segment")) and not get("mandal"):
            errors.append("Enter the mandal too.")
        if wards and not (wards.isdecimal() and int(wards) <= services.MAX_WARDS):
            errors.append(f"Wards must be a number up to {services.MAX_WARDS}.")
        if pincode and not (len(pincode) == 6 and pincode.isascii() and pincode.isdigit()):
            errors.append("A PIN code has 6 digits.")
        if not errors:
            with db:
                district = services.add_location(db, "districts", get("district"))
                if get("mandal"):
                    mandal = services.add_location(db, "mandals", get("mandal"), district_id=district)
                    segment = None
                    if get("segment"):
                        segment = services.add_location(db, "segments", get("segment"), mandal_id=mandal)
                    if get("village"):
                        village = services.add_location(db, "villages", get("village"), mandal_id=mandal)
                        db.execute(
                            "UPDATE villages SET segment_id = COALESCE(?, segment_id), "
                            "pincode = COALESCE(?, pincode), ward_count = MAX(COALESCE(?, ward_count), "
                            "(SELECT COALESCE(MAX(ward_no), 0) FROM representatives WHERE village_id = ?)) "
                            "WHERE id = ?",
                            (segment, pincode or None, int(wards) if wards else None, village, village))
            flash("Location saved.", "success")
            return redirect(url_for("admin.locations"))
    rows = db.execute(
        "SELECT d.name AS district, m.name AS mandal, s.name AS segment, v.* FROM villages v "
        "JOIN mandals m ON m.id = v.mandal_id JOIN districts d ON d.id = m.district_id "
        "LEFT JOIN segments s ON s.id = v.segment_id ORDER BY d.name, m.name, v.name").fetchall()
    return render_template("admin/locations.html", villages=rows, errors=errors), 400 if errors else 200


# ---------- grievances ----------

@bp.get("/grievances")
def grievances():
    status = request.args.get("status", "")
    status = status if status in services.STATUSES else ""
    rows = get_db().execute(
        "SELECT g.*, v.name AS village, m.name AS mandal FROM grievances g "
        "JOIN villages v ON v.id = g.village_id JOIN mandals m ON m.id = v.mandal_id "
        "WHERE ? IN ('', g.status) ORDER BY g.id DESC LIMIT 200", (status,)).fetchall()
    return render_template("admin/grievances.html", grievances=rows, status=status)


@bp.route("/grievances/<int:item_id>", methods=["GET", "POST"])
def grievance(item_id):
    db = get_db()
    row = db.execute(
        "SELECT g.*, v.name AS village, m.name AS mandal FROM grievances g "
        "JOIN villages v ON v.id = g.village_id JOIN mandals m ON m.id = v.mandal_id "
        "WHERE g.id = ?", (item_id,)).fetchone() or abort(404)
    if request.method == "POST":
        status = request.form.get("status")
        if status not in services.STATUSES:
            abort(400, "Unknown status.")
        with db:
            db.execute("UPDATE grievances SET status = ?, response = ?, "
                       "updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                       (status, request.form.get("response", "").strip()[:2000], item_id))
        flash(f"Updated {row['ref']}.", "success")
        return redirect(url_for("admin.grievances"))
    return render_template("admin/grievance.html", grievance=row)
