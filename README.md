# Praja Prathinidhi

A website for finding the elected representatives of a village: Sarpanch, Deputy Sarpanch,
Ward Members, MPTC, MPP and ZPTC. Built with Python, Flask and SQLite.

## Run it

```powershell
python -m pip install -r requirements.txt
python -m flask --app run create-admin
python run.py
```

Open http://127.0.0.1:5000. The admin panel is at `/admin`.
Run `create-admin` again with the same username to reset a password.

## Sample data

On first run the site is filled with invented people and villages, marked "Sample" everywhere.
To load real data:

1. Sign in and choose **Delete sample data** on the Overview page.
2. Go to **Import**, download the template, fill it in and upload it.

Set `PRAJA_NO_SAMPLE=1` before the first run to start empty.

## What is where

| Path | Contents |
| --- | --- |
| `praja/services.py` | Positions, validation, queries, CSV import and export |
| `praja/public.py` | Public pages: places, profiles, search, grievances |
| `praja/admin.py` | Admin panel |
| `praja/api.py` | Read-only JSON API |
| `praja/i18n.py` | Telugu translations |
| `praja/schema.sql` | Database tables |
| `instance/` | Database, photos and secret key. Back this folder up; do not share it |

## Profiles

Each representative has a background image, life background, achievements, photos and videos.
In the admin panel, **Edit** holds the details and background image, and
**Achievements and media** holds the rest. Videos can be a YouTube link or an MP4/WebM file.

## Database changes

Upgrades run by themselves when the site starts, after saving a copy such as
`instance/praja-before-v1.db`. Add new ones to `MIGRATIONS` in `praja/db.py`.

## API

- `/api/districts`, `/api/mandals?district=1`, `/api/villages?mandal=1`, `/api/segments?mandal=1`
- `/api/villages/1`: everyone who represents a village
- `/api/representatives?q=&role=&district=&mandal=&village=&page=`

## Tests

```powershell
python -m unittest discover tests
```

## Before putting it online

For PythonAnywhere, follow `deploy/PYTHONANYWHERE.md`. Elsewhere:

- Run it behind a production server such as Waitress, not `python run.py`.
- Serve it over HTTPS and set `PRAJA_HTTPS=1`.
- Rate limits are kept in memory per process and use the visitor's IP address. Behind one proxy
  that sets `X-Forwarded-For`, set `PRAJA_PROXY=1` so that address is correct. Do not set it otherwise.
