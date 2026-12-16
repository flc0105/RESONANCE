"""Apple's localized credit resources; only their identity joins languages."""
from copy import deepcopy
from .results import CatalogError

def indexed(rows, kind):
    if not isinstance(rows, list):
        raise ValueError('无效 Apple Music 资源列表')
    result = {}
    for row in rows:
        if row['type'] != kind or not isinstance(row['id'], str) or not row['id'] or row['id'] in result:
            raise ValueError('Apple Music 资源身份异常')
        result[row['id']] = row
    return result


def relationship(row, key):
    rel = row['relationships'][key]
    if rel.get('next'):
        raise ValueError('Apple Music 制作人员资源未完整展开')
    return rel['data']


def people(song):
    rel = song.get('relationships', {}).get('credits', {})
    if rel.get('next'):
        raise ValueError('Apple Music 制作人员资源未完整展开')
    result = {}
    for gid, group in indexed(rel.get('data', []), 'role-categories').items():
        kind = group['attributes']['kind']
        for pid, person in indexed(relationship(group, 'credit-artists'), 'credit-artists').items():
            attrs = person['attributes']
            name, roles = attrs['name'], attrs['roleNames']
            if (not isinstance(name, str) or not name.strip() or not isinstance(roles, list) or not roles
                    or any(not isinstance(role, str) or not role.strip() for role in roles)):
                raise ValueError('Apple Music 制作人员信息不完整')
            result[(gid, kind, pid)] = (name, roles)
    return result


def localized_credits(japanese, english):
    ja, en = people(japanese), people(english)
    if ja.keys() != en.keys():
        raise ValueError('Apple Music 双语制作人员身份不一致')
    result = {}
    for identity, (_, roles) in en.items():
        name, localized_roles = ja[identity]
        if len(roles) != len(localized_roles):
            raise ValueError('Apple Music 双语制作人员职责不一致')
        for role in roles:
            names = result.setdefault(role, [])
            if name not in names:
                names.append(name)
    return result


def album_songs(aid, data):
    albums = indexed(data['data'], 'albums')
    if set(albums) != {aid}:
        raise ValueError('Apple Music 专辑身份不匹配')
    tracks = relationship(albums[aid], 'tracks')
    return indexed([t for t in tracks if t.get('type') == 'songs'], 'songs')


def project(aid, japanese, english):
    """Attach bilingual Credits to the English track view, preserving all native fields."""
    result = deepcopy(english)
    en = album_songs(aid, result)
    try:
        ja = album_songs(aid, japanese)
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        # A Credits join failure must not invalidate the native English Genre.
        for song in en.values():
            song['attributes']['credits_error'] = str(exc)
        return result
    for tid, song in en.items():
        attrs = song['attributes']
        try:
            attrs['credits'] = localized_credits(ja[tid], song)
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            attrs['credits_error'] = str(exc)
    return result


def value(attrs):
    if 'credits_error' in attrs:
        raise CatalogError('response_invalid', attrs['credits_error'])
    return attrs['credits']
