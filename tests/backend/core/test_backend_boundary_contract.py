"""Core service/DAO separation, shared resources and query filter contracts."""
import ast
import inspect
import re
from importlib import import_module
from importlib.util import resolve_name
import tempfile
import unittest
from pathlib import Path
from backend.library.service import Library
from backend.media.streaming import Streaming
from backend.media.waveform import Waveforms


# The core host may discover plugins, but must never statically import their
# implementation or optional provider helpers. Keep this boundary explicit.
HOST_MODULES = frozenset({'registry', 'state', 'contracts'})
SQL_METHODS = frozenset({'execute', 'executemany', 'executescript'})
TRANSACTION_SQL = frozenset({'BEGIN', 'BEGIN IMMEDIATE', 'SAVEPOINT index_track',
                             'ROLLBACK TO index_track', 'RELEASE index_track'})
SQL_START = re.compile(r'^\s*(?:SELECT|WITH|INSERT|UPDATE|DELETE|REPLACE|CREATE|ALTER|DROP|PRAGMA|BEGIN|COMMIT|ROLLBACK|SAVEPOINT|RELEASE|VACUUM|ATTACH|DETACH)\b', re.I)


def core_source(path, base):
    parts = path.relative_to(base).parts
    return parts[0] != 'extensions' or (len(parts) == 2 and path.stem in HOST_MODULES)


