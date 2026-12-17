"""Browse saved metadata by configurable dimensions, independent of providers."""
from dataclasses import dataclass
import json
from pathlib import Path
from backend.metadata.contract import ALBUM_FIELDS, TRACK_FIELDS


@dataclass(frozen=True)
class Dimension:
    id: str
    label: str
    icon: str
    scope: str
    field: str = ''
    roles: tuple = ()

    def public(self):
        return dict(id=self.id, label=self.label, icon=self.icon, scope=self.scope,
                    **({'roles': list(self.roles)} if self.scope == 'credits' else {'field': self.field}))


_ROLE_PREFIX = 'credits:'
_FACT_FIELDS = {'album_fact': frozenset({'release_year'}),
                'track_fact': frozenset({'audio_spec', 'source'})}


def valid_text(value, maximum):
    return isinstance(value, str) and 0 < len(value) <= maximum and value.strip() == value and bool(value)


def read_contract(data):
    fields = {}
    for item in data['fields']:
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
            allowed = {'album': ALBUM_FIELDS, 'track': TRACK_FIELDS - {'credits'}, **_FACT_FIELDS}.get(scope, ())
            if not isinstance(item['field'], str) or item['field'] not in allowed:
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


def catalog(roles):
    fields = [*(_FIELDS.values()), *(role_dimension(role) for role in roles if valid_text(role, 256))]
    return {'fields': [f.public() for f in fields], 'defaults': _DEFAULTS}
