"""Canonical ownership contract for track and album data."""
import json
import re
from pathlib import Path

_IDENTIFIER = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$')
_SCOPES = ('track', 'album')


def _unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('Duplicate library data contract key')
    return result


def _identifier(value):
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise ValueError(f'Invalid SQL identifier in library data contract: {value!r}')
    return value


def _validate_source(source, scope):
    if not isinstance(source, dict) or not isinstance(source.get('id'), str) or not source['id']:
        raise ValueError(f'Invalid {scope} personal data source')
    storage = source.get('storage')
    if not isinstance(storage, dict):
        raise ValueError(f'Missing storage definition for {scope}.{source["id"]}')
    _identifier(storage.get('table'))
    _identifier(storage.get('key'))
    presence = storage.get('presence')
    if presence == 'row':
        if 'fields' in storage:
            raise ValueError(f'Row presence cannot declare JSON fields: {scope}.{source["id"]}')
    elif presence == 'json_content':
        fields = storage.get('fields')
        if not isinstance(fields, list) or not fields:
            raise ValueError(f'JSON content source requires fields: {scope}.{source["id"]}')
        for field in fields:
            _identifier(field)
    else:
        raise ValueError(f'Invalid presence rule: {scope}.{source["id"]}')
    for field in source.get('fields', []):
        _identifier(field)
    for related in source.get('related_storage', []):
        if (not isinstance(related, dict) or related.get('delete') != 'cascade'
                or related.get('transfer') != 'follows_parent'):
            raise ValueError(f'Invalid related storage: {scope}.{source["id"]}')
        _identifier(related.get('table'))
        _identifier(related.get('key'))
        _identifier(related.get('parent_key'))
        for field in related.get('fields', []):
            _identifier(field)
    if source.get('cleanup') not in ('rows', 'track_metadata', 'album_identity'):
        raise ValueError(f'Invalid cleanup action: {scope}.{source["id"]}')
    if not isinstance(source.get('transfer'), str) or not source['transfer']:
        raise ValueError(f'Missing transfer action: {scope}.{source["id"]}')


def read_contract(path):
    data = json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=_unique_object)
    expected_keys = {'track', 'album', 'independent_personal_data', 'externally_managed_data'}
    if not isinstance(data, dict) or set(data) != expected_keys:
        raise ValueError('Invalid library data ownership contract')
    for scope in _SCOPES:
        entity = data[scope]
        expected = {'personal_data', 'information'} | ({'orphan_cleanup'} if scope == 'album' else set())
        if not isinstance(entity, dict) or set(entity) != expected:
            raise ValueError(f'Invalid {scope} data contract')
        if scope == 'album' and (not isinstance(entity['orphan_cleanup'], list)
                                 or any(not isinstance(item, str) for item in entity['orphan_cleanup'])
                                 or len(set(entity['orphan_cleanup'])) != len(entity['orphan_cleanup'])):
            raise ValueError('Invalid album orphan cleanup contract')
        personal = entity['personal_data']
        information = entity['information']
        if not isinstance(personal, list) or not isinstance(information, list):
            raise ValueError(f'Invalid {scope} data contract lists')
        ids = set()
        for source in personal:
            _validate_source(source, scope)
            if source['id'] in ids:
                raise ValueError(f'Duplicate {scope} personal data id: {source["id"]}')
            ids.add(source['id'])
            fields_contract = source.get('fields_contract')
            if fields_contract:
                contract_path, separator, contract_scope = fields_contract.partition('#')
                if not separator or contract_scope != scope or not contract_path.endswith('.json'):
                    raise ValueError(f'Invalid metadata field contract reference: {fields_contract}')
                referenced = path.resolve().parent.parent / contract_path
                if not referenced.is_file() or contract_scope not in json.loads(referenced.read_text(encoding='utf-8')):
                    raise ValueError(f'Missing metadata field contract reference: {fields_contract}')
        info_ids = set()
        for item in information:
            if not isinstance(item, dict) or not isinstance(item.get('id'), str) or not item['id']:
                raise ValueError(f'Invalid {scope} information entry')
            if item['id'] in info_ids:
                raise ValueError(f'Duplicate {scope} information id: {item["id"]}')
            info_ids.add(item['id'])
            if 'table' in item:
                _identifier(item['table'])
                for field in item.get('fields', []):
                    _identifier(field)
            elif 'tables' in item:
                if not isinstance(item['tables'], list) or not item['tables']:
                    raise ValueError(f'Invalid information tables: {scope}.{item["id"]}')
                for table in item['tables']:
                    _identifier(table)
            elif isinstance(item.get('source'), str) and item['source']:
                pass
            else:
                raise ValueError(f'Information entry needs a table or source: {scope}.{item["id"]}')
    if not isinstance(data['independent_personal_data'], list) or not isinstance(data['externally_managed_data'], list):
        raise ValueError('Invalid independent or externally managed data contract')
    independent_ids = set()
    for item in data['independent_personal_data']:
        if not isinstance(item.get('id'), str) or item['id'] in independent_ids:
            raise ValueError('Invalid independent personal data id')
        independent_ids.add(item['id'])
        _identifier(item['table'])
        _identifier(item['key'])
        for field in item.get('fields', []):
            _identifier(field)
    external_all_ids = set()
    for item in data['externally_managed_data']:
        if not isinstance(item.get('id'), str) or item['id'] in external_all_ids:
            raise ValueError('Invalid external data id')
        external_all_ids.add(item['id'])
        if 'scope' in item and item['scope'] not in ('album', 'global'):
            raise ValueError(f'Invalid external data scope: {item["id"]}')
        if 'storage' in item:
            storage = item['storage']
            if not isinstance(storage, dict):
                raise ValueError(f'Invalid external data storage: {item.get("id")}')
            _identifier(storage.get('table'))
            _identifier(storage.get('key'))
            if storage.get('presence') != 'json_content' or not storage.get('fields'):
                raise ValueError(f'Invalid external data presence: {item.get("id")}')
            for field in storage['fields']:
                _identifier(field)
        elif 'table' in item:
            _identifier(item['table'])
        else:
            raise ValueError(f'External data needs a storage reference: {item.get("id")}')
    album_external = [item for item in data['externally_managed_data'] if item.get('scope') == 'album']
    external_ids = {item['id'] for item in album_external}
    personal_ids = {source['id'] for source in data['album']['personal_data']}
    if any(item not in external_ids | personal_ids for item in data['album']['orphan_cleanup']):
        raise ValueError('Unknown album orphan cleanup source')
    album_transfer_actions = {source['transfer'] for source in data['album']['personal_data']}
    for item in album_external:
        if item.get('transfer') not in album_transfer_actions:
            raise ValueError(f'External album transfer is not owned by an album action: {item["id"]}')
        if item.get('cleanup') == 'remove_with_album_identity' and item['id'] not in data['album']['orphan_cleanup']:
            raise ValueError(f'External album cleanup is missing from orphan lifecycle: {item["id"]}')
    return data


