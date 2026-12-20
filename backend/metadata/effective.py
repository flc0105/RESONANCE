"""Original tag readers used by acquisition and library field resolution."""
from backend.media.audio_info import row_tag_fields
from backend.metadata.contract import field_type, keys
from backend.metadata.album import genre_values, genre_key
from backend.metadata.track import split_credit_names, credit_values, original_isrc


def raw_values(row, field, *, vorbis=True, fields=None):
    if vorbis and row['codec'] not in ('FLAC', 'VORBIS', 'OPUS'):
        return []
    fields = row_tag_fields(row) if fields is None else fields
    return [v.strip() for v in fields.get(field, ()) if isinstance(v, str) and v.strip()]


def genre_tags(row, *, fields=None):
    try:
        return genre_values(raw_values(row, 'genre', fields=fields))
    except ValueError:
        return []


def can_read_tags(scope, key):
    """Whether the Tag source can extract this declared field."""
    kind = field_type(scope, key)
    return (key == 'genre' and kind == 'genre') if scope == 'album' else kind in ('genre', 'names', 'isrc')


def original_names(row, key, protected=(), *, fields=None):
    values = raw_values(row, key, fields=fields)
    try:
        return split_credit_names(values[0], protected) if len(values) == 1 else credit_values(values)
    except ValueError:
        return []


def track_tags(row, protected=()):
    fields = row_tag_fields(row)
    result = {}
    for key in keys('track'):
        if not can_read_tags('track', key):
            continue
        kind = field_type('track', key)
        if kind == 'isrc':
            values = original_isrc(fields)
        elif kind == 'genre':
            values = genre_tags(row)
        else:
            values = original_names(row, key, protected, fields=fields)
        if values:
            result[key] = values
    return result


def album_tags(rows):
    if not can_read_tags('album', 'genre'):
        return {}
    return {'genre': values} if (values := album_genres(rows)) else {}


def album_genres(rows):
    seen, values = set(), []
    for row in rows:
        for value in genre_tags(row):
            key = genre_key(value)
            if key and key not in seen:
                seen.add(key)
                values.append(value)
    return values

