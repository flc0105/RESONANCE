"""Shared catalog product previews, track facts and evidence comparisons."""
import json
import re
from datetime import date, time
from dataclasses import dataclass, field
from typing import TypedDict
from backend.metadata.track import name_key, isrc_value, original_isrc
from backend.media.audio_info import row_tag_fields
from .mapping import decode, album_root, track_roots, track_attrs, resolve, extract
from .results import FieldStatus
from .handlers import resolve_handler


def text(value):
    return name_key(value) if isinstance(value, str) else ''


def positive(value):
    try:
        n = int(value)
        return n if n > 0 else 0
    except (TypeError, ValueError, OverflowError):
        return 0


class TrackFacts(TypedDict):
    id: str
    title: str | None
    disc: int | None
    track: int | None
    duration: float
    isrc: str


@dataclass(frozen=True)
class TrackMapping:
    spec: dict
    title_fallback: str | None = None

    def value(self, row, field):
        return resolve(self.spec[field], row) if field in self.spec else None

    def position(self, row):
        if 'positionHandler' in self.spec:
            return resolve_handler(self.spec['positionHandler'])(row)
        return positive(self.value(row, 'disc')), positive(self.value(row, 'track'))

    def identity(self, row):
        return str(resolve(self.spec['id'], row) or '')

    def facts(self, row) -> TrackFacts:
        disc, number = self.position(row)
        duration = positive(self.value(row, 'duration')) / (1000 if self.spec.get('durationUnit') == 'milliseconds' else 1)
        raw_isrc = self.value(row, 'isrc')
        return dict(id=str(self.value(row, 'id') or ''), title=self.value(row, 'title'), disc=disc, track=number,
                    duration=duration, isrc=text(isrc_value(raw_isrc) or raw_isrc))

    def titles(self, rows):
        titles = [resolve(self.spec['title'], row) for row in rows]
        return titles if self.title_fallback is None else [title or self.title_fallback for title in titles]

    def first_isrc(self, rows):
        """Disc 1 / Track 1 only; response order is not recording identity."""
        first = [row for row in rows if isinstance(row, dict) and self.position(row) == (1, 1)]
        return isrc_value(self.value(first[0], 'isrc')) if len(first) == 1 else ''


def product_date(value):
    """Keep the provider's calendar precision without consulting saved fields."""
    text = str(value or '').strip()
    match = re.fullmatch(r'([0-9]{4})(?:([./-])([0-9]{1,2})(?:\2([0-9]{1,2})(?:[ T](.+))?)?)?', text)
    if not match:
        return ''
    year, _, month, day, clock = match.groups()
    try:
        if clock:
            time.fromisoformat(clock)
        normalized = date(int(year), int(month or 1), int(day or 1)).isoformat()
    except ValueError:
        return ''
    return normalized[:10 if day else 7 if month else 4]


def product_preview(facts, rows, mapping, *, url, catalogs, raw, filename, raw_format='json', declared_count=None):
    """Project native product facts and the returned track list to the common detail contract.

    A provider may declare a release count that differs from the returned songs.
    Preserve the raw response and all native catalog identifiers for matching.
    """
    return dict(facts, url=url, catalogs=list(catalogs),
                tracks=len(rows) if declared_count is None else declared_count,
                trackTitles=mapping.titles(rows), raw=raw, filename=filename, format=raw_format)


_UNDECODED = object()