CONTRACT = read_contract(Path(__file__).resolve().parents[2] / 'contracts/library_data.json')


def personal_sources(scope):
    if scope not in _SCOPES:
        raise ValueError(f'Unknown data scope: {scope}')
    return tuple(CONTRACT[scope]['personal_data'])


def information_sources(scope):
    if scope not in _SCOPES:
        raise ValueError(f'Unknown data scope: {scope}')
    return tuple(CONTRACT[scope]['information'])


def external_sources():
    return tuple(CONTRACT['externally_managed_data'])


def independent_sources():
    return tuple(CONTRACT['independent_personal_data'])


def storage_presence_sql(storage):
    if storage['presence'] == 'row':
        return ''
    table = storage['table']
    checks = [f'EXISTS(SELECT 1 FROM json_each({table}.{field}))' for field in storage['fields']]
    return ' WHERE (' + ' OR '.join(checks) + ')'


def _presence_sql(source):
    return storage_presence_sql(source['storage'])


def personal_ids_sql(scope):
    sources = personal_sources(scope)
    keys = {source['storage']['key'] for source in sources}
    if len(keys) != 1:
        raise ValueError(f'Inconsistent personal-data key for {scope}')
    selects = []
    for source in sources:
        storage = source['storage']
        table, key = storage['table'], storage['key']
        selects.append(f'SELECT {key} FROM {table}{_presence_sql(source)}')
    return ' UNION '.join(selects)


def has_personal_data(c, scope, entity_id):
    key = 'track_id' if scope == 'track' else 'album_id' if scope == 'album' else None
    if key is None:
        raise ValueError(f'Unknown data scope: {scope}')
    return c.execute(f'SELECT 1 FROM ({personal_ids_sql(scope)}) AS owned WHERE owned.{key}=? LIMIT 1',
                     (entity_id,)).fetchone() is not None


def orphan_cleanup_ids(c, scope):
    if scope != 'album':
        raise ValueError('Only album data has an orphan lifecycle')
    sources = {source['id']: source['storage'] for source in personal_sources('album')}
    sources.update({item['id']: item['storage'] for item in external_sources() if item.get('scope') == 'album'})
    ids = set()
    for source_id in CONTRACT['album']['orphan_cleanup']:
        storage = sources[source_id]
        table, key = storage['table'], storage['key']
        presence = storage_presence_sql(storage)
        sql = f'''SELECT {key} FROM {table}{presence}
            {'AND' if presence else 'WHERE'}
            NOT EXISTS(SELECT 1 FROM tracks WHERE tracks.album_id={table}.{key})'''
        ids.update(row[0] for row in c.execute(sql))
    return ids


def related_storage(source):
    return tuple(source.get('related_storage', ()))


def cleanup_action(source):
    return source['cleanup']


def transfer_action(source):
    return source['transfer']
