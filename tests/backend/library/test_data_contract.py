"""The library data ownership contract drives classification and lifecycle operations."""
import json
import tempfile
import unittest
from pathlib import Path

from backend.collections import reference_repository as references
from backend.collections.references import transfer_album_data, transfer_track_data
from backend.collections.favorites import repository as favorites
from backend.collections.listening import repository as listening_repo
from backend.collections.listening.contract import counted_event_sql, qualified_history_event_sql
from backend.library.data_contract import (
    CONTRACT, information_sources, independent_sources, personal_ids_sql,
    orphan_cleanup_ids,
)
from backend.library.service import Library
from backend.metadata import album as album_meta
from backend.metadata import repository as metadata_repo


class LibraryDataContractTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.lib = Library(self.base / 'data', self.base / 'config.json')
        with self.lib.database.connect() as c:
            c.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES('root','root',?,1,0)",
                      (str(self.base / 'music'),))

    @staticmethod
    def add_track(c, track_id, album_id='album', available=0):
        c.execute('''INSERT INTO tracks(id,library_id,rel,title,album,artist,albumartist,album_id,available)
                     VALUES(?,?,?,?,?,?,?,?,?)''',
                  (track_id, 'root', track_id + '.flac', track_id, album_id, 'Artist', 'Artist', album_id, available))

    def test_contract_inventory_matches_database_schema(self):
        with self.lib.database.connect() as c:
            for scope in ('track', 'album'):
                for source in CONTRACT[scope]['personal_data']:
                    storage = source['storage']
                    columns = {row[1] for row in c.execute(f'PRAGMA table_info({storage["table"]})')}
                    expected = {storage['key'], *source.get('fields', ()), *storage.get('fields', ())}
                    self.assertTrue(expected <= columns, (scope, source['id'], expected-columns))
                    for related in source.get('related_storage', ()):
                        columns = {row[1] for row in c.execute(f'PRAGMA table_info({related["table"]})')}
                        expected = {related['key'], *related.get('fields', ())}
                        self.assertTrue(expected <= columns, (scope, source['id'], related['table']))
                for item in information_sources(scope):
                    tables = ([item['table']] if 'table' in item else item.get('tables', []))
                    for table in tables:
                        columns = {row[1] for row in c.execute(f'PRAGMA table_info({table})')}
                        self.assertTrue(set(item.get('fields', ())) <= columns, (scope, item['id'], table))
            for item in independent_sources():
                columns = {row[1] for row in c.execute(f'PRAGMA table_info({item["table"]})')}
                self.assertTrue(set(item.get('fields', ())) <= columns, item['id'])
            for item in CONTRACT['externally_managed_data']:
                if 'storage' not in item:
                    continue
                storage = item['storage']
                columns = {row[1] for row in c.execute(f'PRAGMA table_info({storage["table"]})')}
                self.assertTrue(set(storage['fields']) <= columns, item['id'])
        self.assertEqual([item['id'] for item in CONTRACT['track']['personal_data']],
                         ['favorite', 'playlist_membership', 'listening_history', 'lyric_offset', 'metadata'])
        self.assertEqual([item['id'] for item in CONTRACT['album']['personal_data']],
                         ['metadata', 'favorite'])
        self.assertIn('platform_identifiers', CONTRACT['album']['orphan_cleanup'])

    def test_empty_metadata_rows_are_not_personal_but_hidden_values_are(self):
        with self.lib.database.connect() as c:
            self.add_track(c, 'empty')
            self.add_track(c, 'hidden')
            c.execute("INSERT INTO track_meta(track_id,meta,sources) VALUES('empty','{}','{}')")
            c.execute("INSERT INTO track_meta(track_id,meta,sources) VALUES('hidden','{\"legacy_field\":\"kept\"}','{}')")
            self.assertNotIn('empty', {row[0] for row in c.execute(personal_ids_sql('track'))})
            self.assertIn('hidden', {row[0] for row in c.execute(personal_ids_sql('track'))})
            track_snapshot = references.track_data_snapshot(c, ['empty', 'hidden'])
            metadata_rows = dict(track_snapshot)['metadata']
            self.assertEqual(len(metadata_rows), 1)
            self.assertEqual(metadata_rows[0][0], 'hidden')

            album_meta.put(c, 'identifier-only', {}, {}, {'mora': {'url': 'https://example.invalid/item'}})
            album_meta.put(c, 'album-meta', {'description': 'saved'}, {'description': 'custom'}, {})
            favorites.insert_album(c, 'album-favorite')
            album_ids = {row[0] for row in c.execute(personal_ids_sql('album'))}
            self.assertNotIn('identifier-only', album_ids)
            self.assertEqual(references.album_personal_ids(c, ['identifier-only', 'album-meta', 'album-favorite']),
                             {'album-meta', 'album-favorite'})
            self.assertFalse(references.album_has_personal_data(c, 'identifier-only'))
            personal_snapshot = references.album_personal_snapshot(c, ['identifier-only'])
            transfer_snapshot = references.album_transfer_snapshot(c, ['identifier-only'])
            self.assertEqual(personal_snapshot, [('metadata', []), ('favorite', [])])
            self.assertEqual(transfer_snapshot[-1][0], 'platform_identifiers')
            self.assertTrue(transfer_snapshot[-1][1])
            self.assertIn('album-meta', album_ids)
            self.assertIn('album-favorite', album_ids)
            self.assertEqual(orphan_cleanup_ids(c, 'album'),
                             {'identifier-only', 'album-meta', 'album-favorite'})

    def test_track_snapshot_cleanup_and_transfer_follow_contract(self):
        with self.lib.database.connect() as c:
            self.add_track(c, 'source')
            self.add_track(c, 'target')
            playlist_id = c.execute("INSERT INTO playlists(name) VALUES('P')").lastrowid
            c.execute('INSERT INTO favorites(track_id) VALUES(?)', ('source',))
            c.execute('INSERT INTO playlist_items(playlist_id,track_id,position) VALUES(?,?,?)',
                      (playlist_id, 'source', 0))
            c.execute('INSERT INTO play_events(session_id,track_id,listened,counted_at) VALUES(?,?,?,?)',
                      ('session', 'source', 20, None))
            c.execute('INSERT INTO listening_segments(session_id,segment_id,started_at,ended_at,seconds) VALUES(?,?,?,?,?)',
                      ('session', 'segment', 1, 21, 20))
            c.execute('INSERT INTO lyric_offsets(track_id,offset_ms) VALUES(?,?)', ('source', 125))
            c.execute('INSERT INTO track_meta(track_id,meta,sources) VALUES(?,?,?)',
                      ('source', json.dumps({'isrc': 'USAAA0000001'}), json.dumps({'isrc': 'custom'})))

            snapshot = references.track_data_snapshot(c, ['source'])
            self.assertIn('listening_history:listening_segments', [name for name, _ in snapshot])
            self.assertIn('metadata', [name for name, _ in snapshot])

            transfer_track_data(c, 'source', 'target', 125, 'source')
            self.assertTrue(favorites.is_favorite(c, 'target'))
            self.assertEqual(c.execute('SELECT track_id FROM playlist_items WHERE playlist_id=?',
                                       (playlist_id,)).fetchone()[0], 'target')
            self.assertEqual(c.execute('SELECT track_id FROM play_events WHERE session_id=?',
                                       ('session',)).fetchone()[0], 'target')
            self.assertEqual(c.execute('SELECT session_id FROM listening_segments WHERE segment_id=?',
                                       ('segment',)).fetchone()[0], 'session')
            self.assertEqual(c.execute('SELECT offset_ms FROM lyric_offsets WHERE track_id=?',
                                       ('target',)).fetchone()[0], 125)
            self.assertEqual(metadata_repo.saved(c, 'target')['meta'], {'isrc': 'USAAA0000001'})
            references.remove_track_data(c, ['target'])
            for table, key in (('favorites', 'track_id'), ('playlist_items', 'track_id'),
                               ('play_events', 'track_id'), ('lyric_offsets', 'track_id'),
                               ('track_meta', 'track_id')):
                self.assertEqual(c.execute(f'SELECT count(*) FROM {table} WHERE {key}=?',
                                           ('target',)).fetchone()[0], 0, table)
            self.assertEqual(c.execute('SELECT count(*) FROM listening_segments').fetchone()[0], 0)
            self.assertTrue(c.execute('SELECT 1 FROM playlists WHERE id=?', (playlist_id,)).fetchone())

    def test_album_transfer_and_cleanup_follow_contract(self):
        with self.lib.database.connect() as c:
            album_meta.put(c, 'old', {'description': 'Old'}, {'description': 'custom'},
                           {'mora': {'url': 'old-link'}})
            album_meta.put(c, 'new', {'record_label': 'Label'}, {'record_label': 'custom'},
                           {'mora': {'url': 'target-link'}, 'apple': {'id': '123'}})
            c.execute("INSERT INTO album_favorites(album_id,added) VALUES('old','2020-01-01')")
            c.execute("INSERT INTO album_favorites(album_id,added) VALUES('new','2021-01-01')")
            personal_before = references.album_personal_snapshot(c, ['old', 'new'])
            transfer_before = references.album_transfer_snapshot(c, ['old', 'new'])
            self.assertNotEqual(personal_before, transfer_before)

            transfer_album_data(c, 'old', 'new')
            self.assertFalse(c.execute("SELECT 1 FROM album_meta WHERE album_id='old'").fetchone())
            self.assertEqual(metadata_repo.identifiers_for(c, 'new'),
                             {'mora': {'url': 'target-link'}, 'apple': {'id': '123'}})
            self.assertEqual(album_meta.snapshot(c, 'new')['meta'],
                             {'description': 'Old', 'record_label': 'Label'})
            self.assertEqual(favorites.album_favorite(c, 'new'), '2020-01-01')

            album_meta.put(c, 'remove', {'description': 'Remove'}, {'description': 'custom'},
                           {'apple': {'id': 'orphan-link'}})
            favorites.insert_album(c, 'remove')
            self.assertTrue(references.album_has_personal_data(c, 'remove'))
            references.remove_album_data(c, ['remove'])
            self.assertFalse(c.execute("SELECT 1 FROM album_meta WHERE album_id='remove'").fetchone())
            self.assertIsNone(favorites.album_favorite(c, 'remove'))
            self.assertFalse(references.album_has_personal_data(c, 'remove'))

    def test_listening_contract_drives_history_qualification_and_merge_summary(self):
        self.assertEqual(counted_event_sql('e'), 'e.counted_at IS NOT NULL')
        self.assertEqual(qualified_history_event_sql('e'),
                         '(e.counted_at IS NOT NULL OR e.listened >= 15.0)')
        with self.lib.database.connect() as c:
            self.add_track(c, 'song')
            c.execute('INSERT INTO play_events(session_id,track_id,listened,counted_at) VALUES(?,?,?,?)',
                      ('short', 'song', 20, None))
            c.execute('INSERT INTO play_events(session_id,track_id,listened,counted_at) VALUES(?,?,?,?)',
                      ('counted', 'song', 222, 123.0))
            summary = listening_repo.track_summary(c, 'song')
            self.assertEqual(summary, {'plays': 1, 'listened_seconds': 242.0})
            self.assertIn('song', {row[0] for row in c.execute(personal_ids_sql('track'))})
            visible = {row[0] for row in c.execute(
                f'SELECT session_id FROM play_events e WHERE {qualified_history_event_sql("e")}')}
            self.assertEqual(visible, {'short', 'counted'})
        preview = self.lib.maintenance.merge_preview('song')
        self.assertEqual(preview['source']['plays'], 1)
        self.assertEqual(preview['source']['listened_seconds'], 242.0)


if __name__ == '__main__':
    unittest.main()
