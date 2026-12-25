"""Domain rules and queries shared by the public site, the API and the admin panel."""
import csv
import io
import re
from datetime import date
from urllib.parse import parse_qs, urlsplit

# scope says what a seat is attached to: village, ward, segment or mandal.
ROLES = {
    "sarpanch": {
        "label": "Sarpanch", "scope": "village",
        "duty": "Heads the gram panchayat, chairs its meetings and the gram sabha, "
                "and sees that village works are carried out.",
    },
    "deputy_sarpanch": {
        "label": "Deputy Sarpanch", "scope": "village",
        "duty": "Chosen by the ward members from among themselves. "
                "Acts for the sarpanch when the sarpanch is away.",
    },
    "ward_member": {
        "label": "Ward Member", "scope": "ward",
        "duty": "Represents one ward in the gram panchayat. "
                "The first person to ask about drains, street lights and water in your lane.",
    },
    "mptc": {
        "label": "MPTC", "scope": "segment",
        "duty": "Represents a group of one or more villages in the Mandal Parishad.",
    },
    "mpp": {
        "label": "MPP", "scope": "mandal",
        "duty": "President of the Mandal Parishad, chosen by the MPTC members "
                "from among themselves.",
    },
    "zptc": {
        "label": "ZPTC", "scope": "mandal",
        "duty": "Represents the whole mandal in the Zilla Parishad at district level.",
    },
}
CATEGORIES = ["Drinking water", "Roads", "Drainage and sanitation", "Street lights",
              "Pensions and schemes", "Other"]
STATUSES = {"new": "Received", "in_progress": "In progress",
            "resolved": "Resolved", "closed": "Closed without action"}
CSV_FIELDS = ["district", "mandal", "village", "mptc_segment", "role", "ward_no", "name",
              "gender", "phone", "email", "party", "term_start", "term_end"]
GENDERS = ["Female", "Male", "Other"]
MAX_WARDS = 21
# Optional profile text and its longest allowed length.
PROFILE_FIELDS = {"bio": 5000, "education": 150, "occupation": 150, "office_address": 300,
                  "website": 500}
PAGE_SIZE = 20

REP_SELECT = """
SELECT r.*, v.name AS village, s.name AS segment, m.name AS mandal,
       m.district_id, d.name AS district,
       COALESCE(s.name, vs.name) AS mptc_segment
FROM representatives r
JOIN mandals m ON m.id = r.mandal_id
JOIN districts d ON d.id = m.district_id
LEFT JOIN villages v ON v.id = r.village_id
LEFT JOIN segments s ON s.id = r.segment_id
LEFT JOIN segments vs ON vs.id = v.segment_id
"""
ROLE_ORDER = "CASE r.role " + " ".join(
    f"WHEN '{role}' THEN {i}" for i, role in enumerate(ROLES)) + " END"
REP_ORDER = f" ORDER BY d.name, m.name, v.name IS NULL, v.name, {ROLE_ORDER}, r.ward_no, s.name"


def to_int(value):
    """Return a positive integer that SQLite can hold, or None."""
    text = str(value or "").strip()
    if re.fullmatch(r"[0-9]{1,15}", text) and int(text) > 0:
        return int(text)
    return None


# ---------- queries ----------

def get_rep(db, rep_id):
    return db.execute(REP_SELECT + " WHERE r.id = ?", (rep_id,)).fetchone()


def search_reps(db, q="", role="", district=None, mandal=None, village=None, page=1):
    """Return (rows, total) for one page of matching representatives."""
    where, args = ["1 = 1"], []
    for word in q.split()[:6]:
        like = "%" + re.sub(r"([\\%_])", r"\\\1", word) + "%"
        where.append("(r.name LIKE ? ESCAPE '\\' OR v.name LIKE ? ESCAPE '\\' "
                     "OR s.name LIKE ? ESCAPE '\\' OR m.name LIKE ? ESCAPE '\\' "
                     "OR d.name LIKE ? ESCAPE '\\')")
        args += [like] * 5
    for column, value in (("r.role", role), ("m.district_id", district),
                          ("r.mandal_id", mandal), ("r.village_id", village)):
        if value:
            where.append(f"{column} = ?")
            args.append(value)
    condition = " WHERE " + " AND ".join(where)
    total = db.execute(f"SELECT COUNT(*) FROM ({REP_SELECT}{condition})", args).fetchone()[0]
    rows = db.execute(REP_SELECT + condition + REP_ORDER + " LIMIT ? OFFSET ?",
                      (*args, PAGE_SIZE, (page - 1) * PAGE_SIZE)).fetchall()
    return rows, total


