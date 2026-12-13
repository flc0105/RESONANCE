"""Core service/DAO separation, shared resources and query filter contracts."""
import ast
import inspect
import tempfile
import unittest
from pathlib import Path
from backend.library.service import Library
from backend.media.streaming import Streaming
from backend.media.waveform import Waveforms


class BackendBoundaryContractTests(unittest.TestCase):
    def test_core_services_receive_explicit_shared_resources(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            lib = Library(base/'data', base/'config.json')
            streaming = Streaming(lib.data, lib.tracks, lib.settings)
            try:
                waveforms = Waveforms(lib.data, lib.tracks, lib.settings)
                for service in (lib.settings,lib.scanner,streaming,waveforms):
                    self.assertFalse(any(value is lib for value in vars(service).values()))
                self.assertIs(lib.settings.database, lib.database)
                self.assertIs(lib.settings.artists, lib.artists)
                self.assertIs(lib.settings.lock, lib.lock)
                self.assertIs(lib.scanner.database, lib.database)
                self.assertIs(lib.scanner.lock, lib.lock)
                self.assertIs(lib.scanner.events, lib.events)
                self.assertIs(lib.scanner.indexer, lib.indexer)
                self.assertIs(lib.scanner.settings, lib.settings)
                self.assertIs(streaming.tracks,lib.tracks)
                self.assertIs(waveforms.settings,lib.settings)
                with lib.lock:
                    self.assertFalse(lib.scanner.start_scan())
                sub=lib.events.subscribe()
                try:
                    self.assertIn('scan.state',sub.snapshot)
                finally:
                    sub.close()
            finally:
                streaming.close()

    def test_album_and_track_filters_use_domain_arguments_and_literal_search(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);lib=Library(base/'data',base/'config.json')
            with lib.database.connect() as c:
                for tid,album_id,artist,albumartist,search in (
                    ('1','a','Singer','Singer','literal 100%_'),
                    ('2','b','Singer','Other','literal 100ab'),
                    ('3','c','Other','Other','other')):
                    lib.indexer.index_track(c,dict(id=tid,root='r',rel=tid+'.flac',title=search,
                        album=album_id,album_id=album_id,artist=artist,albumartist=albumartist,
                        search=search,tags='[]',available=1))
            self.assertEqual([t['id'] for t in lib.tracks.tracks(q='100%_')['items']],['1'])
            self.assertEqual([a['id'] for a in lib.albums.albums(q='100%_')['items']],['a'])
            lib.favorites.favorite_album('b',True)
            self.assertEqual([a['id'] for a in lib.albums.albums(favorite=True)['items']],['b'])
            with lib.database.connect() as c:
                singer=c.execute("SELECT id FROM artists WHERE name='Singer'").fetchone()[0]
                self.assertEqual(lib.albums.album_page(c,album_ids=[]) ,{'items':[],'total':0})
            detail=lib.artist_queries.artist_detail(singer)
            self.assertEqual([a['id'] for a in detail['primary']],['a'])
            self.assertEqual([a['id'] for a in detail['appearances']],['b'])
            self.assertNotIn('where',inspect.signature(lib.albums.album_page).parameters)
            self.assertNotIn('sql',inspect.signature(lib.albums.album_page).parameters)

    def test_data_sql_is_owned_by_persistence_modules(self):
        base=Path(__file__).resolve().parents[1]/'backend'
        # Connection policy and transaction control remain outside DAO modules.
        def allowed_sql(node):
            if isinstance(node,ast.IfExp): return allowed_sql(node.body) and allowed_sql(node.orelse)
            return isinstance(node,ast.Constant) and isinstance(node.value,str) and (
                node.value in ('BEGIN','BEGIN IMMEDIATE','SAVEPOINT index_track',
                               'ROLLBACK TO index_track','RELEASE index_track'))
        for path in base.rglob('*.py'):
            if 'repository' in path.stem or 'schema' in path.stem: continue
            relative=path.relative_to(base).as_posix()
            for node in ast.walk(ast.parse(path.read_text())):
                if not isinstance(node,ast.Call) or not isinstance(node.func,ast.Attribute): continue
                if node.func.attr not in ('execute','executemany','executescript'): continue
                if relative=='core/database.py' and node.func.attr=='execute' and isinstance(node.args[0],ast.Constant) and node.args[0].value.startswith('PRAGMA '): continue
                self.assertEqual(node.func.attr,'execute',relative)
                self.assertTrue(allowed_sql(node.args[0]),f'{relative}:{node.lineno}')

    def test_query_construction_does_not_leak_into_core_services(self):
        base=Path(__file__).resolve().parents[1]/'backend'
        for name in ('library/tracks/service.py','library/tracks/maintenance.py','library/albums/service.py',
                     'library/artists/service.py','library/home/service.py','library/discovery/service.py',
                     'library/discovery/search.py'):
            tree=ast.parse((base/name).read_text())
            for node in ast.walk(tree):
                if isinstance(node,ast.Constant) and isinstance(node.value,str):
                    self.assertNotRegex(node.value,r'\b(SELECT|WHERE|ORDER BY|JOIN|EXISTS|COLLATE)\b',name)
        for path in base.rglob('*repository.py'):
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute):
                    self.assertNotIn(node.func.attr,('connect','commit','rollback','close'),str(path))
