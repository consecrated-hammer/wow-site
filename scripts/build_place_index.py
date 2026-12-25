#!/usr/bin/env python3
"""Build the read-only When place-search index from a GeoNames snapshot."""

import argparse
import csv
import sqlite3
import zipfile
from pathlib import Path


def load_admin1(path: Path) -> dict[str, str]:
    result = {}
    with path.open(encoding="utf-8") as source:
        for code, name, _ascii_name, _geoname_id in csv.reader(source, delimiter="\t"):
            result[code] = name
    return result


def load_countries(path: Path) -> dict[str, str]:
    result = {}
    with path.open(encoding="utf-8") as source:
        for row in csv.reader((line for line in source if not line.startswith("#")), delimiter="\t"):
            if len(row) > 4:
                result[row[0]] = row[4]
    return result


def compact_alternate_names(value: str, primary_names: set[str]) -> str:
    names = []
    seen = set(primary_names)
    for name in value.split(","):
        normalized = name.casefold()
        if len(name) < 2 or normalized in seen:
            continue
        names.append(name)
        seen.add(normalized)
        if len(names) == 24 or sum(map(len, names)) > 600:
            break
    return " ".join(names)


def build_index(source_dir: Path, output: Path) -> None:
    admin1 = load_admin1(source_dir / "admin1CodesASCII.txt")
    countries = load_countries(source_dir / "countryInfo.txt")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.unlink(missing_ok=True)
    connection = sqlite3.connect(output)
    connection.executescript(
        """
        PRAGMA journal_mode=OFF;
        PRAGMA synchronous=OFF;
        CREATE TABLE places (
            geoname_id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            region TEXT NOT NULL,
            country TEXT NOT NULL,
            country_code TEXT NOT NULL,
            timezone TEXT NOT NULL,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            population INTEGER NOT NULL,
            alternate_names TEXT NOT NULL
        );
        CREATE VIRTUAL TABLE place_search USING fts5(
            name, region, country, alternate_names,
            content='places', content_rowid='geoname_id',
            tokenize='unicode61 remove_diacritics 2'
        );
        """
    )

    rows = []
    with zipfile.ZipFile(source_dir / "cities500.zip") as archive:
        filename = next(name for name in archive.namelist() if name.endswith(".txt"))
        with archive.open(filename) as raw:
            lines = (line.decode("utf-8") for line in raw)
            for columns in csv.reader(lines, delimiter="\t"):
                if len(columns) < 18 or not columns[17]:
                    continue
                country_code = columns[8]
                name = columns[1]
                ascii_name = columns[2]
                rows.append((
                    int(columns[0]),
                    name,
                    admin1.get(f"{country_code}.{columns[10]}", ""),
                    countries.get(country_code, country_code),
                    country_code,
                    columns[17],
                    float(columns[4]),
                    float(columns[5]),
                    int(columns[14] or 0),
                    compact_alternate_names(columns[3], {name.casefold(), ascii_name.casefold()}),
                ))
                if len(rows) == 5000:
                    connection.executemany("INSERT INTO places VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
                    rows.clear()
    if rows:
        connection.executemany("INSERT INTO places VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
    connection.execute("INSERT INTO place_search(rowid, name, region, country, alternate_names) SELECT geoname_id, name, region, country, alternate_names FROM places")
    connection.execute("INSERT INTO place_search(place_search) VALUES ('optimize')")
    connection.commit()
    connection.execute("VACUUM")
    count = connection.execute("SELECT COUNT(*) FROM places").fetchone()[0]
    connection.close()
    print(f"Built {output} with {count:,} places")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args()
    build_index(arguments.source_dir, arguments.output)
