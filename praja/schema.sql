-- Location tree: district > mandal > (MPTC segment) > village (gram panchayat)
CREATE TABLE districts (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    is_sample INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE mandals (
    id INTEGER PRIMARY KEY,
    district_id INTEGER NOT NULL REFERENCES districts(id),
    name TEXT NOT NULL COLLATE NOCASE,
    is_sample INTEGER NOT NULL DEFAULT 0,
    UNIQUE (district_id, name)
);

-- An MPTC segment covers one or more villages of a mandal.
CREATE TABLE segments (
    id INTEGER PRIMARY KEY,
    mandal_id INTEGER NOT NULL REFERENCES mandals(id),
    name TEXT NOT NULL COLLATE NOCASE,
    is_sample INTEGER NOT NULL DEFAULT 0,
    UNIQUE (mandal_id, name)
);

CREATE TABLE villages (
    id INTEGER PRIMARY KEY,
    mandal_id INTEGER NOT NULL REFERENCES mandals(id),
    segment_id INTEGER REFERENCES segments(id),
    name TEXT NOT NULL COLLATE NOCASE,
    pincode TEXT,
    ward_count INTEGER NOT NULL DEFAULT 0,
    is_sample INTEGER NOT NULL DEFAULT 0,
    UNIQUE (mandal_id, name)
);

CREATE TABLE representatives (
    id INTEGER PRIMARY KEY,
    role TEXT NOT NULL,
    name TEXT NOT NULL,
    gender TEXT,
    phone TEXT,
    email TEXT,
    party TEXT,
    term_start TEXT,
    term_end TEXT,
    photo TEXT,
    mandal_id INTEGER NOT NULL REFERENCES mandals(id),
    segment_id INTEGER REFERENCES segments(id),
    village_id INTEGER REFERENCES villages(id),
    ward_no INTEGER,
    is_sample INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (
        (role IN ('sarpanch', 'deputy_sarpanch')
            AND village_id IS NOT NULL AND ward_no IS NULL AND segment_id IS NULL)
        OR (role = 'ward_member'
            AND village_id IS NOT NULL AND ward_no IS NOT NULL AND segment_id IS NULL)
        OR (role = 'mptc'
            AND segment_id IS NOT NULL AND village_id IS NULL AND ward_no IS NULL)
        OR (role IN ('mpp', 'zptc')
            AND segment_id IS NULL AND village_id IS NULL AND ward_no IS NULL)
    )
);

-- One person per seat, enforced by the database.
CREATE UNIQUE INDEX seat_village ON representatives (role, village_id)
    WHERE role IN ('sarpanch', 'deputy_sarpanch');
CREATE UNIQUE INDEX seat_ward ON representatives (village_id, ward_no)
    WHERE role = 'ward_member';
CREATE UNIQUE INDEX seat_segment ON representatives (segment_id) WHERE role = 'mptc';
CREATE UNIQUE INDEX seat_mandal ON representatives (role, mandal_id)
    WHERE role IN ('mpp', 'zptc');
CREATE INDEX rep_mandal ON representatives (mandal_id);

CREATE TABLE grievances (
    id INTEGER PRIMARY KEY,
    ref TEXT NOT NULL UNIQUE,
    village_id INTEGER NOT NULL REFERENCES villages(id),
    name TEXT NOT NULL,
    phone TEXT NOT NULL,
    category TEXT NOT NULL,
    description TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'new',
    response TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE admins (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL
);