@dataclass
class ProductFacts:
    """Decoded response and track facts for one catalog operation.

    Optional track capabilities are resolved only when track facts are needed.
    """
    cfg: dict
    raw: str | None = None
    _data: object = field(default=_UNDECODED, init=False, repr=False, compare=False)
    _rows: list | None = field(default=None, init=False, repr=False, compare=False)
    _track_facts: dict[int, TrackFacts] = field(default_factory=dict, init=False, repr=False, compare=False)

    def bind(self, raw):
        """Bind the response being read; a replacement response invalidates its facts."""
        if self.raw != raw:
            self.raw = raw
            self._data = _UNDECODED
            self._rows = None
            self._track_facts.clear()
        return self

    def bind_native(self, raw, data, decoder='json.decode'):
        """Reuse a native decode only when it implements the configured decoder."""
        self.bind(raw)
        if (self._data is _UNDECODED and self.cfg.get('handlers', {}).get('decode', 'json.decode') == decoder
                and not (decoder == 'json.decode' and raw.startswith('\ufeff'))):
            self._data = data
        return self

    @classmethod
    def for_response(cls, cfg, raw, existing=None):
        if existing is not None and existing.cfg is cfg and existing.raw == raw:
            return existing
        return cls(cfg, raw)

    @property
    def data(self):
        if self._data is _UNDECODED:
            self._data = decode(self.cfg, self.raw)
        return self._data

    @property
    def rows(self):
        if self._rows is None:
            self._rows = track_roots(self.cfg, self.data)
        return self._rows

    def validate_roots(self):
        album_root(self.cfg, self.data)
        return self.rows

    def tracks(self):
        mapping = TrackMapping(self.cfg['matching']['remoteTrack'])
        for index, row in enumerate(self.rows):
            if isinstance(row, dict):
                if index not in self._track_facts:
                    self._track_facts[index] = mapping.facts(row)
                yield row, self._track_facts[index]

    def field(self, row, field, protected=(), *, resource_obj=None):
        return extract(self.cfg, 'track', field, track_attrs(self.cfg, row), protected,
                       resource_obj=resource_obj)


def field_isrc(status):
    """Only a validated, single mapped value is usable as ISRC evidence."""
    values = status.value if status is not None and status.status is FieldStatus.AVAILABLE else None
    return isrc_value(values[0]) if isinstance(values, list) and len(values) == 1 else ''


def local_row(row, cfg, catalogs):
    tags = row_tag_fields(row)
    def unique(key):
        values = set(tags.get(key, [])) - {''}
        return next(iter(values)) if len(values) == 1 else ''
    spec=cfg['matching']; pid=''
    if 'localIdentityHandler' in spec:
        pid=resolve_handler(spec['localIdentityHandler'])(unique,tags,row,catalogs)
    elif 'localProductTag' in spec and unique(spec['localProductTag']) in catalogs and (not spec.get('localSources') or text(row['source']) in spec['localSources']):
        pid=unique(spec['localTrackTag'])
    return dict(id=row['id'], provider_id=pid, title=row['title'], disc=row['disc'] or 1, track=row['track'],
                duration=row['duration'], isrc=text(next(iter(original_isrc(tags)), '') or unique('isrc') or unique('tsrc')))


def disc_positions(rows):
    """Map complete disc-local or release-wide numbering to disc-local positions."""
    discs = sorted({r['disc'] for r in rows})
    if not discs or discs != list(range(1, len(discs)+1)):
        return {}
    positions = {}
    offset = 0
    for disc in discs:
        numbers = sorted(r['track'] or 0 for r in rows if r['disc'] == disc)
        within = list(range(1, len(numbers)+1))
        if numbers != within and numbers != [offset+n for n in within]:
            return {}
        positions.update({(disc, n): (disc, i) for n, i in zip(numbers, within)})
        offset += len(numbers)
    return positions


def same_name(a, b):
    return bool(text(a) and text(a) == text(b))


DURATION_TOLERANCE_SECONDS = 3


def duration_compatible(a, b):
    """Known durations in seconds may differ by at most three seconds."""
    return not (a and b and abs(a-b) > DURATION_TOLERANCE_SECONDS)


def audio_compatible(local, remote, *, fields=('bits', 'rate', 'channels'), required=(), number=positive):
    """Compare known like-for-like numeric audio facts; callers choose required evidence."""
    for key in fields:
        a, b = number(local.get(key)), number(remote.get(key))
        if a and b and a != b:
            return False
        if key in required and not (a and b):
            return False
    return True


