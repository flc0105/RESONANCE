"""Shared catalog product previews, track facts and evidence comparisons."""
from dataclasses import dataclass
from typing import TypedDict
from ...track_meta import name_key, isrc_value
from .mapping import decode, track_roots, resolve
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


def product_preview(facts, rows, mapping, *, url, catalogs, raw, filename, raw_format='json', declared_count=None):
    """Project native product facts and the returned track list to the common detail contract.

    A provider may declare a release count that differs from the returned songs.
    Preserve the raw response and all native catalog identifiers for matching.
    """
    return dict(facts, url=url, catalogs=list(catalogs),
                tracks=len(rows) if declared_count is None else declared_count,
                trackTitles=mapping.titles(rows), raw=raw, filename=filename, format=raw_format)


def product_track_rows(cfg, result):
    return track_roots(cfg, decode(cfg, result['raw']))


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


def product_upc(value):
    # Preserve the provider's representation, including leading zeros.
    if isinstance(value, (str, int)) and not isinstance(value, bool):
        value = str(value).strip()
        if value.isascii() and value.isdigit():
            return value
    return None
