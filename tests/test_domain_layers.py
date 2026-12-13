"""Explicit domain services preserve caller-owned SQLite transactions."""
import ast
import sqlite3
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch
from backend.library.service import Library
from backend.collections.favorites import repository as favorites
from backend.collections.listening import repository as listening
from listening_fixture import segment


class DomainLayersTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.lib = Library(base/'data', base/'config.json')
        with self.lib.database.connect() as c:
            for tid in ('a', 'b'):
                self.lib.indexer.index_track(c, dict(id=tid,root='r',rel=tid+'.flac',title=tid,
                    artist='Artist',albumartist='Artist',album='Album',album_id='album',
                    available=1,tags='[]',search=tid,duration=60))

    def test_domain_injection_and_sql_boundaries(self):
        lib = self.lib
        for service in (lib.favorites, lib.listening, lib.tracks, lib.albums, lib.artist_queries):
            self.assertIs(service.database, lib.database)
            self.assertFalse(hasattr(service, 'library'))
        base = Path(__file__).resolve().parents[1] / 'backend'
        for domain in ('collections/favorites', 'collections/listening', 'library/tracks', 'library/albums', 'library/artists'):
            path = base/domain
            self.assertTrue((path/'schema.py').is_file())
            for node in ast.walk(ast.parse((path/'service.py').read_text())):
                if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute):
                    self.assertNotIn(node.func.attr, ('executemany','executescript'))
                    if node.func.attr == 'execute':
                        expression = node.args[0]
                        statements = (expression.body, expression.orelse) if isinstance(expression, ast.IfExp) else (expression,)
                        for statement in statements:
                            self.assertIsInstance(statement, ast.Constant)
                            self.assertIn(statement.value, ('BEGIN','BEGIN IMMEDIATE'))
            for node in ast.walk(ast.parse((path/'repository.py').read_text())):
                if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute):
                    self.assertNotIn(node.func.attr, ('connect','commit','rollback','close'))
        self.assertFalse((base/'library/queries.py').exists())

    def test_favorite_failure_and_caller_owned_transaction(self):
        lib = self.lib
        with self.assertRaisesRegex(RuntimeError,'rollback'):
            with lib.database.connect() as c:
                favorites.insert_favorites(c,['a'])
                self.assertEqual(favorites.track_ids(c),['a'])
                raise RuntimeError('rollback')
        self.assertEqual(lib.collections.state()['favorites'],[])
        with patch.object(favorites,'insert_favorites',side_effect=sqlite3.OperationalError('failure')):
            with self.assertRaises(sqlite3.OperationalError): lib.favorites.favorite('a',True)
        lib.favorites.favorite('a',True)
        self.assertEqual(lib.tracks.tracks(favorite=True)['items'][0]['id'],'a')
        lib.favorites.favorite_album('album',True)
        self.assertEqual(lib.albums.albums(favorite=True)['total'],1)

    def test_listening_failure_rolls_back_session_and_segments(self):
        lib=self.lib; key=str(uuid.uuid4()); original=listening.insert_segment
        events=[segment(10),segment(20)]
        def fail(c,row):
            if row[1] == events[1]['id']: raise sqlite3.OperationalError('injected')
            return original(c,row)
        with patch.object(listening,'insert_segment',side_effect=fail):
            with self.assertRaises(sqlite3.OperationalError): lib.listening.record('a',key,events)
        with lib.database.connect() as c:
            self.assertIsNone(listening.session(c,key))
            self.assertEqual(list(listening.segments(c,key)),[])
        self.assertEqual(lib.listening.record('a',key,events)['count'],1)
        self.assertEqual(lib.listening.record('a',key,events)['count'],1)

    def test_cross_domain_projection_uses_same_credits(self):
        lib=self.lib
        tracks=lib.tracks.tracks()['items']; album=lib.albums.albums()['items'][0]
        artist=lib.artist_queries.facets('artist')[0]
        self.assertEqual(album['count'],2)
        self.assertEqual(tracks[0]['albumartist_links'],album['albumartist_links'])
        self.assertEqual(lib.artist_queries.artist_detail(artist['id'])['primary'][0]['id'],album['id'])
        self.assertEqual(lib.discovery.global_search('Artist','albums')['items'][0]['id'],album['id'])
