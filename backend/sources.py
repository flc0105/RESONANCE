"""Read-only source detection. Platform adapters precede folder-name fallback."""
import re
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Callable, Mapping, Sequence

Fields = Mapping[str, Sequence[str]]
# Increment when source rules change so old index rows are refreshed.
SOURCE_POLICY_VERSION = 2


def first(fields: Fields, key: str) -> str:
    values = fields.get(key.casefold(), ())
    return values[0] if values else ''


@dataclass(frozen=True)
class SourceAdapter:
    name: str
    matches: Callable[[Fields], bool]


# Order follows the original collection rules supplied by the owner.
ADAPTERS = (
    SourceAdapter('mora', lambda f: first(f, '45b1d925-1448-5784-b4da-b89901050a13') == '10006001'),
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
