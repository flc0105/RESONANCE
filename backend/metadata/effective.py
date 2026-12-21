"""Original tag readers used by acquisition and library field resolution."""
from backend.media.audio_info import row_tag_fields
from backend.metadata.contract import field_type, keys, tag_fields as declared_tag_fields
from backend.metadata.album import genre_values, genre_key
from backend.metadata.track import split_credit_names, credit_values


def raw_values(row, field, *, vorbis=True, fields=None):
    if vorbis and row['codec'] not in ('FLAC', 'VORBIS', 'OPUS'):
        return []
    fields = row_tag_fields(row) if fields is None else fields
    return [v.strip() for v in fields.get(field.casefold(), ()) if isinstance(v, str) and v.strip()]


def genre_tags(row, *, fields=None, scope='track'):
    try:
        return genre_values(declared_values(row, scope, 'genre', fields=fields))
    except ValueError:
        return []


def declared_values(row, scope, key, *, fields=None):
    """Read the first nonempty tag field declared for this metadata field."""
    values = row_tag_fields(row) if fields is None else fields
    for tag in declared_tag_fields(scope, key):
        found = raw_values(row, tag, fields=values)
        if found:
            return found
    return []


def can_read_tags(scope, key):
    """Whether the Tag source can extract this declared field."""
    return bool(declared_tag_fields(scope, key))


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
            values = []
            from backend.metadata.track import isrc_value
            for tag in declared_tag_fields('track', key):
                candidates = {isrc_value(value) for value in raw_values(row, tag, fields=fields)} - {''}
                if len(candidates) == 1:
                    values = [next(iter(candidates))]
                    break
                if len(candidates) > 1:
                    break
        elif kind == 'genre':
            values = genre_tags(row, fields=fields, scope='track')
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
        for value in genre_tags(row, scope='album'):
            key = genre_key(value)
            if key and key not in seen:
                seen.add(key)
                values.append(value)
    return values