def audio_differences(local, remote, *, fields=('bits', 'rate', 'channels'), number=positive):
    """Only report unequal known values, not missing evidence."""
    return [dict(field=key, original=number(local[key]), linked=number(remote[key]))
            for key in fields if not audio_compatible(local, remote, fields=(key,), number=number)]


def product_upc(value):
    # Preserve the provider's representation, including leading zeros.
    if isinstance(value, (str, int)) and not isinstance(value, bool):
        value = str(value).strip()
        if value.isascii() and value.isdigit():
            return value
    return None


def cached_product_facts(metadata, cfg, ref, raw, context):
    """Read the product summary from the same native response contract used for lookup.

    Apple localized album-only responses are valid snapshots. mora keys are
    irreversible URL digests; its native catalog evidence comes from the response.
    """
    from .identifiers import product_ref
    provider = cfg['id']
    identity = cfg['identity']
    handler = cfg.get('handlers', {}).get('metadata')
    if identity.get('cacheHandler'):
        if identity['cacheHandler'] != 'mora.cache' or not re.fullmatch(r'[0-9a-f]{32}', ref):
            raise ValueError('商品标识无法核验')
    elif product_ref(provider, ref, metadata.registry) != ref:
        raise ValueError('商品标识无法核验')
    payload = raw.decode('utf-8')
    data = decode(cfg, payload)
    album = album_root(cfg, data)
    catalogs = set()
    if handler == 'apple.metadata':
        from .apple import album_url
        from .identifiers import apple_album_id
        if len(data['data']) != 1 or apple_album_id(album_url(data['data'][0])) != ref:
            raise ValueError('商品标识不一致')
        title, artist = album.get('name'), album.get('artistName')
    elif handler == 'qobuz.metadata':
        from ..qobuz_provider.product import display_title, name
        from ..qobuz_provider.catalog_cache import CatalogCache
        CatalogCache.validate(ref, raw, json.loads(context))
        title, artist = display_title(album), name(album, 'artist')
    elif handler == 'mora.metadata':
        from .mora import native_catalogs
        if not isinstance(album.get('trackList'), list):
            raise ValueError('商品曲目无法核验')
        catalogs = native_catalogs(album)
        for track in album['trackList']:
            if isinstance(track, dict) and track.get('distPartNo'):
                catalogs.add(str(track['distPartNo']))
        title, artist = album.get('title'), album.get('artistName')
    elif handler == 'ototoy.metadata':
        from .ototoy import candidate
        result = candidate(metadata, cfg, ref, {}, raw=payload)
        title, artist = result.get('title'), result.get('artist')
    elif not handler and 'api' in cfg:
        from .metadata import HttpJsonProvider
        result = HttpJsonProvider(cfg).candidate(ref, raw=payload)
        title, artist = result.get('title'), result.get('artist')
    else:
        raise ValueError('来源商品身份无法核验')
    return (title if isinstance(title, str) else '', artist if isinstance(artist, str) else '', catalogs)


def cached_product_summary(metadata, provider, link):
    """Return available facts for a saved association without online lookup."""
    from .. import cache_repository
    from .identifiers import cache_identity
    try:
        identity = cache_identity(provider, link, metadata.registry)
    except (ValueError, TypeError, KeyError):
        return {}
    with metadata.cache.db() as c:
        for snapshot in cache_repository.product_snapshots(c, *identity):
            try:
                title, artist, _ = cached_product_facts(metadata, metadata.registry.get(provider), identity[1], snapshot['raw'], snapshot['context'])
            except (ValueError, TypeError, KeyError, AttributeError, IndexError, OSError, OverflowError):
                continue  # A damaged snapshot must not hide another usable one.
            if title or artist:
                return dict(title=title, artist=artist)
    return {}
