"""Shared contract for standard lyric source selection."""

LYRIC_SOURCE_IDS = ('sidecar_lrc', 'directory_lrc', 'tag', 'metadata')
DEFAULT_LYRIC_PRIORITY = list(LYRIC_SOURCE_IDS)


def normalize_lyric_priority(value):
    if (not isinstance(value, list)
            or len(value) != len(LYRIC_SOURCE_IDS)
            or set(value) != set(LYRIC_SOURCE_IDS)):
        raise ValueError('Lyrics priority must contain sidecar_lrc, directory_lrc, tag and metadata exactly once')
    return list(value)
