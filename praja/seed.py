"""Invented sample data, so the site can be tried before real data is loaded.

District and mandal names are real places in Telangana. The villages and every
person are made up. All rows are flagged is_sample, shown as such on the site,
and can be removed from the admin panel in one step. Phone numbers are zeros so
that nobody can be called by mistake.
"""
import random

PLACES = {
    "Karimnagar": ["Choppadandi", "Manakondur"],
    "Nalgonda": ["Kattangur", "Nakrekal"],
    "Warangal": ["Parvathagiri", "Wardhannapet"],
}
VILLAGES = [
    "Ramapuram", "Lakshmipuram", "Gopalapuram", "Venkatapuram", "Sitarampuram",
    "Narsimhulapalle", "Kothapalle", "Chinthalapalle", "Mallampalle", "Rangapuram",
    "Peddacheruvu", "Tatipalle", "Bheemaram", "Annaram", "Kondapuram",
    "Somaram", "Yellareddypalle", "Nagaram",
]
SURNAMES = ["Gaddam", "Bandi", "Kota", "Mekala", "Pulla", "Racha", "Sunkari",
            "Thota", "Vemula", "Yerra", "Boda", "Chinthala"]
WOMEN = ["Lavanya", "Padma", "Swapna", "Sujatha", "Anitha", "Rajitha", "Kavitha", "Saritha"]
MEN = ["Ramesh", "Srinivas", "Mahesh", "Ravinder", "Suresh", "Naresh", "Yadagiri", "Sampath"]


def seed(db):
    rng = random.Random(7)
    village_names = iter(VILLAGES)

    def insert(table, **values):
        columns = ", ".join(values)
        marks = ", ".join("?" * len(values))
        return db.execute(
            f"INSERT INTO {table} ({columns}, is_sample) VALUES ({marks}, 1)",
            tuple(values.values()),
        ).lastrowid

    def person(role, mandal, **seat):
        gender = rng.choice(["Female", "Male"])
        first = rng.choice(WOMEN if gender == "Female" else MEN)
        insert("representatives", role=role, name=f"{rng.choice(SURNAMES)} {first}",
               gender=gender, phone="0000000000", mandal_id=mandal,
               term_start="2026-01-01", term_end="2030-12-31", **seat)

    for district_name, mandal_names in PLACES.items():
        district = insert("districts", name=district_name)
        for mandal_name in mandal_names:
            mandal = insert("mandals", district_id=district, name=mandal_name)
            person("mpp", mandal)
            person("zptc", mandal)
            segments = []
            for number in range(3):
                village_name = next(village_names)
                if number < 2:  # the second segment covers two villages
                    segments.append(insert("segments", mandal_id=mandal, name=village_name))
                    person("mptc", mandal, segment_id=segments[-1])
                wards = rng.choice([6, 8, 10])
                village = insert("villages", mandal_id=mandal, segment_id=segments[-1],
                                 name=village_name, ward_count=wards)
                person("sarpanch", mandal, village_id=village)
                if rng.random() > 0.15:
                    person("deputy_sarpanch", mandal, village_id=village)
                for ward in range(1, wards + 1):
                    if rng.random() > 0.08:  # leave a few seats vacant
                        person("ward_member", mandal, village_id=village, ward_no=ward)


SAMPLE_ACHIEVEMENTS = {
    "village": [("Street lights in every lane", 2026, "LED lights fitted across the village."),
                ("Drinking water line repaired", 2026, "Old pipes replaced near the school.")],
    "ward": [("Drain cleaned before the monsoon", 2026, "Work done with ward volunteers.")],
    "segment": [("Bus shelter built", 2026, "Shelter for students waiting for the morning bus.")],
    "mandal": [("Health camps in all villages", 2026, "Free eye and blood pressure checks."),
               ("Approach road approved", 2026, "Road linking three villages to the mandal centre.")],
}


def seed_details(db):
    """Give sample people a background and achievements. Real records are left alone."""
    from .services import ROLES

    for rep_id, role in db.execute(
            "SELECT id, role FROM representatives WHERE is_sample = 1").fetchall():
        info = ROLES[role]
        db.execute(
            "UPDATE representatives SET bio = ?, education = ?, occupation = ? WHERE id = ?",
            (f"This is sample text. Use this space for the {info['label']}'s early life, family, "
             "public work and earlier positions held.", "Sample: B.A.", "Sample: Farmer", rep_id))
        db.executemany(
            "INSERT INTO achievements (rep_id, title, year, description, is_sample) VALUES (?, ?, ?, ?, 1)",
            [(rep_id, *item) for item in SAMPLE_ACHIEVEMENTS[info["scope"]]])
