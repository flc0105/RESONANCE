"""The server-owned catalog of album and track metadata fields."""
import json
import re
from enum import Enum
from pathlib import Path

_NAME = re.compile(r'[a-z][a-z0-9_]*\Z')
_TYPES = {
    'album': {'long_text', 'text', 'genre', 'release_type', 'date'},
    'track': {'text', 'long_text', 'date', 'isrc', 'names', 'genre', 'credits'},
}


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'Duplicate metadata contract key: {key}')
        result[key] = value
    return result


def read_contract(path):
    data = json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=_unique_object)
    if not isinstance(data, dict) or set(data) != set(_TYPES):
        raise ValueError('Invalid metadata contract')
    actions = {'identifiers'}
    for scope, kinds in _TYPES.items():
        fields = data[scope]
        if not isinstance(fields, dict):
            raise ValueError(f'Invalid metadata scope {scope}')
        for key, field in fields.items():
            if not _NAME.fullmatch(key) or not isinstance(field, dict):
                raise ValueError(f'Invalid metadata field {scope}.{key}')
            action = field.get('action', key)
            label = field.get('label')
            kind = field.get('type')
            tag_fields = field.get('tagFields', [])
            if (set(field) - {'type', 'label', 'action', 'tagFields'}
                    or not isinstance(kind, str) or kind not in kinds
                    or not isinstance(action, str) or not _NAME.fullmatch(action) or action in actions
                    or not isinstance(label, str) or not label.strip()
                    or not isinstance(tag_fields, list)
                    or any(not isinstance(tag, str) or not tag.strip() for tag in tag_fields)
                    or len({tag.casefold() for tag in tag_fields}) != len(tag_fields)):
                raise ValueError(f'Invalid metadata field {scope}.{key}')
            actions.add(action)
    return data


_CONTRACT = read_contract(Path(__file__).resolve().parents[2] / 'contracts/metadata.json')


class ReleaseType(str, Enum):
    SINGLE = 'Single'
    EP = 'EP'
    ALBUM = 'Album'
    COMPILATION = 'Compilation'


def keys(scope):
    return tuple(_CONTRACT[scope])


def field(scope, key):
    return _CONTRACT[scope].get(key)


def field_type(scope, key):
    return (field(scope, key) or {}).get('type')


def tag_fields(scope, key):
    return tuple((field(scope, key) or {}).get('tagFields', ()))


def catalog():
    def descriptors(scope):
        return [dict(key=key, label=spec['label'], type=spec['type'], action=spec.get('action', key),
                     **({'tagFields': list(spec['tagFields'])} if spec.get('tagFields') else {}))
                for key, spec in _CONTRACT[scope].items()]

    return {'releaseTypes': {kind.name: kind.value for kind in ReleaseType},
            'releaseTypeOptions': [kind.value for kind in ReleaseType],
            **{scope: descriptors(scope) for scope in _TYPES}}


ALBUM_FIELDS = frozenset(keys('album'))
TRACK_FIELDS = frozenset(keys('track'))
TRACK_ACTIONS = {key: spec.get('action', key) for key, spec in _CONTRACT['track'].items()}
TAG_SOURCE = 'tag'


def visible(scope, overlay):
    allowed = _CONTRACT[scope]
    return {part: {key: value for key, value in overlay[part].items() if key in allowed}
            for part in ('meta', 'sources')}

