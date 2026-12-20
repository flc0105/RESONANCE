"""Shared ownership queries, snapshots and cleanup for track/album data."""
from backend.library import data_contract
from backend.metadata import lifecycle as metadata


def personal_track_ids_sql():
    return data_contract.personal_ids_sql('track')


def personal_album_ids_sql():
    return data_contract.personal_ids_sql('album')


def unavailable_personal_ids_sql():
    track_ids = personal_track_ids_sql()
    album_ids = personal_album_ids_sql()
    return f'''SELECT t.id FROM tracks t WHERE t.available=0
        AND (t.id IN ({track_ids})
        OR (t.album_id IN ({album_ids})
            AND NOT EXISTS(SELECT 1 FROM tracks a WHERE a.album_id=t.album_id AND a.available=1)))'''


def album_personal_ids(c, ids=None):
    sql = personal_album_ids_sql()
    if ids is None:
        return {row[0] for row in c.execute(sql)}
    wanted = list(dict.fromkeys(ids))
    result = set()
    for start in range(0, len(wanted), 500):
        batch = wanted[start:start + 500]
        placeholders = ','.join('?' for _ in batch)
        result.update(row[0] for row in c.execute(
            f'SELECT album_id FROM ({sql}) AS owned WHERE album_id IN ({placeholders})', batch))
    return result


def album_has_personal_data(c, album_id):
    return data_contract.has_personal_data(c, 'album', album_id)


def orphan_album_ids(c):
    return data_contract.orphan_cleanup_ids(c, 'album')


def _snapshot_source(c, source, ids):
    storage = source['storage']
    table, key = storage['table'], storage['key']
    columns = '*' if storage['presence'] == 'row' else ','.join([key, *storage['fields']])
    placeholders = ','.join('?' for _ in ids)
    presence = data_contract.storage_presence_sql(storage)
    sql = f'SELECT {columns} FROM {table} WHERE {key} IN ({placeholders})'
    if presence:
        sql += ' AND ' + presence.removeprefix(' WHERE ')
    rows = [tuple(row) for row in c.execute(sql, ids)]
    return sorted(rows, key=lambda row: tuple(str(value) for value in row))


def track_data_snapshot(c, ids):
    ids = list(dict.fromkeys(ids))
    result = []
    for start in range(0, len(ids), 500):
        batch = ids[start:start + 500]
        placeholders = ','.join('?' for _ in batch)
        for source in data_contract.personal_sources('track'):
            storage = source['storage']
            table, key = storage['table'], storage['key']
            result.append((source['id'], _snapshot_source(c, source, batch)))
            for related in data_contract.related_storage(source):
                related_table = related['table']
                related_key = related['key']
                parent_key = related['parent_key']
                rows = [tuple(row) for row in c.execute(
                    f'''SELECT child.* FROM {related_table} child
                        JOIN {table} parent ON parent.{parent_key}=child.{related_key}
                        WHERE parent.{key} IN ({placeholders})''', batch)]
                result.append((f'{source["id"]}:{related_table}',
                               sorted(rows, key=lambda row: tuple(str(value) for value in row))))
    return result


def _album_snapshot(c, ids, *, include_external=False):
    ids = list(dict.fromkeys(ids))
    sources = list(data_contract.personal_sources('album'))
    if include_external:
        sources.extend(source for source in data_contract.external_sources()
                       if source.get('scope') == 'album')
    result = []
    for start in range(0, len(ids), 500):
        batch = ids[start:start + 500]
        result.extend((source['id'], _snapshot_source(c, source, batch)) for source in sources)
    return result


def album_personal_snapshot(c, ids):
    return _album_snapshot(c, ids)


def album_transfer_snapshot(c, ids):
    return _album_snapshot(c, ids, include_external=True)


def remove_track_data(c, ids):
    ids = list(dict.fromkeys(ids))
    if not ids:
        return
    sources = data_contract.personal_sources('track')
    metadata_sources = [source for source in sources
                        if data_contract.cleanup_action(source) == 'track_metadata']
    for source in metadata_sources:
        metadata.remove_tracks(c, ids)
    for source in sources:
        action = data_contract.cleanup_action(source)
        if action == 'track_metadata':
            continue
        storage = source['storage']
        table, key = storage['table'], storage['key']
        if action == 'rows':
            for track_id in ids:
                c.execute(f'DELETE FROM {table} WHERE {key}=?', (track_id,))
        else:
            raise RuntimeError(f'Unsupported track cleanup action: {action}')


def remove_album_data(c, ids):
    ids = list(dict.fromkeys(ids))
    if not ids:
        return
    for source in data_contract.personal_sources('album'):
        action = data_contract.cleanup_action(source)
        storage = source['storage']
        table, key = storage['table'], storage['key']
        if action == 'album_identity':
            metadata.remove_albums(c, ids)
        elif action == 'rows':
            for album_id in ids:
                c.execute(f'DELETE FROM {table} WHERE {key}=?', (album_id,))
        else:
            raise RuntimeError(f'Unsupported album cleanup action: {action}')
