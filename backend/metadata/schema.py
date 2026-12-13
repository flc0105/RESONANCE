"""Saved metadata overlay tables."""
METADATA_SCHEMA = f'''
CREATE TABLE IF NOT EXISTS track_meta(track_id TEXT PRIMARY KEY NOT NULL, meta TEXT NOT NULL, sources TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS album_meta(album_id TEXT PRIMARY KEY NOT NULL, meta TEXT NOT NULL, sources TEXT NOT NULL, identifiers TEXT NOT NULL DEFAULT '{{}}' CHECK(json_valid(identifiers) AND json_type(identifiers)='object'));
'''
