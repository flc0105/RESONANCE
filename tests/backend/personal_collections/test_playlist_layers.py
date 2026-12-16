"""Playlist persistence and transaction boundaries."""

from backend.collections.references import transfer_track_data
import sqlite3
import tempfile
import unittest
from pathlib import Path
from backend.collections.exchange import import_collection
from backend.collections.playlists import repository
from backend.library.service import Library


class PlaylistLayerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        music = base / 'music'; music.mkdir()
        self.lib = Library(base / 'data', base / 'config.json')
        self.lib.settings.set_config({'libraries': [{'name': 'Music', 'path': str(music)}]})
        root = self.lib.settings.enabled_libraries()[0]['id']
        for tid in ('a', 'b', 'c'):
            rel = tid + '.flac'; (music / rel).write_bytes(b'fixture')
            with self.lib.database.connect() as c:
                self.lib.indexer.index_track(c, dict(id=tid, library_id=root, rel=rel, title=tid,
                    artist='Artist', album='Album', albumartist='Artist', album_id='album',
                    tags='[]', available=1, duration=100))
        self.playlists = self.lib.playlists

    def test_repository_uses_caller_transaction(self):
        with self.assertRaisesRegex(RuntimeError, 'rollback'):
            with self.lib.database.connect() as c:
                c.execute('BEGIN IMMEDIATE')
                pid = repository.create(c, 'Uncommitted')
                repository.insert_items(c, pid, ['a'], 0)
                self.assertTrue(c.in_transaction)
                with self.lib.database.connect() as other:
                    self.assertIsNone(repository.get(other, pid))
                raise RuntimeError('rollback')
        self.assertEqual(self.playlists.list(), [])
        with self.lib.database.connect() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM playlist_items').fetchone()[0], 0)
            self.assertEqual(c.execute('PRAGMA foreign_key_list(playlist_items)').fetchone()['on_delete'], 'CASCADE')

    def test_import_rolls_back_new_playlist_and_partial_insert(self):
        with self.lib.database.connect() as c:
            c.execute("""CREATE TRIGGER fail_playlist_item BEFORE INSERT ON playlist_items
                WHEN NEW.track_id='b' BEGIN SELECT RAISE(ABORT,'injected failure'); END""")
        with self.assertRaisesRegex(sqlite3.IntegrityError, 'injected failure'):
            import_collection(self.lib, 'new', ['a', 'b'], name='Rollback')
        self.assertEqual(self.playlists.list(), [])
        with self.lib.database.connect() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM playlist_items').fetchone()[0], 0)
            c.execute('DROP TRIGGER fail_playlist_item')
        # A successful retry also proves the operation lock was released.
        self.assertEqual(import_collection(self.lib, 'new', ['a', 'b'], name='Retry')['added'], 2)

    def test_reorder_remove_and_merge_preserve_item_identity(self):
        p = self.playlists.create_playlist('  Test  '); pid = p['id']
        self.assertEqual(p['name'], 'Test')
        self.playlists.add_items(pid, ['a', 'b', 'c'])
        ids = {r['id']: r['item_id'] for r in self.playlists.get(pid)['items']}
        self.playlists.reorder(pid, [ids['b'], ids['a'], ids['c']])
        with self.assertRaisesRegex(ValueError, 'Playlist changed'):
            self.playlists.reorder(pid, [ids['a'], ids['a'], ids['c']])
        with self.assertRaises(ValueError):
            self.playlists.remove_items(pid, [ids['a'], 999999])
        self.assertEqual([r['id'] for r in self.playlists.get(pid)['items']], ['b', 'a', 'c'])
        with self.lib.database.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            transfer_track_data(c, 'a', 'b', None)
        self.assertEqual([(r['id'], r['item_id']) for r in self.playlists.get(pid)['items']], [('b', ids['b']), ('c', ids['c'])])
        self.playlists.remove_item(pid, ids['c'])
        self.playlists.rename_playlist(pid, 'Renamed')
        self.assertEqual(self.playlists.get(pid)['name'], 'Renamed')
        self.playlists.delete_playlist(pid)
        with self.lib.database.connect() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM playlist_items').fetchone()[0], 0)