def get_village(db, village_id):
    return db.execute(
        "SELECT v.*, m.name AS mandal, m.district_id, d.name AS district, s.name AS segment "
        "FROM villages v JOIN mandals m ON m.id = v.mandal_id "
        "JOIN districts d ON d.id = m.district_id "
        "LEFT JOIN segments s ON s.id = v.segment_id WHERE v.id = ?", (village_id,)).fetchone()


def village_reps(db, village):
    """Everyone who represents a village, with None for vacant seats."""
    rows = db.execute(
        REP_SELECT + " WHERE r.village_id = ? OR (r.role = 'mptc' AND r.segment_id = ?) "
        "OR (r.role IN ('mpp', 'zptc') AND r.mandal_id = ?)",
        (village["id"], village["segment_id"], village["mandal_id"])).fetchall()
    seats = {role: None for role in ROLES if role != "ward_member"}
    wards = {number: None for number in range(1, village["ward_count"] + 1)}
    for row in rows:
        if row["role"] == "ward_member":
            wards[row["ward_no"]] = row
        else:
            seats[row["role"]] = row
    return seats, wards


def coverage(db):
    """Seats that exist and seats that are filled, per role."""
    count = lambda sql: db.execute(sql).fetchone()[0]
    villages = count("SELECT COUNT(*) FROM villages")
    mandals = count("SELECT COUNT(*) FROM mandals")
    expected = {
        "sarpanch": villages, "deputy_sarpanch": villages,
        "ward_member": count("SELECT COALESCE(SUM(ward_count), 0) FROM villages"),
        "mptc": count("SELECT COUNT(*) FROM segments"), "mpp": mandals, "zptc": mandals,
    }
    filled = dict(db.execute("SELECT role, COUNT(*) FROM representatives GROUP BY role").fetchall())
    return [{"role": role, "seats": seats, "filled": filled.get(role, 0)}
            for role, seats in expected.items()]


def has_sample_data(db):
    return any(db.execute(f"SELECT 1 FROM {table} WHERE is_sample = 1 LIMIT 1").fetchone()
               for table in ("representatives", "villages", "segments", "mandals", "districts"))


# ---------- validation and saving ----------

def clean_phone(value):
    digits = re.sub(r"[\s\-()]", "", value or "")
    match = re.fullmatch(r"(?:\+?91|0)?([6-9][0-9]{9})", digits)
    return match.group(1) if match else None


def is_web_link(value):
    try:
        parts = urlsplit(value)
    except ValueError:
        return False
    return (parts.scheme in ("http", "https") and "." in (parts.hostname or "")
            and not re.search(r"\s", value) and len(value) <= 500)


def youtube_id(link):
    """The video id in any common YouTube link, or None."""
    try:
        parts = urlsplit(link.strip())
    except ValueError:
        return None
    host = (parts.hostname or "").removeprefix("www.").removeprefix("m.")
    video = None
    if host == "youtu.be":
        video = parts.path.strip("/")
    elif host in ("youtube.com", "youtube-nocookie.com"):
        folder, _slash, rest = parts.path.strip("/").partition("/")
        if folder == "watch":
            video = parse_qs(parts.query).get("v", [""])[0]
        elif folder in ("shorts", "embed", "live"):
            video = rest.split("/")[0]
    return video if video and re.fullmatch(r"[A-Za-z0-9_-]{11}", video) else None


def clean_achievement(form):
    """Validate an achievement. Returns (data, errors)."""
    get = lambda key: str(form.get(key) or "").strip()
    errors = []
    data = {"title": get("title"), "year": to_int(get("year")),
            "description": get("description"), "link": get("link") or None}
    if not 3 <= len(data["title"]) <= 150:
        errors.append("Enter a title between 3 and 150 characters.")
    if get("year") and not (data["year"] and 1950 <= data["year"] <= date.today().year):
        errors.append(f"Enter a year from 1950 to {date.today().year}, or leave it blank.")
    if len(data["description"]) > 1000:
        errors.append("The details can have up to 1000 characters.")
    if data["link"] and not is_web_link(data["link"]):
        errors.append("The link must be a full address starting with https://")
    return data, errors


def rep_files(db, condition, *args):
    """Names of all uploaded files belonging to the matching representatives."""
    rows = db.execute(
        f"SELECT photo FROM representatives r WHERE {condition} "
        f"UNION SELECT cover FROM representatives r WHERE {condition} "
        "UNION SELECT source FROM media JOIN representatives r ON r.id = media.rep_id "
        f"WHERE kind != 'youtube' AND {condition}", args * 3)
    return [row[0] for row in rows if row[0]]


