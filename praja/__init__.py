"""Praja Prathinidhi: a directory of local elected representatives."""
import os
import secrets
from datetime import date
from pathlib import Path

from flask import Flask, abort, g, render_template, request, session
from werkzeug.middleware.proxy_fix import ProxyFix

from . import admin, api, db, i18n, public, services


def load_secret_key(instance):
    """Use SECRET_KEY if set, otherwise keep a random one in the instance folder."""
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    path = instance / "secret_key"
    if not path.exists():
        path.write_text(secrets.token_hex(32))
    return path.read_text().strip()


def create_app(config=None):
    app = Flask(__name__, instance_path=str(Path(__file__).resolve().parent.parent / "instance"))
    config = config or {}
    instance = Path(config.get("DATA_DIR") or os.environ.get("PRAJA_DATA_DIR") or app.instance_path)
    instance.mkdir(parents=True, exist_ok=True)
    app.config.update(
        DATABASE=str(instance / "praja.db"),
        UPLOADS=str(instance / "uploads"),
        SECRET_KEY=config.get("SECRET_KEY") or load_secret_key(instance),
        SEED_SAMPLE_DATA=os.environ.get("PRAJA_NO_SAMPLE") != "1",
        MAX_CONTENT_LENGTH=1024 * 1024,
        ADMIN_UPLOAD_LIMIT=100 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("PRAJA_HTTPS") == "1",
    )
    app.config.update(config)
    Path(app.config["UPLOADS"]).mkdir(parents=True, exist_ok=True)

    if os.environ.get("PRAJA_PROXY") == "1":
        # Trusts only the last X-Forwarded-For entry, the one the proxy itself added.
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=0, x_host=0)

    db.init_app(app)
    app.register_blueprint(public.bp)
    app.register_blueprint(api.bp, url_prefix="/api")
    app.register_blueprint(admin.bp, url_prefix="/admin")

    @app.before_request
    def check_csrf():
        if request.method == "POST":
            # Only a signed-in admin may send large files. Set before the form is read.
            if request.blueprint == "admin" and session.get("admin_id"):
                request.max_content_length = app.config["ADMIN_UPLOAD_LIMIT"]
            sent = request.form.get("csrf_token", "")
            if not secrets.compare_digest(sent.encode(), session.get("csrf", "").encode()) or not sent:
                abort(400, "This form has expired. Go back, reload the page and try again.")

    def csrf_token():
        return session.setdefault("csrf", secrets.token_urlsafe(24))

    @app.after_request
    def security_headers(response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' https://fonts.googleapis.com; "
            "font-src https://fonts.gstatic.com; "
            "frame-src https://www.youtube-nocookie.com; frame-ancestors 'none'; "
            "base-uri 'self'; form-action 'self'")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        return response

    @app.template_filter("nicedate")
    def nicedate(value):
        """2026-01-31 (with or without a time) becomes 31 Jan 2026."""
        if not value:
            return ""
        day = date.fromisoformat(value[:10])
        return f"{day.day} {day:%b %Y}"

    @app.template_filter("initials")
    def initials(name):
        return "".join(word[0] for word in name.split()[:2]).upper()

    app.jinja_env.globals.update(
        _=i18n.translate, lang=i18n.current_language, csrf_token=csrf_token,
        ROLES=services.ROLES, STATUSES=services.STATUSES, CATEGORIES=services.CATEGORIES,
        GENDERS=services.GENDERS, today=lambda: date.today().isoformat())

    @app.context_processor
    def shared():
        return {"sample_data": services.has_sample_data(db.get_db()), "admin": g.get("admin")}

    def show_error(error):
        if request.path.startswith("/api/"):
            return {"error": error.description}, error.code
        return render_template("error.html", error=error), error.code

    for code in (400, 404, 413, 429):
        app.register_error_handler(code, show_error)
    return app
