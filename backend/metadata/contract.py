"""Standard metadata domain values shared with the browser."""
import json
from enum import Enum
from pathlib import Path

_CONTRACT = json.loads((Path(__file__).resolve().parents[2] / 'contracts/metadata.json').read_text(encoding='utf-8'))

class ReleaseType(str, Enum):
    SINGLE = _CONTRACT['releaseTypes']['SINGLE']
    EP = _CONTRACT['releaseTypes']['EP']
    ALBUM = _CONTRACT['releaseTypes']['ALBUM']
    COMPILATION = _CONTRACT['releaseTypes']['COMPILATION']

ALBUM_FIELDS = frozenset(_CONTRACT['albumFields'])
TRACK_ACTIONS = _CONTRACT['trackFields']
TRACK_FIELDS = frozenset(TRACK_ACTIONS)
TAG_SOURCE = 'tag'
TAG_FIELDS = {'album': ('genre',),
              'track': ('composer', 'lyricist', 'arranger', 'producer', 'genre', 'isrc')}
TAG_RECOMMENDATIONS = frozenset({'composer', 'isrc'})