def clean_rep(db, form):
    """Validate raw input. Returns (data, errors); data is only usable without errors."""
    get = lambda key: str(form.get(key) or "").strip()
    errors = []
    role = get("role")
    if role not in ROLES:
        return None, ["Choose a valid position."]
    scope = ROLES[role]["scope"]

    data = {"role": role, "name": " ".join(get("name").split()), "party": get("party")[:80] or None,
            "gender": get("gender").capitalize() or None, "phone": None,
            "email": get("email") or None, "segment_id": None, "village_id": None, "ward_no": None}
    if not 2 <= len(data["name"]) <= 100:
        errors.append("Enter a name between 2 and 100 characters.")
    if data["gender"] and data["gender"] not in GENDERS:
        errors.append("Gender must be Female, Male or Other.")
    if get("phone"):
        data["phone"] = clean_phone(get("phone"))
        if not data["phone"]:
            errors.append("Enter a 10-digit Indian mobile number, or leave the phone blank.")
    if data["email"] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", data["email"]):
        errors.append("Enter a valid email address, or leave it blank.")
    for key in ("term_start", "term_end"):
        data[key] = None
        if get(key):
            try:
                data[key] = date.fromisoformat(get(key)).isoformat()
            except ValueError:
                errors.append(f"{key.replace('_', ' ').capitalize()} must be a date like 2026-01-31.")
    # Profile text is only touched when the form has it, so a CSV import keeps it.
    for key, limit in PROFILE_FIELDS.items():
        if key in form:
            data[key] = get(key).replace("\r\n", "\n") or None
            if len(get(key)) > limit:
                errors.append(f"{key.replace('_', ' ').capitalize()} can have up to {limit} characters.")
    if data.get("website") and not is_web_link(data["website"]):
        errors.append("The website must be a full link starting with https://")
    if data["term_start"] and data["term_end"] and data["term_end"] <= data["term_start"]:
        errors.append("The term must end after it starts.")

    # Work out the mandal from the seat itself, so the two can never disagree.
    if scope in ("village", "ward"):
        row = db.execute("SELECT id, mandal_id FROM villages WHERE id = ?",
                         (to_int(get("village_id")),)).fetchone()
        if row:
            data["village_id"], data["mandal_id"] = row
        else:
            errors.append("Choose a village.")
    elif scope == "segment":
        row = db.execute("SELECT id, mandal_id FROM segments WHERE id = ?",
                         (to_int(get("segment_id")),)).fetchone()
        if row:
            data["segment_id"], data["mandal_id"] = row
        else:
            errors.append("Choose an MPTC segment.")
    else:
        row = db.execute("SELECT id FROM mandals WHERE id = ?",
                         (to_int(get("mandal_id")),)).fetchone()
        if row:
            data["mandal_id"] = row["id"]
        else:
            errors.append("Choose a mandal.")
    if scope == "ward":
        data["ward_no"] = to_int(get("ward_no"))
        if not data["ward_no"] or data["ward_no"] > MAX_WARDS:
            errors.append(f"Enter a ward number from 1 to {MAX_WARDS}.")
    return data, errors


def seat_holder(db, data):
    """The person already recorded for this seat, if any."""
    return db.execute(
        "SELECT * FROM representatives WHERE role = ? AND mandal_id = ? "
        "AND village_id IS ? AND segment_id IS ? AND ward_no IS ?",
        (data["role"], data["mandal_id"], data["village_id"], data["segment_id"],
         data["ward_no"])).fetchone()


