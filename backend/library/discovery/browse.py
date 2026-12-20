"""Browse saved metadata by configurable dimensions, independent of providers."""
from dataclasses import dataclass
import json
from pathlib import Path
import re
from backend.library.fields.contract import SAVED, RULES, ALBUM_FACTS, TRACK_FACTS, credit_role


@dataclass(frozen=True)
class Dimension:
    id: str
    label: str
    icon: str
    scope: str
    field: str = ''
    roles: tuple = ()
    field_path: str = ""
    format: str = ""

    @property
    def path(self):
        if self.field_path:
            return self.field_path
        if self.scope == 'credits':
            return 'track.saved.credits'
        if self.scope in _FACT_FIELDS:
            return _FACT_FIELDS[self.scope][self.field]
        return f'{self.scope}.saved.{self.field}'

    def public(self):
        return dict(id=self.id, label=self.label, icon=self.icon, scope=self.scope, path=self.path,
                    **({'roles': list(self.roles)} if self.scope == 'credits' else {'field': self.field}))


_ROLE_PREFIX = 'credits:'
_FACT_FIELDS = {'album_fact': {'release_year': 'album.effective.release_year'},
                'track_fact': {'audio_spec': 'track.audio.spec', 'source': 'track.source'}}


def valid_text(value, maximum):
    return isinstance(value, str) and 0 < len(value) <= maximum and value.strip() == value and bool(value)


def read_contract(data):
    fields = {}
    for item in data['fields']:
        if 'path' in item:
            path = item['path']
            roles = item.get('roles', [])
            if (set(item) - {'id','label','icon','path','roles','format'} or
                    any(not valid_text(item.get(k),256) for k in ('id','label','icon','path'))
                    or item['id'] in fields or item['id'].startswith(_ROLE_PREFIX)):
                raise ValueError('Invalid browse declaration')
            if path == 'track.saved.credits':
                if not isinstance(roles,list) or not roles or any(not valid_text(r,256) for r in roles):
                    raise ValueError('Specify credit roles')
                scope = 'credits'
            else:
                if 'roles' in item or not (path in RULES or path in ALBUM_FACTS or path in TRACK_FACTS
                        or credit_role(path) or re.fullmatch(r'(album|track)\.saved\.[a-z][a-z0-9_]*',path)
                        or path.startswith('track.tag.') and path[10:]):
                    raise ValueError(f'Unknown browse path {path}')
                scope = path.split('.')[0]
            fmt = item.get('format','')
            if fmt and fmt != {'album.added_at':'month_ms','album.first_added_at':'month_ms',
                                'track.added_at':'month_ms','track.file.modified_at':'month_ns'}.get(path):
                raise ValueError(f'Invalid browse format for {path}')
            fields[item['id']] = Dimension(item['id'],item['label'],item['icon'],scope,path.split('.')[-1],tuple(roles),path,fmt)
            continue
        scope = item['scope']
        keys = {'id', 'label', 'icon', 'scope', 'roles' if scope == 'credits' else 'field'}
        if set(item) != keys or any(not valid_text(item[k], 256) for k in ('id', 'label', 'icon')):
            raise ValueError('Invalid browse contract field')
        if item['id'] in fields or item['id'].startswith(_ROLE_PREFIX):
            raise ValueError('Duplicate or reserved browse field ID')
        if scope == 'credits':
            roles = item['roles']
            if not isinstance(roles, list) or not roles or len(roles) > 256 or any(not valid_text(r, 256) for r in roles) or len(set(roles)) != len(roles):
                raise ValueError('Invalid browse roles')
            dimension = Dimension(item['id'], item['label'], item['icon'], scope, roles=tuple(roles))
        else:
            key = item['field']
            if (not isinstance(key, str)
                    or (scope in ('album', 'track') and (not re.fullmatch(r'[a-z][a-z0-9_]*', key) or key == 'credits'))
                    or (scope not in ('album', 'track') and key not in _FACT_FIELDS.get(scope, ()))):
                raise ValueError('Invalid browse metadata field')
            dimension = Dimension(item['id'], item['label'], item['icon'], scope, field=item['field'])
        fields[dimension.id] = dimension
    defaults = data['defaultFields']
    if not isinstance(defaults, list) or not defaults or any(not isinstance(k, str) or k not in fields for k in defaults) or len(set(defaults)) != len(defaults):
        raise ValueError('Invalid default browse fields')
    if not valid_text(data['creditRoleIcon'], 256):
        raise ValueError('Invalid browse credit icon')
    return fields, defaults, data['creditRoleIcon']


_FIELDS, _DEFAULTS, _ROLE_ICON = read_contract(json.loads(
    (Path(__file__).resolve().parents[3] / 'contracts/browse.json').read_text(encoding='utf-8')))


def role_dimension(role):
    return Dimension(_ROLE_PREFIX + role, role, _ROLE_ICON, 'credits', roles=(role,))


def dimension(key):
    if isinstance(key, str):
        if key in _FIELDS:
            return _FIELDS[key]
        if key.startswith(_ROLE_PREFIX) and valid_text(key[len(_ROLE_PREFIX):], 256):
            return role_dimension(key[len(_ROLE_PREFIX):])
    raise ValueError('Invalid browse field')


def available(dimension):
    path = dimension.path
    if credit_role(path):
        return 'track.saved.credits' in SAVED
    return '.saved.' not in path or path in SAVED

def catalog(roles):
    fields = [*(_FIELDS.values()), *(role_dimension(role) for role in roles if valid_text(role, 256))]
    fields = [f for f in fields if available(f)]
    ids = {f.id for f in fields}
    return {'fields': [f.public() for f in fields], 'defaults': [key for key in _DEFAULTS if key in ids]}
