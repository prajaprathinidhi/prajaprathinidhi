"""Read-only JSON API. The location pickers use it too."""
from flask import Blueprint, abort, request

from . import services
from .db import get_db
from .services import to_int

bp = Blueprint("api", __name__)
REP_FIELDS = ["id", "role", "name", "gender", "phone", "email", "party", "term_start", "term_end",
              "ward_no", "village", "segment", "mandal", "district"]


def rep_json(row):
    if row is None:
        return None
    return {key: row[key] for key in REP_FIELDS} | {"is_sample": bool(row["is_sample"])}


def places(table, parent_column, parent):
    parent_id = to_int(request.args.get(parent)) or abort(400, f"Give a numeric '{parent}' id.")
    rows = get_db().execute(
        f"SELECT id, name FROM {table} WHERE {parent_column} = ? ORDER BY name", (parent_id,))
    return [dict(row) for row in rows]


@bp.get("/districts")
def districts():
    return [dict(r) for r in get_db().execute("SELECT id, name FROM districts ORDER BY name")]


@bp.get("/mandals")
def mandals():
    return places("mandals", "district_id", "district")


@bp.get("/villages")
def villages():
    return places("villages", "mandal_id", "mandal")


@bp.get("/segments")
def segments():
    return places("segments", "mandal_id", "mandal")


@bp.get("/villages/<int:village_id>")
def village(village_id):
    db = get_db()
    row = services.get_village(db, village_id) or abort(404)
    seats, wards = services.village_reps(db, row)
    return {
        "id": row["id"], "name": row["name"], "mandal": row["mandal"], "district": row["district"],
        "pincode": row["pincode"], "mptc_segment": row["segment"],
        "representatives": {role: rep_json(rep) for role, rep in seats.items()},
        "wards": [{"ward_no": number, "member": rep_json(rep)} for number, rep in wards.items()],
    }


@bp.get("/representatives")
def representatives():
    role = request.args.get("role", "")
    if role and role not in services.ROLES:
        abort(400, "Unknown role. Use one of: " + ", ".join(services.ROLES))
    page = min(to_int(request.args.get("page")) or 1, 10_000)
    rows, total = services.search_reps(
        get_db(), request.args.get("q", "")[:80], role, to_int(request.args.get("district")),
        to_int(request.args.get("mandal")), to_int(request.args.get("village")), page)
    return {"total": total, "page": page, "page_size": services.PAGE_SIZE,
            "results": [rep_json(row) for row in rows]}
