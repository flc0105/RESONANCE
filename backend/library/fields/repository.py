"""Narrow SQLite projections for library fields. All relations return track, album and value."""
from functools import lru_cache
import json

from backend.library.sources import source_id
from backend.library.visibility import enabled_library
from backend.metadata import query as metadata
from .contract import ALBUM_COLUMNS, RULES, SAVED, TRACK_FACTS, credit_role, spec_label
from .values import Album, Track, file_value

_VISIBLE = f"{enabled_library('t')} AND t.available=1"
_ALBUM_AGGREGATES = {
    'album.track_count': 'count(*)',
    'album.disc_count': 'count(DISTINCT coalesce(nullif(t.disc,0),1))',
    'album.duration': 'sum(coalesce(t.duration,0))',
    'album.added_at': 'max(t.added_at)',
    'album.first_added_at': 'min(t.added_at)',
}


def track_scalar(expression):
    return f"""SELECT t.id AS track_id,t.album_id,{expression} AS value FROM tracks t
        WHERE {_VISIBLE} AND trim({expression})<>''""", []


def album_members(values):
    """Expand each album value to all available members, including mixed-spec albums."""
    return f"""SELECT t.id AS track_id,t.album_id,a.value FROM ({values}) a
        JOIN tracks t ON t.album_id=a.entity_id WHERE {_VISIBLE} AND trim(a.value)<>''""", []


def album_facts(c, path):
    if path == 'album.id':
        return track_scalar('t.album_id')
    if path in ALBUM_COLUMNS:
        # Match the same representative as Album.fact, even when label casing varies.
        column = ALBUM_COLUMNS[path]
        return album_members(f"""SELECT album_id AS entity_id,{column} AS value FROM (
            SELECT t.album_id,t.{column},row_number() OVER (
                PARTITION BY t.album_id ORDER BY t.disc,t.track,t.id) AS pos
            FROM tracks t WHERE {_VISIBLE}) WHERE pos=1""")
    if path in _ALBUM_AGGREGATES:
        # Only the first addition includes historical, unavailable members.
        where = enabled_library('t') if path == 'album.first_added_at' else _VISIBLE
        return album_members(f"""SELECT t.album_id AS entity_id,
            CAST({_ALBUM_AGGREGATES[path]} AS TEXT) AS value
            FROM tracks t WHERE {where} GROUP BY t.album_id""")
    if path == 'album.audio.specs':
        c.create_function('audio_spec_label', 2, spec_label, deterministic=True)
        expression = 'audio_spec_label(t.bits,t.rate)'
    elif path == 'album.audio.codecs':
        expression = 't.codec'
    else:
        raise KeyError(path)
    return album_members(f"""SELECT DISTINCT t.album_id AS entity_id,{expression} AS value
        FROM tracks t WHERE {_VISIBLE}""")


def _saved_inputs(path):
    """Follow the configured dependencies. Never read an undeclared saved value."""
    for key in RULES.get(path, ()):
        if key in RULES:
            yield from _saved_inputs(key)
        else:
            if credit_role(key):
                key = 'track.saved.credits'
            if key in SAVED:
                yield SAVED[key]


def _projection(path):
    joins, values = [], {}
    for scope, key in _saved_inputs(path):
        column = 'id' if scope == 'track' else 'album_id'
        alias = f'{scope}_input'
        joins.append(f'LEFT JOIN ({metadata.saved_field(scope,key)}) {alias} ON {alias}.entity_id=t.{column}')
        values[scope] = (key, f'{alias}.value')
    return ' '.join(joins), values


def computed_tracks(c, path, protected):
    if path == 'track.source_id':
        c.create_function('library_source_id', 1, source_id, deterministic=True)
        return track_scalar('library_source_id(t.source)')
    if path in TRACK_FACTS and path.startswith('track.file.'):
        name = 'file_' + path.rsplit('.', 1)[1]
        c.create_function(name, 1, lambda rel: file_value(rel, path), deterministic=True)
        return track_scalar(f'{name}(t.rel)')

    if path not in RULES and not path.startswith('track.tag.'):
        raise KeyError(path)
    joins, inputs = _projection(path)
    track_key, track_value = inputs.get('track', (None, 'NULL'))
    album_key, album_value = inputs.get('album', (None, 'NULL'))
    needs_album = any(key.startswith('album.') for key in RULES.get(path, ()))

    # Reuse only identical inputs within this connection. The same resolver drives details.
    @lru_cache(maxsize=128)
    def labels(field, tags, codec, date, saved, parent):
        album = Album(metadata.projected_input('album', album_key, parent), ()) if needs_album else None
        row = {'tags': tags, 'codec': codec, 'date': date}
        track = Track(row, metadata.projected_input('track', track_key, saved), album, protected)
        value = track.get(field)
        values = value if isinstance(value, list) else [value]
        return json.dumps(list(dict.fromkeys(str(v) for v in values if v is not None and str(v).strip())),
                          ensure_ascii=False)

    # Raw tag names are bound values. Only registered effective paths name SQL functions.
    function = path.replace('.', '_') if path in RULES else 'track_tag_values'
    c.create_function(function, 6, labels, deterministic=True)
    return f"""SELECT t.id AS track_id,t.album_id,f.value FROM tracks t {joins}
        CROSS JOIN json_each({function}(?,t.tags,t.codec,t.date,{track_value},{album_value})) f
        WHERE {_VISIBLE}""", [path]


def computed_albums(c, path):
    if path not in RULES:
        raise KeyError(path)
    joins, inputs = _projection(path)
    key, saved = inputs.get('album', (None, 'NULL'))

    class AlbumValue:
        def __init__(self):
            self.rows = []

        def step(self, tags, date, value):
            self.rows.append({'tags': tags, 'date': date})
            self.saved = value

        def finalize(self):
            overlay = metadata.projected_input('album', key, self.saved)
            return Album(overlay, self.rows).get(path)

    function = path.replace('.', '_')
    c.create_aggregate(function, 3, AlbumValue)
    return album_members(f"""SELECT album_id AS entity_id,{function}(tags,date,adopted) AS value
        FROM (SELECT t.album_id,t.tags,t.date,{saved} AS adopted FROM tracks t {joins}
              WHERE {_VISIBLE} ORDER BY t.album_id,t.disc,t.track,t.id) GROUP BY album_id""")


def distribution(c, relation):
    sql, args = relation
    return [dict(r) for r in c.execute(f"""SELECT value,count(*) AS tracks,count(DISTINCT album_id) AS albums
        FROM ({sql}) GROUP BY value ORDER BY value COLLATE NOCASE,value""", args)]
