"""Read-only source detection. Platform adapters precede folder-name fallback."""
import re
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Callable, Mapping, Sequence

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


@dataclass(frozen=True)
class SourceAdapter:
    name: str
    matches: Callable[[Fields], bool]


# Order follows the original collection rules supplied by the owner.
ADAPTERS = (
    SourceAdapter('mora', lambda f: first(f, MORA_MARKER) == '10006001'),
    SourceAdapter('OTOTOY', lambda f: first(f, 'comment').startswith('Brought to you by OTOTOY.JP')),
    SourceAdapter('Qobuz', lambda f: first(f, 'description').startswith('Interprètes')),
)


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