def sql_argument(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return bool(SQL_START.match(node.value))
    if isinstance(node, ast.IfExp):
        return sql_argument(node.body) or sql_argument(node.orelse)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return sql_argument(node.left)
    if isinstance(node, ast.JoinedStr) and node.values:
        return sql_argument(node.values[0])
    return False


def is_database_call(node):
    if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
        return False
    if node.func.attr not in SQL_METHODS:
        return False
    receiver = node.func.value
    # Project connection/cursor names and SQL literals identify the current
    # SQLite call sites; ordinary job.execute() is not a database operation.
    return (isinstance(receiver, ast.Name) and receiver.id in {'c', 'conn', 'connection', 'cursor', 'db'}) or bool(node.args and sql_argument(node.args[0]))


def allowed_sql(node):
    if isinstance(node, ast.IfExp):
        return allowed_sql(node.body) and allowed_sql(node.orelse)
    return isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value in TRANSACTION_SQL


def persistence_violations(tree, relative):
    for node in ast.walk(tree):
        if not is_database_call(node):
            continue
        arg = node.args[0] if node.args else None
        if (relative == 'core/database.py' and node.func.attr == 'execute'
                and isinstance(arg, ast.Constant) and isinstance(arg.value, str)
                and arg.value.startswith('PRAGMA ')):
            continue
        if node.func.attr != 'execute' or not allowed_sql(arg):
            yield node.lineno


def optional_extension_imports(tree, relative):
    package = 'backend.' + '.'.join(Path(relative).parent.parts)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ''
            if node.level:
                module = resolve_name('.' * node.level + module, package.rstrip('.'))
            names = [module + '.' + alias.name for alias in node.names] if module == 'backend.extensions' else [module]
        else:
            continue
        for name in names:
            parts = name.split('.')
            if parts[:2] == ['backend', 'extensions'] and len(parts) > 2 and parts[2] not in HOST_MODULES:
                yield name


class BackendBoundaryContractTests(unittest.TestCase):
    def test_core_services_receive_explicit_shared_resources(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            lib = Library(base/'data', base/'config.json')
            with lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('r','r',str(lib.data.parent / 'fixture-r')))
            streaming = Streaming(lib.data, lib.tracks, lib.settings)
            try:
                waveforms = Waveforms(lib.data, lib.tracks, lib.settings)
                for service in (lib.settings,lib.scanner,streaming,waveforms):
                    self.assertFalse(any(value is lib for value in vars(service).values()))
                for service in (lib.favorites, lib.listening, lib.tracks, lib.albums, lib.artist_queries, lib.playlists):
                    self.assertIs(service.database, lib.database)
                    self.assertFalse(any(value is lib for value in vars(service).values()))
                for service in (lib.indexer, lib.maintenance, lib.artists, lib.artist_artwork, lib.folders, lib.discovery, lib.home):
                    self.assertFalse(any(value is lib for value in vars(service).values()))
                self.assertIs(lib.maintenance.lock, lib.lock)
                self.assertIs(lib.maintenance.database, lib.database)
                self.assertIs(lib.indexer.artists, lib.artists)
                self.assertIs(lib.playlists.track_queries, lib.tracks)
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
            with lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('r','r',str(lib.data.parent / 'fixture-r')))
            with lib.database.connect() as c:
                for tid,album_id,artist,albumartist,search in (
                    ('1','a','Singer','Singer','literal 100%_'),
                    ('2','b','Singer','Other','literal 100ab'),
                    ('3','c','Other','Other','other')):
                    lib.indexer.index_track(c,dict(id=tid,library_id='r', rel=tid+'.flac',title=search,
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
        base=Path(__file__).resolve().parents[3]/'backend'
        for path in base.rglob('*.py'):
            # Optional service code has the same persistence boundary.
            if not core_source(path, base) and path.relative_to(base).as_posix() not in {
                'extensions/metadata_cache.py', 'extensions/album_organizer/service.py',
                'extensions/online_metadata_manager/service.py', 'extensions/online_metadata_manager/batch_fill.py'
            }: continue
            if 'repository' in path.stem or 'schema' in path.stem: continue
            relative=path.relative_to(base).as_posix()
            violations=list(persistence_violations(ast.parse(path.read_text()),relative))
            self.assertEqual(violations, [], relative)

    def test_guard_distinguishes_database_calls_from_business_execute(self):
        ordinary=ast.parse("job.execute(); job.execute('render'); worker.executemany(tasks)")
        self.assertEqual(list(persistence_violations(ordinary,'example.py')),[])
        for sql in ("c.execute('SELECT 1')", "conn.execute(query)", "cursor.executemany(sql, rows)",
                    "c.execute()", "handle.execute('DELETE FROM tracks')"):
            self.assertEqual(list(persistence_violations(ast.parse(sql),'example.py')),[1],sql)
        self.assertEqual(list(persistence_violations(ast.parse("c.execute('BEGIN IMMEDIATE')"),'example.py')),[])

    def test_core_does_not_import_optional_extension_implementations(self):
        base=Path(__file__).resolve().parents[3]/'backend'
        for path in base.rglob('*.py'):
            if not core_source(path, base): continue
            relative=path.relative_to(base).as_posix()
            self.assertEqual(list(optional_extension_imports(ast.parse(path.read_text()),relative)),[],relative)
        for source in ('import backend.extensions.album_organizer.service',
                       'from backend.extensions import online_metadata_manager',
                       'from ..extensions.catalog import context'):
            self.assertTrue(list(optional_extension_imports(ast.parse(source),'library/example.py')),source)
        self.assertEqual(list(optional_extension_imports(ast.parse('from backend.extensions import registry'),'api/extensions.py')),[])

    def test_plugin_specific_queries_belong_to_their_plugins(self):
        from backend.library.tracks import repository as tracks
        from backend.library.albums import repository as albums
        base=Path(__file__).resolve().parents[3]/'backend'/'extensions'
        for core, owner, names in ((tracks,'album_organizer',('indexed_release',)),
                                   (tracks,'online_metadata_manager',('metadata_context_rows','stored_release')),
                                   (albums,'online_metadata_manager',('indexed_album_ids',))):
            # The core guard remains usable in a core-only installation.
            plugin=import_module(f'backend.extensions.{owner}.repository') if (base/owner/'extension.json').is_file() else None
            for name in names:
                self.assertFalse(hasattr(core,name),name)
                if plugin is not None:
                    self.assertTrue(callable(getattr(plugin,name)),name)

    def test_query_construction_does_not_leak_into_core_services(self):
        base=Path(__file__).resolve().parents[3]/'backend'
        for name in ('library/tracks/service.py','library/tracks/maintenance.py','library/albums/service.py',
                     'library/artists/service.py','library/home/service.py','library/discovery/service.py',
                     'library/discovery/search.py'):
            tree=ast.parse((base/name).read_text())
            for node in ast.walk(tree):
                if isinstance(node,ast.Constant) and isinstance(node.value,str):
                    self.assertNotRegex(node.value,r'\b(SELECT|WHERE|ORDER BY|JOIN|EXISTS|COLLATE)\b',name)
    def test_repositories_leave_transactions_to_callers(self):
        base=Path(__file__).resolve().parents[3]/'backend'
        for path in base.rglob('*repository.py'):
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute):
                    self.assertNotIn(node.func.attr,('connect','commit','rollback','close'),str(path))