def save_rep(db, data, rep_id=None):
    """Insert or update. The caller commits."""
    if data["ward_no"]:
        db.execute("UPDATE villages SET ward_count = MAX(ward_count, ?) WHERE id = ?",
                   (data["ward_no"], data["village_id"]))
    keys, values = list(data), list(data.values())
    if rep_id is None:
        return db.execute(
            f"INSERT INTO representatives ({', '.join(keys)}) VALUES ({', '.join('?' * len(keys))})",
            values).lastrowid
    db.execute(f"UPDATE representatives SET {', '.join(k + ' = ?' for k in keys)}, "
               "is_sample = 0, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (*values, rep_id))
    db.execute("DELETE FROM achievements WHERE rep_id = ? AND is_sample = 1", (rep_id,))
    return rep_id


def add_location(db, table, name, **parent):
    """Find a location by name under its parent, or create it. Marks it as real data."""
    name = " ".join(name.split())
    where = " AND ".join(["name = ?"] + [f"{key} = ?" for key in parent])
    row = db.execute(f"SELECT id FROM {table} WHERE {where}", (name, *parent.values())).fetchone()
    if row:
        db.execute(f"UPDATE {table} SET is_sample = 0 WHERE id = ?", (row["id"],))
        return row["id"]
    columns = ", ".join(["name", *parent])
    marks = ", ".join("?" * (len(parent) + 1))
    return db.execute(f"INSERT INTO {table} ({columns}) VALUES ({marks})",
                      (name, *parent.values())).lastrowid


def remove_sample_data(db):
    """Delete sample rows. Locations still used by real records are kept.

    Returns (people_removed, files_to_delete).
    """
    files = rep_files(db, "r.is_sample = 1")
    with db:
        removed = db.execute("DELETE FROM representatives WHERE is_sample = 1").rowcount
        db.execute("""DELETE FROM villages WHERE is_sample = 1
            AND id NOT IN (SELECT village_id FROM representatives WHERE village_id IS NOT NULL)
            AND id NOT IN (SELECT village_id FROM grievances)""")
        db.execute("""DELETE FROM segments WHERE is_sample = 1
            AND id NOT IN (SELECT segment_id FROM representatives WHERE segment_id IS NOT NULL)
            AND id NOT IN (SELECT segment_id FROM villages WHERE segment_id IS NOT NULL)""")
        db.execute("""DELETE FROM mandals WHERE is_sample = 1
            AND id NOT IN (SELECT mandal_id FROM representatives)
            AND id NOT IN (SELECT mandal_id FROM villages)
            AND id NOT IN (SELECT mandal_id FROM segments)""")
        db.execute("""DELETE FROM districts WHERE is_sample = 1
            AND id NOT IN (SELECT district_id FROM mandals)""")
        # Whatever is left is in use by real records, so it is no longer a sample.
        for table in ("villages", "segments", "mandals", "districts"):
            db.execute(f"UPDATE {table} SET is_sample = 0")
    return removed, files


# ---------- CSV ----------

def export_csv(db):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(CSV_FIELDS)
    for row in db.execute(REP_SELECT + REP_ORDER):
        values = [row[field] for field in CSV_FIELDS]
        # A leading quote stops spreadsheets from running a cell as a formula.
        writer.writerow(["'" + v if isinstance(v, str) and v[:1] in "=+-@\t\r" and v else v
                         for v in values])
    return out.getvalue()


def import_csv(db, text):
    """Load representatives, creating locations as needed. All rows or none.

    Returns (rows_saved, errors, files_to_delete). A row for a seat that is
    already filled replaces the person in it.
    """
    reader = csv.DictReader(io.StringIO(text))
    headers = [(h or "").strip().lower() for h in reader.fieldnames or []]
    missing = [f for f in ("district", "mandal", "role", "name") if f not in headers]
    if missing:
        return 0, ["Missing column: " + ", ".join(missing)], []
    reader.fieldnames = headers

    role_names = {info["label"].lower(): key for key, info in ROLES.items()}
    errors, seen, saved, files = [], {}, 0, []
    try:
        for row in reader:
            line = reader.line_num
            row = {k: v.strip().removeprefix("'") for k, v in row.items()
                   if k and isinstance(v, str)}
            if not any(row.values()):
                continue
            role = row.get("role", "").lower()
            row["role"] = role = role_names.get(role, role.replace(" ", "_"))
            scope = ROLES[role]["scope"] if role in ROLES else None
            needed = ["district", "mandal"]
            if scope in ("village", "ward"):
                needed.append("village")
            elif scope == "segment":
                needed.append("mptc_segment")
            blank = [f for f in needed if not row.get(f)]
            if blank:
                errors.append(f"Line {line}: fill in {', '.join(blank)}.")
                continue

            district = add_location(db, "districts", row["district"])
            mandal = add_location(db, "mandals", row["mandal"], district_id=district)
            row["mandal_id"] = mandal
            if row.get("mptc_segment"):
                row["segment_id"] = add_location(db, "segments", row["mptc_segment"], mandal_id=mandal)
            if row.get("village"):
                row["village_id"] = add_location(db, "villages", row["village"], mandal_id=mandal)
                if row.get("segment_id"):
                    db.execute("UPDATE villages SET segment_id = ? WHERE id = ?",
                               (row["segment_id"], row["village_id"]))

            data, problems = clean_rep(db, row)
            if problems:
                errors += [f"Line {line}: {problem}" for problem in problems]
                continue
            seat = (role, data["mandal_id"], data["village_id"], data["segment_id"], data["ward_no"])
            if seat in seen:
                errors.append(f"Line {line}: same seat as line {seen[seat]}.")
                continue
            seen[seat] = line
            holder = seat_holder(db, data)
            if holder and (holder["is_sample"] or holder["name"] != data["name"]):
                # Someone new holds the seat: the old profile must not carry over.
                files += rep_files(db, "r.id = ?", holder["id"])
                db.execute("DELETE FROM representatives WHERE id = ?", (holder["id"],))
                holder = None
            save_rep(db, data, holder["id"] if holder else None)
            saved += 1
    except csv.Error as exc:
        errors.append(f"Line {reader.line_num}: {exc}")
    except Exception:
        db.rollback()
        raise
    if errors:
        db.rollback()
        return 0, errors, []
    db.commit()
    return saved, [], files
