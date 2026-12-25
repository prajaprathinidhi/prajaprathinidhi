"""Run with: python -m unittest discover tests"""
import io
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from praja import create_app, limits, services  # noqa: E402
from praja.db import connect, set_admin  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 20
HEADER = ",".join(services.CSV_FIELDS) + "\n"


class AppTest(unittest.TestCase):
    def setUp(self):
        limits.reset()
        self.folder = tempfile.TemporaryDirectory()
        self.app = create_app({"DATA_DIR": self.folder.name, "TESTING": True})
        self.db = connect(self.app.config["DATABASE"])
        self.client = self.app.test_client()

    def tearDown(self):
        self.db.close()
        self.folder.cleanup()

    def one(self, sql, *args):
        return self.db.execute(sql, args).fetchone()

    def post(self, url, data=None, **kwargs):
        self.client.get("/grievances/new")  # makes sure the session has a token
        with self.client.session_transaction() as session:
            token = session["csrf"]
        return self.client.post(url, data={"csrf_token": token, **(data or {})}, **kwargs)

    def sign_in(self):
        set_admin(self.db, "tester", "test-password")
        response = self.post("/admin/login", {"username": "tester", "password": "test-password"})
        self.assertEqual(response.location, "/admin/")

    def upload(self, text):
        return self.post("/admin/import", {"file": (io.BytesIO(text.encode()), "x.csv")})

    # ---------- public ----------

    def test_every_public_page_opens_in_both_languages(self):
        urls = ["/", "/search", "/grievances/new", "/grievances/new?village=1", "/grievances/track"]
        for kind, table in (("districts", "districts"), ("mandals", "mandals"),
                            ("villages", "villages"), ("representatives", "representatives")):
            urls += [f"/{kind}/{row[0]}" for row in self.db.execute(f"SELECT id FROM {table} LIMIT 25")]
        for code in ("en", "te"):
            self.client.get(f"/language/{code}")
            for url in urls:
                self.assertEqual(self.client.get(url).status_code, 200, url)
        self.assertIn("సర్పంచ్", self.client.get("/").text)

    def test_all_translated_template_text_has_telugu(self):
        from praja.i18n import TELUGU
        folder = Path(self.app.root_path)
        text = "".join(p.read_text(encoding="utf-8") for p in folder.glob("templates/*.html"))
        text += (folder / "public.py").read_text(encoding="utf-8")
        used = set(re.findall(r'\b_\((?:"([^"]+)"|\'[^\']+\')\)', text)) - {""}
        used |= {i[k] for i in services.ROLES.values() for k in ("label", "duty")}
        used |= set(services.CATEGORIES) | set(services.STATUSES.values())
        self.assertEqual(used - set(TELUGU), set())

    def test_village_page_shows_every_level_and_vacancies(self):
        village = self.one("SELECT * FROM villages WHERE id = 1")
        page = self.client.get("/villages/1").text
        for name in [r[0] for r in self.db.execute(
                "SELECT name FROM representatives WHERE village_id = 1 OR segment_id = ? "
                "OR (mandal_id = ? AND role IN ('mpp', 'zptc'))",
                (village["segment_id"], village["mandal_id"]))]:
            self.assertIn(name, page)
        self.db.execute("DELETE FROM representatives WHERE role = 'sarpanch' AND village_id = 1")
        self.db.commit()
        self.assertIn("Vacant or not recorded", self.client.get("/villages/1").text)

    def test_find_opens_most_specific_place(self):
        self.assertEqual(self.client.get("/find?district=1&mandal=2&village=").location, "/mandals/2")
        self.assertEqual(self.client.get("/find").location, "/")

    def test_search_filters_and_pages(self):
        first = self.client.get("/api/representatives").json
        second = self.client.get("/api/representatives?page=2").json
        self.assertEqual(len(first["results"]), 20)
        self.assertFalse({r["id"] for r in first["results"]} & {r["id"] for r in second["results"]})
        result = self.client.get("/api/representatives?role=mpp&q=nakrekal").json
        self.assertEqual([r["mandal"] for r in result["results"]], ["Nakrekal"])
        self.assertEqual(self.client.get("/api/representatives?q=%25").json["total"], 0)

    def test_bad_input_is_handled(self):
        for url, code in (("/villages/9999", 404), ("/api/villages/9999", 404), ("/api/mandals", 400),
                          ("/api/representatives?role=king", 400), ("/search?page=-1&district=abc", 200),
                          ("/search?page=" + "9" * 40, 200)):
            self.assertEqual(self.client.get(url).status_code, code, url)

    def test_language_link_cannot_leave_the_site(self):
        for target in ("//evil.example", "https://evil.example", "/\\evil.example"):
            self.assertEqual(self.client.get("/language/te", query_string={"next": target}).location, "/")

    # ---------- grievances ----------

    def test_grievance_from_report_to_reply(self):
        form = {"village": "1", "name": "Test Person", "phone": "+91 98765 43210",
                "category": "Roads", "description": "Large pothole near the school"}
        response = self.post("/grievances/new", form)
        ref = response.location.split("ref=")[1]
        page = self.client.get(f"/grievances/track?ref={ref.lower()}").text
        self.assertIn("Received", page)
        for private in ("Test Person", "9876543210", "pothole"):
            self.assertNotIn(private, page)
        self.sign_in()
        item = self.one("SELECT id FROM grievances")[0]
        self.assertIn("pothole", self.client.get(f"/admin/grievances/{item}").text)
        self.assertIn(ref, self.client.get("/admin/grievances?status=new").text)
        self.post(f"/admin/grievances/{item}", {"status": "resolved", "response": "Road repaired"})
        page = self.client.get(f"/grievances/track?ref={ref}").text
        self.assertIn("Resolved", page)
        self.assertIn("Road repaired", page)

    def test_grievance_checks_and_limit(self):
        self.assertEqual(self.post("/grievances/new", {"village": "1"}).status_code, 400)
        form = {"village": "1", "name": "Test Person", "phone": "9876543210",
                "category": "Roads", "description": "Large pothole near the school"}
        codes = [self.post("/grievances/new", form).status_code for _ in range(6)]
        self.assertEqual(codes, [302] * 5 + [429])

    # ---------- admin ----------

    def test_admin_needs_login_and_csrf(self):
        for url in ("/admin/", "/admin/representatives", "/admin/export.csv", "/admin/grievances"):
            self.assertEqual(self.client.get(url).location, "/admin/login", url)
        self.assertEqual(self.post("/admin/representatives/1/delete").location, "/admin/login")
        self.sign_in()
        self.assertEqual(self.client.post("/admin/representatives/1/delete").status_code, 400)
        self.assertIsNotNone(self.one("SELECT 1 FROM representatives WHERE id = 1"))
        for url in ("/admin/", "/admin/representatives", "/admin/representatives/new",
                    "/admin/representatives/1", "/admin/locations", "/admin/import", "/admin/grievances"):
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_repeated_wrong_passwords_are_blocked(self):
        codes = [self.post("/admin/login", {"username": "a", "password": "b"}).status_code
                 for _ in range(6)]
        self.assertEqual(codes, [200] * 5 + [429])

    def test_add_edit_delete_with_photo(self):
        self.sign_in()
        old = self.one("SELECT id FROM representatives WHERE role = 'sarpanch' AND village_id = 1")[0]
        form = {"role": "sarpanch", "village_id": "1", "name": "New Person", "phone": "9876543210"}
        self.assertIn("already holds this seat", self.post("/admin/representatives/new", form).text)
        self.post(f"/admin/representatives/{old}/delete")
        response = self.post("/admin/representatives/new", {**form, "photo": (io.BytesIO(PNG), "a.png")})
        self.assertEqual(response.status_code, 302)
        rep = self.one("SELECT * FROM representatives WHERE name = 'New Person'")
        photo = Path(self.app.config["UPLOADS"]) / rep["photo"]
        self.assertTrue(photo.exists())
        with self.client.get(f"/photos/{rep['photo']}") as picture:
            self.assertEqual(picture.status_code, 200)
        url = f"/admin/representatives/{rep['id']}"
        self.post(url, {**form, "name": "Renamed Person"})  # keeps the photo
        self.assertEqual(self.one("SELECT photo FROM representatives WHERE id = ?", rep["id"])[0], rep["photo"])
        bad = self.post(url, {**form, "photo": (io.BytesIO(b"<script>"), "a.png")})
        self.assertIn("must be a JPG", bad.text)
        self.post(url + "/delete")
        self.assertFalse(photo.exists())

    def test_import_creates_replaces_and_exports(self):
        self.sign_in()
        rows = (HEADER + "Khammam,Wyra,TestVillage,SegA,Sarpanch,,Person One,Female,9876543210,,,2026-01-01,2030-12-31\n"
                "khammam,wyra,testvillage,SegA,Ward Member,4,Person Two,,,,,,\n"
                "Khammam,Wyra,,SegA,MPTC,,Person Three,,,,,,\n")
        self.assertEqual(self.upload(rows).status_code, 302)
        village = self.one("SELECT * FROM villages WHERE name = 'TestVillage'")
        self.assertEqual(village["ward_count"], 4)
        self.assertIn("Person Three", self.client.get(f"/villages/{village['id']}").text)
        self.upload(rows.replace("Person One", "Person Four"))
        names = [r[0] for r in self.db.execute(
            "SELECT name FROM representatives WHERE village_id = ? ORDER BY role", (village["id"],))]
        self.assertEqual(names, ["Person Four", "Person Two"])
        self.post("/admin/sample-data/delete")
        exported = self.client.get("/admin/export.csv").text.lstrip("\ufeff")
        self.assertEqual(self.upload(exported).status_code, 302)
        self.assertEqual(self.client.get("/admin/export.csv").text.lstrip("\ufeff"), exported)

    def test_bad_import_changes_nothing(self):
        self.sign_in()
        before = self.one("SELECT COUNT(*) FROM districts")[0]
        response = self.upload(HEADER + "Newdistrict,M,V,,sarpanch,,Good Person,,,,,,\n"
                               "Newdistrict,M,V,,king,,X,,123,,,,\n")
        self.assertIn("Line 3", response.text)
        self.assertEqual(self.one("SELECT COUNT(*) FROM districts")[0], before)
        self.assertIn("Missing column", self.upload("a,b\n1,2\n").text)

    def test_export_neutralises_formulas(self):
        self.sign_in()
        self.db.execute("UPDATE representatives SET name = '=1+1' WHERE id = 1")
        self.db.commit()
        self.assertIn(",'=1+1,", self.client.get("/admin/export.csv").text)

    def test_removing_sample_data_keeps_real_records(self):
        self.sign_in()
        rep = self.one("SELECT * FROM representatives WHERE role = 'sarpanch'")
        self.post(f"/admin/representatives/{rep['id']}",
                  {"role": "sarpanch", "village_id": rep["village_id"], "name": "Real Person"})
        self.post("/admin/sample-data/delete")
        self.assertEqual([r[0] for r in self.db.execute("SELECT name FROM representatives")], ["Real Person"])
        self.assertEqual(self.one("SELECT COUNT(*) FROM villages")[0], 1)
        self.assertEqual(self.client.get(f"/villages/{rep['village_id']}").status_code, 200)
        self.assertNotIn("Delete sample data", self.client.get("/admin/").text)

    def test_login_limit_is_per_visitor_behind_a_proxy(self):
        with mock.patch.dict(os.environ, {"PRAJA_PROXY": "1"}):
            app = create_app({"DATA_DIR": self.folder.name, "TESTING": True})
        self.client = app.test_client()

        def attempt(address):
            return self.post("/admin/login", {"username": "a", "password": "b"},
                             headers={"X-Forwarded-For": address}).status_code

        # The first entry is made up by the visitor; only the last one counts.
        codes = [attempt(f"10.0.0.{n}, 203.0.113.1") for n in range(6)]
        self.assertEqual(codes[-1], 429)
        self.assertNotIn(429, codes[:5])
        self.assertNotEqual(attempt("203.0.113.2"), 429)

    def test_upgrading_an_old_database_keeps_everything(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "praja.db"
            old = connect(path)
            old.executescript((Path(self.app.root_path) / "schema.sql").read_text(encoding="utf-8"))
            old.executescript("""INSERT INTO districts (name) VALUES ('D');
                INSERT INTO mandals (district_id, name) VALUES (1, 'M');
                INSERT INTO representatives (role, name, photo, mandal_id) VALUES ('mpp', 'Real Person', 'a.jpg', 1);
                INSERT INTO representatives (role, name, mandal_id, is_sample) VALUES ('zptc', 'Made Up', 1, 1);""")
            old.close()
            for _ in range(2):  # the second start must change nothing
                create_app({"DATA_DIR": folder})
            new = connect(path)
            rows = new.execute("SELECT name, photo, bio FROM representatives ORDER BY id").fetchall()
            self.assertEqual(tuple(rows[0]), ("Real Person", "a.jpg", None))
            self.assertIn("sample text", rows[1]["bio"])
            self.assertEqual(new.execute("SELECT COUNT(*) FROM achievements").fetchone()[0], 2)
            new.close()
            self.assertTrue((Path(folder) / "praja-before-v1.db").exists())

    def test_profile_background_achievements_and_media(self):
        self.sign_in()
        rep = self.one("SELECT * FROM representatives WHERE role = 'sarpanch'")
        page = f"/representatives/{rep['id']}"
        admin = "/admin" + page
        self.assertIn("cover-village.svg", self.client.get(page).text)
        form = {"role": "sarpanch", "village_id": rep["village_id"], "name": "Real Person"}
        self.assertNotIn("sample text", self.client.get(admin).text)
        self.post(admin, {**form, "bio": "Born in <b>1970</b>", "website": "https://example.org",
                          "cover": (io.BytesIO(PNG), "c.png")})
        text = self.client.get(page).text
        self.assertIn("Born in &lt;b&gt;1970", text)
        self.assertNotIn("cover-village.svg", text)
        self.assertNotIn("Street lights in every lane", text)  # sample achievements are gone
        self.assertEqual(self.post(admin, {**form, "website": "javascript:alert(1)"}).status_code, 400)

        self.post(admin + "/achievements", {"title": "Built a school", "year": "2025",
                                            "link": "https://example.org/story"})
        for bad in ({"title": ""}, {"title": "Good title", "year": "1200"},
                    {"title": "Good title", "link": "javascript:alert(1)"}):
            self.assertEqual(self.post(admin + "/achievements", bad).status_code, 400)
        mp4 = b"\0\0\0\x18ftypmp42" + b"\0" * 20
        self.post(admin + "/media", {"images": [(io.BytesIO(PNG), "1.png"), (io.BytesIO(PNG), "2.png")],
                                     "video": (io.BytesIO(mp4), "v.mp4"), "caption": "Opening day",
                                     "youtube": "https://youtu.be/abcdefghijk?si=x"})
        text = self.client.get(page).text
        for wanted in ("Built a school", "https://example.org/story", "embed/abcdefghijk",
                       "<video", "Opening day"):
            self.assertIn(wanted, text)
        self.assertEqual(self.client.get(admin + "/profile").status_code, 200)
        uploads = Path(self.app.config["UPLOADS"])
        self.assertEqual(len(list(uploads.iterdir())), 4)
        for bad in ({}, {"youtube": "https://evil.example/watch?v=abcdefghijk"},
                    {"images": [(io.BytesIO(PNG), "1.png"), (io.BytesIO(b"<svg>"), "2.png")]}):
            self.assertEqual(self.post(admin + "/media", bad).status_code, 400)
        self.assertEqual(len(list(uploads.iterdir())), 4)  # rejected uploads leave no files
        image = self.one("SELECT id FROM media WHERE kind = 'image'")[0]
        self.post(f"/admin/media/{image}/delete")
        self.assertEqual(len(list(uploads.iterdir())), 3)
        self.post(admin + "/delete")
        self.assertEqual(list(uploads.iterdir()), [])
        self.assertEqual(self.one("SELECT COUNT(*) FROM media")[0], 0)

    def test_every_representative_has_a_share_button(self):
        self.db.execute("UPDATE representatives SET name = 'A & \"B\"', photo = 'p.jpg' WHERE id = 1")
        self.db.commit()
        for row in self.db.execute("SELECT id FROM representatives").fetchall():
            text = self.client.get(f"/representatives/{row[0]}").text
            self.assertIn('class="share"', text)
            self.assertIn(f'data-url="http://localhost/representatives/{row[0]}"', text)
        self.app.config["SESSION_COOKIE_SECURE"] = True  # as on the live server
        text = self.client.get("/representatives/1").text
        self.assertIn("https://wa.me/?text=A%20%26%20%22B%22", text)
        self.assertIn("%0Ahttps%3A//localhost/representatives/1", text)
        self.assertIn('<meta property="og:image" content="https://localhost/photos/p.jpg">', text)
        self.assertNotIn('"B"', text)

    def test_import_does_not_give_a_new_person_the_old_profile(self):
        self.sign_in()
        row = HEADER + "D1,M1,V1,,Sarpanch,,{},,,,,,\n"
        self.upload(row.format("First Person"))
        self.db.execute("UPDATE representatives SET bio = 'My story' WHERE name = 'First Person'")
        self.db.commit()
        self.upload(row.format("First Person"))
        self.assertEqual(self.one("SELECT bio FROM representatives WHERE name = 'First Person'")[0], "My story")
        self.upload(row.format("Second Person"))
        self.assertIsNone(self.one("SELECT bio FROM representatives WHERE name = 'Second Person'")[0])

    def test_only_signed_in_admins_can_send_large_files(self):
        big = {"photo": (io.BytesIO(PNG + b"\0" * 2_000_000), "a.png")}
        self.assertEqual(self.post("/admin/representatives/new", big).status_code, 413)
        self.sign_in()
        big = {"images": (io.BytesIO(PNG + b"\0" * 2_000_000), "a.png")}
        self.assertEqual(self.post("/admin/representatives/1/media", big).status_code, 302)

    def test_youtube_links(self):
        for link in ("https://www.youtube.com/watch?v=abcdefghijk&t=3", "https://youtu.be/abcdefghijk",
                     "https://m.youtube.com/shorts/abcdefghijk?x=1", "https://youtube.com/live/abcdefghijk"):
            self.assertEqual(services.youtube_id(link), "abcdefghijk", link)
        for link in ("", "https://youtube.com.evil.example/watch?v=abcdefghijk", "https://youtu.be/short",
                     "https://www.youtube.com/@channel"):
            self.assertIsNone(services.youtube_id(link), link)

    def test_locations(self):
        self.sign_in()
        self.post("/admin/locations", {"district": "Khammam", "mandal": "Wyra", "village": "V1",
                                       "segment": "S1", "pincode": "507165", "ward_count": "8"})
        row = self.one("SELECT * FROM villages WHERE name = 'V1'")
        self.assertEqual((row["pincode"], row["ward_count"]), ("507165", 8))
        self.assertIsNotNone(row["segment_id"])
        self.assertEqual(self.post("/admin/locations", {"district": "K", "village": "V"}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
