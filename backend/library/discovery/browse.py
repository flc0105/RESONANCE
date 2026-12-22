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
    path: str
    roles: tuple = ()
    format: str = ''
    selectable: bool = True

    def public(self):
        return dict(id=self.id, label=self.label, icon=self.icon, path=self.path, selectable=self.selectable,
                    unit='albums' if self.path.startswith('album.') else 'tracks',
                    **({'roles': list(self.roles)} if self.roles else {}))


_ROLE_PREFIX = 'credits:'
_MONTH_FORMATS = {'album.added_at': 'month_ms', 'album.first_added_at': 'month_ms',
                  'track.added_at': 'month_ms', 'track.file.modified_at': 'month_ns'}


def valid_text(value, maximum):
    return isinstance(value, str) and 0 < len(value) <= maximum and value.strip() == value and bool(value)


def read_contract(data):
    if (not isinstance(data, dict) or set(data) != {'fields', 'defaultFields', 'creditRoles'}
            or not isinstance(data['fields'], list)):
        raise ValueError('Invalid browse contract')
    fields = {}
    for item in data['fields']:
        if (not isinstance(item, dict) or set(item) - {'id','label','icon','path','roles','format','selectable'}
                or ('selectable' in item and not isinstance(item['selectable'], bool))
                or any(not valid_text(item.get(k),256) for k in ('id','label','icon','path'))
                or item['id'] in fields or item['id'].startswith(_ROLE_PREFIX)):
            raise ValueError('Invalid browse declaration')
        path = item['path']
        roles = item.get('roles', [])
        if path == 'track.saved.credits':
            if (not isinstance(roles, list) or not 1 <= len(roles) <= 256
                    or any(not valid_text(r,256) for r in roles) or len(set(roles)) != len(roles)):
                raise ValueError('Invalid browse roles')
        elif 'roles' in item or not (path in RULES or path in ALBUM_FACTS or path in TRACK_FACTS
                or credit_role(path) or re.fullmatch(r'(album|track)\.saved\.[a-z][a-z0-9_]*', path)
                or path.startswith('track.tag.') and path[10:]):
            raise ValueError(f'Unknown browse path {path}')
        if 'format' in item and (path not in _MONTH_FORMATS or item['format'] != _MONTH_FORMATS[path]):
            raise ValueError(f'Invalid browse format for {path}')
        fields[item['id']] = Dimension(**{**item, 'roles': tuple(roles)})
    defaults = data['defaultFields']
    if (not isinstance(defaults, list) or not defaults
            or any(not isinstance(k, str) or k not in fields or not fields[k].selectable for k in defaults)
            or len(set(defaults)) != len(defaults)):
        raise ValueError('Invalid default browse fields')
    policy = data['creditRoles']
    if (not isinstance(policy, dict) or set(policy) != {'icon', 'selectable'}
            or not valid_text(policy['icon'], 256) or not isinstance(policy['selectable'], bool)):
        raise ValueError('Invalid browse credit roles')
    return fields, defaults, policy


_FIELDS, _DEFAULTS, _CREDIT_ROLES = read_contract(json.loads(
    (Path(__file__).resolve().parents[3] / 'contracts/browse.json').read_text(encoding='utf-8')))


def role_dimension(role, configured):
    return Dimension(_ROLE_PREFIX + role, role, _CREDIT_ROLES['icon'], 'track.saved.credits', roles=(role,),
                     selectable=_CREDIT_ROLES['selectable'] and role not in configured)


def dimension(key):
    if isinstance(key, str):
        if key in _FIELDS:
            return _FIELDS[key]
        if key.startswith(_ROLE_PREFIX) and valid_text(key[len(_ROLE_PREFIX):], 256):
            return role_dimension(key[len(_ROLE_PREFIX):], _credit_targets())
    raise ValueError('Invalid browse field')


def available(dimension):
    path = dimension.path
    if credit_role(path):
        return 'track.saved.credits' in SAVED
    return '.saved.' not in path or path in SAVED


def navigation_targets():
    """Only fixed, unformatted dimensions can link directly to raw field values."""
    targets = {}
    for field in _FIELDS.values():
        if not field.roles and not field.format and available(field):
            targets.setdefault(field.path, field.id)
    return targets


def _credit_targets():
    """A configured role uses its first matching category in both navigation and settings."""
    roles = {}
    for field in _FIELDS.values():
        if not available(field):
            continue
        for role in field.roles:
            roles.setdefault(role, field.id)
        # Effective fields can already cover a credit role through their input chain.
        for path in RULES.get(field.path, (field.path,)):
            if role := credit_role(path):
                roles.setdefault(role, field.id)
    return roles


def credit_navigation():
    if 'track.saved.credits' not in SAVED:
        return None
    return dict(prefix=_ROLE_PREFIX, roles=_credit_targets())


def catalog(roles):
    configured = _credit_targets()
    fields = [*_FIELDS.values(), *(role_dimension(role, configured) for role in roles if valid_text(role, 256))]
    fields = [f for f in fields if available(f)]
    ids = {f.id for f in fields}
    return {'fields': [f.public() for f in fields], 'defaults': [key for key in _DEFAULTS if key in ids]}
