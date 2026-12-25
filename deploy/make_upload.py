"""Pack the site into a zip file for the hosting server.

python deploy/make_upload.py --first   code, database, photos and secret key (first upload only)
python deploy/make_upload.py           code only (every later update, so live data is kept)
"""
import sqlite3
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def code_files():
    yield ROOT / "requirements.txt"
    yield ROOT / "run.py"
    for path in sorted((ROOT / "praja").rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            yield path


def add_data(archive):
    instance = ROOT / "instance"
    with tempfile.TemporaryDirectory() as folder:
        # SQLite's own backup gives a complete copy even while the site is running.
        copy_path = Path(folder) / "praja.db"
        source, copy = sqlite3.connect(instance / "praja.db"), sqlite3.connect(copy_path)
        source.backup(copy)
        source.close()
        copy.close()
        archive.write(copy_path, "instance/praja.db")
    archive.write(instance / "secret_key", "instance/secret_key")
    for path in sorted((instance / "uploads").rglob("*")):
        if path.is_file():
            archive.write(path, path.relative_to(ROOT).as_posix())


def main():
    first = "--first" in sys.argv[1:]
    target = ROOT / ("praja-first-upload.zip" if first else "praja-update.zip")
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in code_files():
            archive.write(path, path.relative_to(ROOT).as_posix())
        if first:
            add_data(archive)
    print(f"{target} ({target.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
