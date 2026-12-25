"""SQLite connection handling and command-line helpers."""
import sqlite3
from pathlib import Path

import click
from flask import current_app, g
from werkzeug.security import generate_password_hash


def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def get_db():
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


# Changes made after schema.sql, applied in order. The database remembers how many
# it has in user_version. Add new ones at the end; never edit an old one.
MIGRATIONS = [
    """
    ALTER TABLE representatives ADD COLUMN cover TEXT;
    ALTER TABLE representatives ADD COLUMN bio TEXT;
    ALTER TABLE representatives ADD COLUMN education TEXT;
    ALTER TABLE representatives ADD COLUMN occupation TEXT;
    ALTER TABLE representatives ADD COLUMN office_address TEXT;
    ALTER TABLE representatives ADD COLUMN website TEXT;
    CREATE TABLE achievements (
        id INTEGER PRIMARY KEY,
        rep_id INTEGER NOT NULL REFERENCES representatives(id) ON DELETE CASCADE,
        title TEXT NOT NULL,
        year INTEGER,
        description TEXT NOT NULL DEFAULT '',
        link TEXT,
        is_sample INTEGER NOT NULL DEFAULT 0
    );
    CREATE INDEX achievement_rep ON achievements (rep_id);
    CREATE TABLE media (
        id INTEGER PRIMARY KEY,
        rep_id INTEGER NOT NULL REFERENCES representatives(id) ON DELETE CASCADE,
        kind TEXT NOT NULL CHECK (kind IN ('image', 'video', 'youtube')),
        source TEXT NOT NULL,  -- a file in uploads, or a YouTube video id
        caption TEXT NOT NULL DEFAULT ''
    );
    CREATE INDEX media_rep ON media (rep_id);
    """,
]


def migrate(db, path, is_new):
    """Bring the database up to date, keeping a copy of the old one."""
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version >= len(MIGRATIONS):
        return False
    if not is_new:
        with sqlite3.connect(path.with_name(f"{path.stem}-before-v{len(MIGRATIONS)}.db")) as copy:
            db.backup(copy)
        copy.close()
    for number in range(version, len(MIGRATIONS)):
        try:
            db.executescript(f"BEGIN; {MIGRATIONS[number]} PRAGMA user_version = {number + 1}; COMMIT;")
        except sqlite3.Error:
            db.rollback()
            raise
    return version == 0


def ensure_database(app):
    """Create or upgrade the database. A new one gets sample data unless disabled."""
    from .seed import seed, seed_details

    path = Path(app.config["DATABASE"])
    path.parent.mkdir(parents=True, exist_ok=True)
    is_new = not path.exists()
    db = connect(path)
    try:
        if is_new:
            db.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))
        profiles_added = migrate(db, path, is_new)
        if is_new and app.config["SEED_SAMPLE_DATA"]:
            seed(db)
        if profiles_added:
            seed_details(db)
        db.commit()
    finally:
        db.close()


def set_admin(db, username, password):
    with db:
        db.execute(
            "INSERT INTO admins (username, password_hash) VALUES (?, ?) "
            "ON CONFLICT (username) DO UPDATE SET password_hash = excluded.password_hash",
            (username, generate_password_hash(password)),
        )


@click.command("create-admin")
@click.option("--username", prompt=True)
@click.password_option()
def create_admin_command(username, password):
    """Create an admin login, or reset its password."""
    if len(password) < 8:
        raise click.ClickException("Use at least 8 characters for the password.")
    set_admin(get_db(), username.strip(), password)
    click.echo(f"Admin '{username.strip()}' is ready. Sign in at /admin")


def init_app(app):
    app.teardown_appcontext(close_db)
    app.cli.add_command(create_admin_command)
    ensure_database(app)
