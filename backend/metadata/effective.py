"""Resolve saved overlays and exact original tag fields for library consumers."""
from backend.library.tracks import repository as tracks_repo
from backend.media.audio_info import row_tag_fields
from backend.metadata.contract import TAG_SOURCE, TAG_FIELDS
from backend.metadata.album import genre_values, genre_key
from backend.metadata.repository import get_meta
from backend.metadata.track import split_credit_names, credit_values, original_isrc


def raw_values(row, field, *, vorbis=True, fields=None):
    if vorbis and row['codec'] not in ('FLAC', 'VORBIS', 'OPUS'):
        return []
    fields = row_tag_fields(row) if fields is None else fields
    return [v.strip() for v in fields.get(field, ()) if isinstance(v, str) and v.strip()]


def genre_tags(row):
    try:
        return genre_values(raw_values(row, 'genre'))
    except ValueError:
        return []


def track_tags(row, protected=()):
    result = {}
    fields = row_tag_fields(row)
    for field in TAG_FIELDS['track']:
        if field == 'isrc':
            continue
        values = raw_values(row, field, fields=fields)
        try:
            if field == 'genre':
                values = genre_values(values)
            else:
                values = split_credit_names(values[0], protected) if len(values) == 1 else credit_values(values)
        except ValueError:
            values = []
        if values:
            result[field] = values
    if (isrc := original_isrc(fields)):
        result['isrc'] = isrc
    return result


def resolve(overlay, fallback):
    meta, sources = dict(overlay['meta']), dict(overlay['sources'])
    for field, value in fallback.items():
        if field not in meta and value:
            meta[field], sources[field] = value, TAG_SOURCE
    return {'meta': meta, 'sources': sources}


def track(row, overlay, protected=()):
    return resolve(overlay, track_tags(row, protected))


def album_tags(rows):
    seen, values = set(), []
    for row in rows:
        for value in genre_tags(row):
            key = genre_key(value)
            if key and key not in seen:
                seen.add(key)
                values.append(value)
    return {'genre': values} if values else {}


def album(c, album_id, rows=None, overlay=None):
    if overlay is None:
        overlay = get_meta(c, album_id)
    if 'genre' in overlay['meta']:
        return resolve(overlay, {})
    if rows is None:
        rows = tracks_repo.album_tag_rows(c, album_id)
    return resolve(overlay, album_tags(rows))


def credits(row, track_metadata, album_metadata, protected=()):
    meta = track_metadata['meta']
    copyright = album_metadata['meta']
    rights = [copyright['copyright']] if copyright.get('copyright') else []
    if 'copyright' not in copyright:
        rights = raw_values(row, 'copyright')
    label = [copyright['record_label']] if copyright.get('record_label') else []
    composer = meta.get('composer') or track_tags(row, protected).get('composer', [])
    return {'primary_artist': raw_values(row, 'albumartist', vorbis=False),
            'composer': composer, 'lyricist': meta.get('lyricist', []), 'arranger': meta.get('arranger', []), 'producer': meta.get('producer', []), 'copyright': meta.get('copyright') or rights, 'record_label': label}
