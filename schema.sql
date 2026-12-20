PRAGMA foreign_keys = ON;

CREATE TABLE zones (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE CHECK(length(trim(name)) > 0)
);

CREATE TABLE deliveries (
    id INTEGER PRIMARY KEY,
    zone_id INTEGER NOT NULL REFERENCES zones(id),
    km REAL NOT NULL CHECK(km > 0),
    minutes INTEGER NOT NULL CHECK(minutes > 0),
    cost INTEGER NOT NULL CHECK(cost > 0)
) STRICT;

CREATE INDEX idx_distance_time ON deliveries(km, minutes);
CREATE INDEX idx_zone ON deliveries(zone_id);
