"""Read-only source detection and native platform identities."""
import re
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Callable, Mapping, Sequence
from urllib.parse import urlsplit

Fields = Mapping[str, Sequence[str]]
# Increment when source rules change so old index rows are refreshed.
SOURCE_POLICY_VERSION = 2

# Shared mora Vorbis identifiers used by source detection and metadata tools.
MORA_MARKER = '45b1d925-1448-5784-b4da-b89901050a13'
MORA_TRACK = 'be242671-3d48-5ac8-b762-7d2db4f584b8'
MORA_PRODUCT = '8e90f26b-372a-5c8c-bb05-1ec0f36ee60c'
MORA_ISRC = '93a74bea-ce97-5571-a56a-c5084dba9873'


def first(fields: Fields, key: str) -> str:
    values = fields.get(key.casefold(), ())
    return values[0] if values else ''




def detect_source(fields: Fields, relative_path: str) -> str:
    """Return the platform adapter name or original directory label, if any.

    Input fields are the scanner's case-insensitive, read-only index projection.
    No custom SOURCE fields, generic substring checks, or tag writes.
    """
    for adapter in ADAPTERS:
        if adapter.matches(fields):
            return adapter.name
    # Closest containing directory is most specific; never inspect track filename.
    for part in reversed(PurePosixPath(relative_path).parts[:-1]):
        # The first bracket label is the source; retain its original spelling.
        match = re.search(r'\[([^\[\]]+)\]', part)
        if match:
            return match[1]
    return ''


def mora_track_identity(material):
    """Native mora track materialNo; distPartNo can change or be shared across formats."""
    return str(material) if re.fullmatch(r'[0-9]+', str(material)) else ''


def mora_local_track_id(tags: Fields) -> str:
    def unique(key):
        values = set(tags.get(key, ()))
        return next(iter(values)) if len(values) == 1 else ''
    if unique(MORA_MARKER) != '10006001':
        return ''
    return mora_track_identity(unique(MORA_TRACK))


def qobuz_link_target(value: str) -> str | None:
    """Extract the album identity segment from a native Qobuz link."""
    u = urlsplit(value)
    if (u.scheme != 'https' or u.netloc not in ('play.qobuz.com','open.qobuz.com','www.qobuz.com','qobuz.com')
            or '/album/' not in u.path):
        return None
    return u.path.rstrip('/').rsplit('/', 1)[-1]


def qobuz_native_id(value) -> str:
    return value if isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_-]{1,80}', value) else ''


def qobuz_tag_id(fields: Fields) -> str | None:
    comments=set()
    for value in fields.get('comment', []):
        if isinstance(value,str) and value.startswith('https://'):
            try:
                if identity := qobuz_native_id(qobuz_link_target(value.strip())):
                    comments.add(identity)
            except ValueError: pass
    albumids=set(fields.get('albumid', [])) - {''}
    return next(iter(comments)) if len(comments)==1 and (not albumids or comments==albumids) else None

@dataclass(frozen=True)
class SourceAdapter:
    name: str
    matches: Callable[[Fields], bool]
    release_tags: tuple[tuple[str, str], ...] = ()
    release_links: tuple[tuple[str, Callable[[Fields], str | None]], ...] = ()


# Order follows the original collection rules supplied by the owner.
# Identity labels retain the existing catalog context contract. Collection does
# not depend on source detection: raw evidence may exist without a source marker.
ADAPTERS = (
    SourceAdapter('mora', lambda f: first(f, MORA_MARKER) == '10006001',
                  release_tags=(('catalogs', MORA_PRODUCT), ('trackIds', MORA_TRACK))),
    SourceAdapter('OTOTOY', lambda f: first(f, 'comment').startswith('Brought to you by OTOTOY.JP')),
    SourceAdapter('Qobuz', lambda f: first(f, 'description').startswith('Interprètes'),
                  release_links=(('qobuzId', qobuz_tag_id),)),
)


def release_identities(fields: Fields, *, first_tag_only=False):
    """Per-track native evidence, grouped into union tags and unanimous links."""
    tags, links = {}, {}
    for adapter in ADAPTERS:
        for name, key in adapter.release_tags:
            values = fields.get(key, ())
            tags[name] = {v for v in (values[:1] if first_tag_only else values) if v}
        for name, read in adapter.release_links:
            links[name] = read(fields)
    return tags, links
