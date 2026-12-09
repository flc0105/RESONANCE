"""Resolve saved overlays and exact original tag fields for library consumers."""
import json
from .album_meta import genre_values, genre_key, get_meta
from .track_meta import split_credit_names, credit_values, isrc_tags


def raw_values(row, field, *, vorbis=True):
    if vorbis and row['codec'] not in ('FLAC', 'OGG', 'OPUS'):
        return []
    return [v.strip() for k, v in json.loads(row['tags'] or '[]')
            if k.casefold() == field and isinstance(v, str) and v.strip()]


def genre_tags(row):
    try:
        return genre_values(raw_values(row, 'genre'))
    except ValueError:
        return []


def track_tags(row, protected=()):
    result = {}
    for field in ('composer', 'lyricist', 'arranger', 'producer', 'genre'):
        values = raw_values(row, field)
        try:
            if field == 'genre':
                values = genre_values(values)
            else:
                values = split_credit_names(values[0], protected) if len(values) == 1 else credit_values(values)
        except ValueError:
            values = []
        if values:
            result[field] = values
    if (isrc := isrc_tags(row)):
        result['isrc'] = isrc
    return result


def resolve(overlay, fallback):
    meta, sources = dict(overlay['meta']), dict(overlay['sources'])
    for field, value in fallback.items():
        if field not in meta and value:
            meta[field], sources[field] = value, 'tag'
    return {'meta': meta, 'sources': sources}


def track(row, overlay, protected=()):
    tags = track_tags(row, protected)
    result = resolve(overlay, tags)
    if tags.get('isrc'):
        result['meta']['isrc'], result['sources']['isrc'] = tags['isrc'], 'tag'
    return result


def album(c, album_id, rows=None, overlay=None):
    if overlay is None:
        overlay = get_meta(c, album_id)
    fallback = {}
    if 'genre' not in overlay['meta']:
        if rows is None:
            rows = c.execute('SELECT codec,tags FROM tracks WHERE album_id=? AND available=1 ORDER BY disc,track,id', (album_id,))
        seen = set()
        values = []
        for row in rows:
            for value in genre_tags(row):
                key = genre_key(value)
                if key and key not in seen:
                    seen.add(key)
                    values.append(value)
        if values:
            fallback['genre'] = values
    return resolve(overlay, fallback)


def credits(row, track_metadata, album_metadata):
    meta = track_metadata['meta']
    copyright = album_metadata['meta']
    rights = [copyright['copyright']] if copyright.get('copyright') else []
    if 'copyright' not in copyright:
        rights = raw_values(row, 'copyright')
    label = [copyright['record_label']] if copyright.get('record_label') else []
    return {'primary_artist': raw_values(row, 'albumartist', vorbis=False),
            'composer': meta.get('composer', []), 'lyricist': meta.get('lyricist', []), 'arranger': meta.get('arranger', []), 'producer': meta.get('producer', []), 'copyright': meta.get('copyright') or rights, 'record_label': label}
