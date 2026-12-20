"""Pure, lazy resolution over a caller-owned snapshot. No I/O in field access."""
from dataclasses import dataclass
from functools import cached_property
import json

from backend.media.audio_info import tag_fields
from backend.metadata import effective as tags
from backend.metadata.track import original_isrc
from pathlib import PurePosixPath
from backend.library.sources import source_id
from .contract import ALBUM_COLUMNS, credit_role, FACTS, RULES, SAVED, audio_spec
from .dates import album_tag_date, calendar_value, track_tag_date


@dataclass(frozen=True)
class Value:
    value: object = None
    origin: str = ''
    source: str = ''


MISSING = Value()


class Record:
    def __init__(self, scope, saved):
        self.scope = scope
        self.saved = saved
        self.cache = {}

    def get(self, name):
        return self.resolve(name).value

    def resolve(self, name):
        if not name.startswith(self.scope + '.'):
            raise KeyError(name)
        if name not in self.cache:
            if name in RULES:
                result = self._effective(name)
            elif self.scope == 'track' and (role := credit_role(name)):
                group = self.resolve('track.saved.credits')
                names = (group.value or {}).get(role)
                result = Value(names, name, group.source) if names else MISSING
            elif name.startswith(self.scope + '.saved.'):
                key = name.split('.', 2)[2]
                result = (Value(self.saved['meta'][key], name, self.saved['sources'].get(key, ''))
                          if name in SAVED and key in self.saved['meta'] else MISSING)
            else:
                result = self.fact(name)
            self.cache[name] = result
        return self.cache[name]

    def _effective(self, name):
        for path in RULES[name]:
            result = self.input(path)
            if result is MISSING:
                continue
            value = result.value
            if name.endswith('.release_year'):
                return Value(int(value[:4]), result.origin, result.source) if value else MISSING
            if name.endswith('.release_date'):
                if isinstance(value, list):
                    if not value:
                        return Value(None, result.origin, result.source)
                    value = value[0]
                value = calendar_value(value)
                if not value:
                    continue
            elif name == 'track.effective.copyright':
                if not value:
                    continue
                if isinstance(value, str):
                    value = [value]
            return Value(value, result.origin, result.source)
        return MISSING


class Album(Record):
    def __init__(self, saved, rows):
        super().__init__('album', saved)
        self.rows = rows

    def input(self, path):
        if path in ('album.tracks.label','album.tracks.organization','album.tracks.copyright'):
            key = path.rsplit('.', 1)[1]
            value = next((v for row in self.rows for v in tags.raw_values(row, key, vorbis=False)), None)
        elif path == 'album.tracks.genre':
            value = tags.album_genres(self.rows)
        elif path == 'album.tracks.release_date':
            value = album_tag_date(self.rows)
        else:
            return self.resolve(path)
        return Value(value, path, 'tag') if value else MISSING

    def fact(self, name):
        rows = self.rows
        if name in ALBUM_COLUMNS:
            result = rows[0][ALBUM_COLUMNS[name]] if rows else None
        elif name == 'album.track_count':
            result = len(rows)
        elif name == 'album.disc_count':
            result = len({r['disc'] or 1 for r in rows})
        elif name == 'album.duration':
            result = sum(r['duration'] or 0 for r in rows)
        elif name == 'album.audio.specs':
            result = sorted({s for r in rows if (s := audio_spec(r['bits'],r['rate']))})
        elif name == 'album.audio.codecs':
            result = sorted({r['codec'] for r in rows if r['codec']})
        elif name == 'album.added_at':
            result = max((r['added_at'] for r in rows), default=None)
        elif name == 'album.first_added_at':
            result = min((r['first_added_at'] if 'first_added_at' in r.keys() else r['added_at'] for r in rows), default=None)
        else:
            raise KeyError(name)
        return Value(result, name)


def file_value(relative_path, name):
    path = PurePosixPath(relative_path)
    if name == 'track.file.extension':
        return path.suffix.lower().lstrip('.')
    if name == 'track.file.directory':
        return str(path.parent)
    if name == 'track.file.name':
        return path.name
    raise KeyError(name)


class Track(Record):
    def __init__(self, row, saved, album=None, protected=(), *, raw=None):
        super().__init__('track', saved)
        self.row, self.album, self.protected = row, album, protected
        self._raw = raw

    @cached_property
    def raw(self):
        return self._raw if self._raw is not None else json.loads(self.row['tags'] or '[]')

    @cached_property
    def tags(self):
        return tag_fields(self.raw)

    def fact(self, name):
        if name == 'track.raw_tags':
            return Value(self.raw, name)
        if name.startswith('track.tag.') and name[10:]:
            values = self.tags.get(name[10:].casefold())
            return Value(values, name, 'tag') if values else MISSING
        if name == 'track.source_id':
            return Value(source_id(self.row['source']), name)
        if name in ('track.file.extension','track.file.directory','track.file.name'):
            return Value(file_value(self.row['rel'], name), name)
        if name == 'track.audio.spec':
            return Value(audio_spec(self.row['bits'], self.row['rate']), name)
        return Value(self.row[FACTS[name]], name)

    def input(self, path):
        if path.startswith('album.'):
            if self.album is None:
                raise ValueError(f'Album context required for {path}')
            return self.album.resolve(path)
        if path == 'track.tag.composer':
            value = tags.original_names(self.row, 'composer', self.protected, fields=self.tags)
        elif path == 'track.tag.genre':
            value = tags.genre_tags(self.row, fields=self.tags)
        elif path == 'track.tag.isrc':
            value = original_isrc(self.tags)
        elif path == 'track.tag.date':
            value = track_tag_date(self.tags)
        elif path == 'track.tag.copyright':
            value = tags.raw_values(self.row, 'copyright', fields=self.tags)
        else:
            return self.resolve(path)
        return Value(value, path, 'tag') if value else MISSING
