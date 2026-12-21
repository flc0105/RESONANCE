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
    def test_scoped_settings_preserve_other_domains_and_reject_invalid_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp); music=base/'music'; music.mkdir()
            lib=Library(base/'data',base/'config.json')
            settings=lib.settings
            initial=settings.set_config({'libraries':[{'path':str(music),'name':'Music'}],
                'lyrics':{'directory':'','priority':['metadata','sidecar_lrc','directory_lrc','tag']},'streaming':{'ttl_hours':48},
                'artist_rules':{'separators':[' & '],'aliases':{'A':'B'}}})
            out=settings.patch_config({'streaming':{'default_quality':'aac320'}})
            self.assertEqual(out['streaming']['ttl_hours'],48)
            self.assertEqual(out['streaming']['default_quality'],'aac320')
            for key in ('libraries','lyrics','artwork','artist_rules'): self.assertEqual(out[key],initial[key])
            out=settings.patch_config({'artist_rules':{'protected_names':['A & B']}})
            self.assertEqual(out['artist_rules']['aliases'],{'A':'B'})
            self.assertEqual(out['artist_rules']['separators'],[' & '])
            self.assertEqual(out['artist_rules']['protected_names'],['A & B'])
            out=settings.patch_config({'lyrics':{'directory':str(base/'lyrics')}})
            self.assertEqual(out['lyrics']['priority'],initial['lyrics']['priority']); self.assertEqual(out['libraries'],initial['libraries'])
            for invalid in ({},{'libraries':[],'lyrics':{}},{'streaming':{'typo':True}},{'artist_rules':{'aliases':{},'separators':[]}}, {'lyrics':{},'artist_merge':{}}, {'libraries':[{'path':'relative'}]}):
                with self.assertRaises(ValueError): settings.patch_config(invalid)
                self.assertEqual(settings.config(),out)
            with lib.lock:
                with self.assertRaisesRegex(ValueError,'Wait for current library operation'): settings.patch_config({'artwork':{'priority':'embedded'}})
            self.assertEqual(settings.config(),out)

    def test_shared_transaction_and_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            music = base / 'music'; music.mkdir()
            lib = Library(base / 'data', base / 'config.json')
            lib.settings.set_config({'libraries': [{'name': 'Music', 'path': str(music)}]})
            root = lib.settings.enabled_libraries()[0]['id']
            row = dict(id='t', library_id=root, rel='song.flac', album_id='a', album='Album',
                       artist='Artist', albumartist='Artist', title='Song', tags='[]',
                       search='song', available=1, duration=100)
            with self.assertRaisesRegex(RuntimeError, 'rollback'):
                with lib.database.connect() as c:
                    lib.indexer.index_track(c, row)
                    self.assertEqual(lib.tracks.public_tracks(c, c.execute('SELECT * FROM tracks'))[0]['id'], 't')
                    raise RuntimeError('rollback')
            self.assertEqual(lib.tracks.tracks()['total'], 0)
            with lib.database.connect() as c:
                lib.indexer.index_track(c, row)
            self.assertEqual(lib.tracks.track('t')['id'], 't')
            self.assertEqual(lib.albums.albums()['items'][0]['id'], 'a')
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
