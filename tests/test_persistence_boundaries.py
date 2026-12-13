"""Regression coverage for service/repository boundaries and atomic writes."""
import ast
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.library.service import Library
from backend.library.artists import repository as artists
from backend.library.tracks import repository as tracks
from backend.metadata import repository as metadata
from backend.metadata.album import save_meta
from backend.media import lyric_repository
from backend.media.lyrics import save_lyric_offset, lyric_offset


class PersistenceBoundaryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.lib = Library(base/'data', base/'config.json')
        self.row = dict(id='a',root='root',rel='a.flac',title='A',artist='Artist',albumartist='Artist',
                        album='Album',album_id='album',available=1,tags='[]',search='a',duration=60)
        with self.lib.database.connect() as c:
            self.lib.indexer.index_track(c,self.row)

    def test_service_sql_and_dependency_boundaries(self):
        lib = self.lib
        for service in (lib.indexer,lib.maintenance,lib.artists,lib.artist_artwork,lib.folders):
            self.assertFalse(hasattr(service,'library'))
        self.assertIs(lib.maintenance.lock,lib.lock)
        self.assertIs(lib.maintenance.database,lib.database)
        self.assertIs(lib.indexer.artists,lib.artists)
        base = Path(__file__).resolve().parents[1]/'backend'
        for relative in ('library/tracks/maintenance.py','library/tracks/indexing.py','library/scanner.py',
                         'library/folders.py','library/locations.py','library/config.py','library/artists/index.py',
                         'media/artist_artwork.py','media/lyrics.py','metadata/album.py','metadata/track.py','metadata/effective.py'):
            for node in ast.walk(ast.parse((base/relative).read_text())):
                if not isinstance(node,ast.Call) or not isinstance(node.func,ast.Attribute): continue
                self.assertNotEqual(node.func.attr,'executemany',relative)
                if node.func.attr=='execute':
                    self.assertIsInstance(node.args[0],ast.Constant,relative)
                    self.assertTrue(node.args[0].value.startswith(('BEGIN','SAVEPOINT','ROLLBACK TO','RELEASE')),relative)
                if node.func.attr=='executescript':
                    self.assertEqual(relative,'library/artists/index.py')
        for relative in ('library/artists/repository.py','library/tracks/repository.py','metadata/repository.py','media/lyric_repository.py'):
            for node in ast.walk(ast.parse((base/relative).read_text())):
                if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute):
                    self.assertNotIn(node.func.attr,('connect','commit','rollback','close'),relative)

    def test_index_savepoint_preserves_original_memberships_and_outer_write(self):
        lib=self.lib
        original=artists.insert_memberships
        def fail(c,table,memberships):
            original(c,table,memberships)
            if table=='primary_track_artists':
                raise sqlite3.OperationalError('injected membership failure')
        with lib.database.connect() as c:
            lyric_repository.upsert_offset(c,'a',123)
            with patch.object(artists,'insert_memberships',side_effect=fail):
                with self.assertRaisesRegex(sqlite3.OperationalError,'injected'):
                    lib.indexer.index_track(c,dict(self.row,title='New',artist='New Artist',albumartist='New Artist'))
            self.assertEqual(tracks.get(c,'a')['title'],'A')
            self.assertIsNone(artists.identity_by_name(c,'New Artist'))
            self.assertEqual({r['name'] for r in artists.credit_members(c,'primary_track_artists',['a'])},{'Artist'})
        self.assertEqual(lyric_offset(lib,'a'),123)

    def test_metadata_album_failure_rolls_back_track_overlay(self):
        lib=self.lib
        initial={'id':'a','meta':{'composer':['First']},'sources':{'composer':'custom'}}
        save_meta(lib,'album',{'description':'Original'},{'description':'custom'},[initial])
        update=dict(initial,meta={'composer':['Second']})
        with patch.object(metadata,'upsert_album',side_effect=sqlite3.OperationalError('injected album failure')):
            with self.assertRaisesRegex(sqlite3.OperationalError,'injected'):
                save_meta(lib,'album',{'description':'Changed'},{'description':'custom'},[update])
        with lib.database.connect() as c:
            self.assertEqual(metadata.get_meta(c,'album')['meta'],{'description':'Original'})
            self.assertEqual(metadata.saved(c,'a')['meta'],{'composer':['First']})
        self.assertTrue(lib.lock.acquire(blocking=False))
        lib.lock.release()

    def test_lyric_repository_participates_in_caller_rollback(self):
        lib=self.lib
        save_lyric_offset(lib,'a',-80)
        with self.assertRaisesRegex(RuntimeError,'rollback'):
            with lib.database.connect() as c:
                lyric_repository.transfer_offset(c,'a','b',0)
                self.assertIsNone(lyric_repository.offset_row(c,'a'))
                self.assertEqual(lyric_repository.offset_row(c,'b')[0],0)
                raise RuntimeError('rollback')
        self.assertEqual(lyric_offset(lib,'a'),-80)
        with lib.database.connect() as c:
            self.assertIsNone(lyric_repository.offset_row(c,'b'))
