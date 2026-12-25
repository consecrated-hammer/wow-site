# GeoNames place-search snapshot

These files were downloaded from the official GeoNames daily dump on
2026-09-04:

- `https://download.geonames.org/export/dump/cities500.zip`
- `https://download.geonames.org/export/dump/admin1CodesASCII.txt`
- `https://download.geonames.org/export/dump/countryInfo.txt`

The data is licensed under Creative Commons Attribution 4.0. See
https://www.geonames.org/ and the readme in the official dump directory.

`scripts/build_place_index.py` converts this snapshot into the read-only SQLite
search index used by When. The source snapshot is committed so development and
container builds are reproducible and do not depend on a live third-party API.
