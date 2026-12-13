"""Library service boundaries share one database, operation lock and transaction policy."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from backend.collections.exchange import import_collection
from backend.core.database import SQLiteDatabase
from backend.library.service import Library


class DatabaseTests(unittest.TestCase):
    def test_connection_policy_commit_rollback_and_close(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = SQLiteDatabase(Path(tmp) / 'test.sqlite3')
            with db.connect() as c:
                self.assertIs(c.row_factory, sqlite3.Row)
                for name, expected in (('foreign_keys', 1), ('busy_timeout', 30000),
                                       ('recursive_triggers', 1)):
                    self.assertEqual(c.execute('PRAGMA ' + name).fetchone()[0], expected)
                c.execute('CREATE TABLE sample(id INTEGER PRIMARY KEY)')
                c.execute('INSERT INTO sample VALUES(1)')
            with self.assertRaises(sqlite3.ProgrammingError):
                c.execute('SELECT 1')
            with self.assertRaisesRegex(RuntimeError, 'rollback'):
                with db.connect() as c:
                    c.execute('BEGIN IMMEDIATE')
                    c.execute('INSERT INTO sample VALUES(2)')
                    raise RuntimeError('rollback')
            with self.assertRaises(sqlite3.ProgrammingError):
                c.execute('SELECT 1')
            with db.connect() as c:
                self.assertEqual([r['id'] for r in c.execute('SELECT id FROM sample')], [1])


class LibraryDomainTests(unittest.TestCase):
    def test_shared_transaction_and_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            music = base / 'music'; music.mkdir()
            lib = Library(base / 'data', base / 'config.json')
            lib.settings.set_config({'roots': [{'name': 'Music', 'path': str(music)}]})
            root = lib.settings.roots()[0]['id']
            row = dict(id='t', root=root, rel='song.flac', album_id='a', album='Album',
                       artist='Artist', albumartist='Artist', title='Song', tags='[]',
                       search='song', available=1, duration=100)
            with self.assertRaisesRegex(RuntimeError, 'rollback'):
                with lib.database.connect() as c:
                    lib.indexer.index_track(c, row)
                    self.assertEqual(lib.queries.public_tracks(c, c.execute('SELECT * FROM tracks'))[0]['id'], 't')
                    raise RuntimeError('rollback')
            self.assertEqual(lib.queries.tracks()['total'], 0)
            with lib.database.connect() as c:
                lib.indexer.index_track(c, row)
            self.assertEqual(lib.queries.track('t')['id'], 't')
            self.assertEqual(lib.queries.albums()['items'][0]['id'], 'a')
            pid = lib.playlists.create_playlist('Test')['id']
            lib.playlists.add_items(pid, ['t'])
            self.assertEqual(lib.playlists.get(pid)['items'][0]['id'], 't')
            with lib.lock:
                self.assertFalse(lib.scanner.start_scan())
                with self.assertRaisesRegex(ValueError, '音乐库正在更新'):
                    import_collection(lib,'favorites', ['t'])
            self.assertFalse(lib.scanner.scan_status()['running'])
            self.assertEqual(lib.collections.state()['favorites'], [])


if __name__ == '__main__':
    unittest.main()
