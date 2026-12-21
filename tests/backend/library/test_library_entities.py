import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from backend.core.identity import ident
from backend.library.service import Library
from backend.library.artists import repository as artist_repo


class LibraryEntityTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        base=Path(self.tmp.name)
        self.lib=Library(base/'data',base/'config.json')
        self.roots=[{'name':name,'path':str(base/name),'enabled':True} for name in ('A','B')]
        for root in self.roots: Path(root['path']).mkdir()
        self.lib.settings.patch_config({'libraries':self.roots})
        self.ids=[ident(r['path']) for r in self.roots]
        with self.lib.database.connect() as c:
            for name,rid in zip(('a','b'),self.ids):
                self.lib.indexer.index_track(c,dict(id=name,library_id=rid,rel=name+'.flac',title='Song '+name,album='Album '+name,album_id=name,artist='Artist '+name,albumartist='Artist '+name,search='song '+name,tags='[]',available=1,duration=120,codec='FLAC',source='Local'))
        self.lib.favorites.favorite('b',True)
        self.lib.favorites.favorite_album('b',True)
        self.playlist=self.lib.playlists.create_playlist('Both')['id']
        self.lib.playlists.add_items(self.playlist,['a','b'])

    def test_rejects_partial_schema_and_pending_migration(self):
        import sqlite3
        marker=self.lib.data / '.library-migration-pending.json'
        marker.write_text('{}')
        with self.assertRaisesRegex(RuntimeError,'migration incomplete'):
            Library(self.lib.data,self.lib.settings.config_file)
        marker.unlink()
        with self.lib.database.connect() as c:
            self.assertFalse(c.execute("SELECT 1 FROM sqlite_master WHERE name='albums'").fetchone())
            c.execute('ALTER TABLE tracks ADD COLUMN root TEXT')
        with self.assertRaisesRegex(sqlite3.OperationalError,'Invalid tracks schema'):
            Library(self.lib.data,self.lib.settings.config_file)

    def test_schema_constraints_and_indexes_are_canonical(self):
        import sqlite3
        from backend.library.schema import LIBRARY_SCHEMA, TRACK_SCHEMA, TRACK_INDEXES, validate_schema
        from contextlib import closing
        for library_schema, indexes in (
            (LIBRARY_SCHEMA.replace(' UNIQUE',''), TRACK_INDEXES),
            (LIBRARY_SCHEMA.replace(' CHECK(enabled IN (0,1))',''), TRACK_INDEXES),
            (LIBRARY_SCHEMA, TRACK_INDEXES.replace('tracks(library_id,rel)', 'tracks(rel,library_id)')),
            (LIBRARY_SCHEMA, TRACK_INDEXES.replace('ix_library_location','ix_root')),
            (LIBRARY_SCHEMA, TRACK_INDEXES.replace('tracks(artist);', 'tracks(artist) WHERE available=1;')),
            (LIBRARY_SCHEMA, TRACK_INDEXES + 'CREATE INDEX ix_extra ON tracks(rel);'),
            (LIBRARY_SCHEMA, ''),
        ):
            with self.subTest(library_schema=library_schema, indexes=indexes), closing(sqlite3.connect(':memory:')) as c:
                c.executescript(library_schema + TRACK_SCHEMA + indexes)
                with self.assertRaises(sqlite3.OperationalError): validate_schema(c)
        with self.lib.database.connect() as c:
            validate_schema(c)
            with self.assertRaises(sqlite3.IntegrityError): c.execute("UPDATE library SET enabled=7")
            with self.assertRaises(sqlite3.IntegrityError): c.execute("UPDATE library SET path='/duplicate'")

    def test_listening_batches_survive_disable_and_remove(self):
        import time, uuid
        from listening_fixture import segment
        from backend.playback.listening import NativeListening
        native=NativeListening(self.lib.listening,self.lib.events)
        native.select('b'); key=native.session
        native.segments=[segment(15,time.time()-40)]; native.flush()
        self.assertTrue(native.qualified)
        native.segments=[segment(2,time.time()-30)]
        # Native playback is notified only after the database commit.
        def stopped(ids):
            self.assertEqual(ids,[self.ids[0]])
            self.assertEqual(self.lib.settings.config()['libraries'][1]['enabled'],False)
            native.stop();native.select(None)
        self.lib.settings.on_libraries_changed=stopped
        self.roots[1]['enabled']=False
        self.lib.settings.patch_config({'libraries':self.roots})
        with self.lib.database.connect() as c:
            self.assertEqual(c.execute('SELECT listened FROM play_events WHERE session_id=?',(key,)).fetchone()[0],17)
        # A Browser's initial qualifying batch may arrive after the disable.
        browser=str(uuid.uuid4()); first=segment(30,time.time()-15)
        self.lib.listening.record('b',browser,[first])
        self.assertNotIn('b',self.lib.collections.state()['counts'])
        with self.assertRaises(KeyError): self.lib.tracks.track('b')
        self.lib.settings.on_libraries_changed=None
        self.lib.settings.patch_config({'libraries':self.roots[:1]})
        late=segment(2); self.lib.listening.record('b',browser,[late]);self.lib.listening.record('b',browser,[late])
        with self.lib.database.connect() as c:
            self.assertEqual(c.execute('SELECT listened FROM play_events WHERE session_id=?',(browser,)).fetchone()[0],32)
        with self.assertRaises(KeyError): self.lib.listening.record('missing',str(uuid.uuid4()),[first])
        with self.assertRaises(ValueError): self.lib.listening.record('a',browser,[first])
        self.roots[1]['enabled']=True; self.lib.settings.patch_config({'libraries':self.roots})
        self.assertEqual(self.lib.collections.state()['counts']['b'],1)

    def test_settings_owns_library_lifecycle_and_diff(self):
        calls=[]; self.lib.settings.on_libraries_changed=lambda ids: calls.append((ids,self.lib.lock.locked()))
        with patch.object(self.lib.events,'publish',wraps=self.lib.events.publish) as event:
            self.lib.settings.patch_config({'lyrics':{'priority':['metadata','sidecar_lrc','directory_lrc','tag']}})
            self.assertFalse(calls);event.assert_not_called()
            self.roots[1]['enabled']=False
            result=self.lib.settings.patch_config({'libraries':self.roots})
            self.assertEqual(result['new_library_ids'],[])
            self.assertEqual(calls,[([self.ids[0]],True)])
            event.assert_called_once_with(**{'collection.changed':{'libraries':True}})
            self.lib.settings.set_config({'libraries':self.roots})
            self.assertEqual(len(calls),2); self.assertEqual(event.call_count,2)
            with self.assertRaises(ValueError): self.lib.settings.patch_config({'libraries':None})
            self.assertEqual(event.call_count,2)

    def test_committed_settings_survive_native_and_event_failures(self):
        def fail(ids): raise OSError('native disk failure')
        self.lib.settings.on_libraries_changed=fail
        self.roots[1]['enabled']=False
        with self.assertLogs('backend.library.config',level='ERROR'), patch.object(self.lib.events,'publish',wraps=self.lib.events.publish) as event:
            result=self.lib.settings.patch_config({'libraries':self.roots})
            event.assert_called_once_with(**{'collection.changed':{'libraries':True}})
        self.assertFalse(result['libraries'][1]['enabled'])
        self.roots[1]['enabled']=True
        with self.assertLogs('backend.library.config',level='ERROR'), patch.object(self.lib.events,'publish',side_effect=OSError('event failure')):
            result=self.lib.settings.patch_config({'libraries':self.roots})
        self.assertTrue(result['libraries'][1]['enabled'])

    def test_enabled_only_change_preserves_composer_index(self):
        from backend.library.indexes.composers import service as composer_index
        with self.lib.database.connect() as c:
            composer_index.refresh(c,self.lib.settings.artists)
            self.assertIsNone(c.execute('SELECT 1 FROM composer_dirty').fetchone())
        self.roots[1]['enabled']=False
        self.lib.settings.patch_config({'libraries':self.roots})
        with self.lib.database.connect() as c:
            self.assertIsNone(c.execute('SELECT 1 FROM composer_dirty').fetchone())
        self.lib.settings.patch_config({'libraries':self.roots[:1]})
        with self.lib.database.connect() as c:
            self.assertIsNotNone(c.execute('SELECT 1 FROM composer_dirty').fetchone())

    def test_library_settings_reject_invalid_input(self):
        for value in ([{**self.roots[0],'root':'old'}],[{**self.roots[0],'enabled':1}],[{**self.roots[0],'name':1}],[self.roots[0],self.roots[0]]):
            with self.assertRaises(ValueError): self.lib.settings.patch_config({'libraries':value})
        self.assertEqual(len(self.lib.settings.config()['libraries']),2)

    def test_disable_hides_but_does_not_destroy_and_can_restore(self):
        self.roots[1]['enabled']=False
        self.lib.settings.patch_config({'libraries':self.roots})
        self.assertEqual([r['id'] for r in self.lib.settings.enabled_libraries()],[self.ids[0]])
        self.assertEqual(self.lib.discovery.stats()['tracks'],1)
        self.assertEqual(self.lib.discovery.stats()['albums'],1)
        self.assertEqual([t['id'] for t in self.lib.tracks.tracks()['items']],['a'])
        self.assertEqual([a['id'] for a in self.lib.albums.albums()['items']],['a'])
        self.assertEqual(self.lib.tracks.tracks(favorite=True)['total'],0)
        self.assertEqual(self.lib.discovery.global_search('Song b','tracks')['total'],0)
        self.assertEqual(self.lib.collections.state()['favorites'],[])
        self.assertEqual(self.lib.collections.state()['album_favorites'],[])
        self.assertEqual([t['id'] for t in self.lib.playlists.get(self.playlist)['items']],['a'])
        self.assertEqual(self.lib.playlists.list()[0]['count'],1)
        self.assertEqual(self.lib.maintenance.unavailable_tracks()['total'],0)
        for operation in (lambda:self.lib.tracks.track('b'),lambda:self.lib.tracks.tracks(album='b'),lambda:self.lib.folders.folder(self.ids[1]),lambda:self.lib.scanner.start_scan(library_id=self.ids[1]),lambda:self.lib.scanner.start_scan(library_ids=self.ids)):
            with self.assertRaises(KeyError): operation()
        with patch.object(self.lib.scanner,'scan_files',return_value=iter(())) as walk:
            self.lib.scanner.scan(force=True)
            self.assertEqual([str(call.args[0]) for call in walk.call_args_list],[self.roots[0]['path']])
        with self.lib.database.connect() as c:
            self.assertEqual(c.execute("SELECT available FROM tracks WHERE id='b'").fetchone()[0],1)
            self.assertEqual(c.execute("SELECT count(*) FROM favorites WHERE track_id='b'").fetchone()[0],1)
            self.assertEqual(c.execute("SELECT count(*) FROM playlist_items WHERE track_id='b'").fetchone()[0],1)
        restarted=Library(self.lib.data,self.lib.settings.config_file)
        with self.assertRaises(KeyError): restarted.tracks.track('b')
        self.roots[1]['enabled']=True
        restarted.settings.patch_config({'libraries':self.roots})
        self.assertEqual(restarted.tracks.track('b')['available'],1)
        self.assertEqual(restarted.collections.state()['favorites'],['b'])
        self.assertEqual([t['id'] for t in restarted.playlists.get(self.playlist)['items']],['a','b'])

    def test_native_library_state(self):
        original=self.lib.settings.config_file.read_bytes() if self.lib.settings.config_file.exists() else None
        with self.lib.database.connect() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM library').fetchone()[0],2)
            self.assertNotIn('root',[r[1] for r in c.execute('PRAGMA table_info(tracks)')])
            self.assertFalse(c.execute("SELECT 1 FROM sqlite_master WHERE name IN ('accessible_tracks','disabled_library_roots','library_meta')").fetchone())
            self.roots[1]['enabled']=False
            self.lib.settings.patch_config({'libraries':self.roots})
            self.assertEqual([r[0] for r in c.execute('SELECT id FROM tracks WHERE library_id IN (SELECT id FROM library WHERE enabled=1) ORDER BY id')],['a'])
        self.assertEqual(self.lib.settings.config_file.read_bytes() if self.lib.settings.config_file.exists() else None,original)
        self.roots[0]['enabled']=False
        self.lib.settings.patch_config({'libraries':self.roots})
        self.assertEqual(self.lib.tracks.tracks()['total'],0)
        self.assertEqual(self.lib.albums.albums()['total'],0)
        self.assertEqual(self.lib.playlists.list()[0]['count'],0)
        with self.lib.database.connect() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM tracks WHERE available=1').fetchone()[0],2)
            self.assertEqual(c.execute('SELECT count(*) FROM playlist_items').fetchone()[0],2)
        self.roots[0]['enabled']=True
        self.roots[1]['enabled']=True
        self.lib.settings.patch_config({'libraries':self.roots})
        self.assertEqual(self.lib.tracks.tracks()['total'],2)

    def test_creation_and_removal_boundaries(self):
        old=self.lib.settings.config()['libraries'][0]['created_at']
        self.roots[0]['name']='Renamed'
        self.lib.settings.patch_config({'libraries':self.roots})
        self.assertEqual(self.lib.settings.config()['libraries'][0]['created_at'],old)
        self.lib.settings.patch_config({'libraries':self.roots[:1]})
        with self.assertRaises(KeyError): self.lib.tracks.track('b')
        self.assertEqual(self.lib.tracks.tracks()['total'],1)
        self.assertEqual(self.lib.maintenance.unavailable_tracks()['total'],1)
        with self.lib.database.connect() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM favorites WHERE track_id='b'").fetchone()[0],1)
        with self.assertRaises(ValueError): self.lib.settings.patch_config({'roots':[]})

    def test_membership_uses_persisted_libraries_and_not_input_ids(self):
        self.roots[1]['enabled']=False
        # Client-supplied IDs are not the source of identity.
        self.roots[0]['id']='ignored'
        result=self.lib.settings.patch_config({'libraries':self.roots})
        self.assertEqual([r['id'] for r in result['libraries']],self.ids)
        with self.lib.database.connect() as c:
            c.execute("DELETE FROM library WHERE id=?",(self.ids[0],))
        # Full scan must mark removed members without changing disabled members.
        self.lib.scanner.scan()
        with self.lib.database.connect() as c:
            self.assertEqual([tuple(r) for r in c.execute('SELECT id,available FROM tracks ORDER BY id')],[('a',0),('b',1)])
        self.lib.settings.patch_config({'libraries':[]})
        with self.lib.database.connect() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM tracks WHERE available=1').fetchone()[0],0)

    def test_reenable_offline_library(self):
        self.roots[1]['enabled']=False
        self.lib.settings.patch_config({'libraries':self.roots})
        Path(self.roots[1]['path']).rmdir()
        self.roots[1]['enabled']=True
        self.lib.settings.patch_config({'libraries':self.roots})
        self.assertEqual(self.lib.tracks.track('b')['available'],0)
        self.assertEqual(self.lib.tracks.tracks()['total'],1)

    def test_artist_merge_preview_counts_visible_index(self):
        with self.lib.database.connect() as c:
            c.execute("UPDATE tracks SET artist='Artist a',albumartist='Artist a' WHERE id='b'")
            self.lib.artists.rebuild(c,self.lib.artists.rules)
            identity=artist_repo.identity_by_name(c,'Artist a')[0]
        self.roots[1]['enabled']=False
        self.lib.settings.patch_config({'libraries':self.roots})
        with self.lib.database.connect() as c:
            row=artist_repo.get_identity(c,identity)
            self.assertEqual(artist_repo.merge_identity(c,row)['tracks'],1)

    def test_shared_album_and_genre_rebuild_only_affected_scope(self):
        from backend.metadata.repository import upsert_track, upsert_album
        with self.lib.database.connect() as c:
            c.execute("UPDATE tracks SET album_id='a',album='Shared',tags=? WHERE id='a'",(json.dumps([['GENRE','Pop']]),))
            c.execute("UPDATE tracks SET album_id='a',album='Shared',tags=? WHERE id='b'",(json.dumps([['GENRE','Rock']]),))
            upsert_album(c, 'a', {'genre': ['Pop']}, {'genre': 'tag'}, {})
            for tid, genre in [('a','Pop'),('b','Rock')]:
                upsert_track(c, tid, {'meta': {'genre': [genre]}, 'sources': {'genre': 'tag'}})
        self.assertEqual({r['id'] for r in self.lib.discovery.genres()},{'pop','rock'})
        self.roots[1]['enabled']=False
        self.lib.settings.patch_config({'libraries':self.roots})
        self.assertEqual(self.lib.albums.albums()['items'][0]['count'],1)
        self.assertEqual(self.lib.tracks.tracks(album='a')['effective_album_meta']['meta']['genre'],['Pop'])
        self.assertEqual({r['id'] for r in self.lib.discovery.genres()},{'pop'})
        restarted=Library(self.lib.data,self.lib.settings.config_file)
        self.assertEqual({r['id'] for r in restarted.discovery.genres()},{'pop'})
        self.roots[1]['enabled']=True
        restarted.settings.patch_config({'libraries':self.roots})
        self.assertEqual(restarted.albums.albums()['items'][0]['count'],2)
        self.assertEqual({r['id'] for r in restarted.discovery.genres()},{'pop','rock'})
    def test_scan_entry_validates_scope_without_http(self):
        scanner=self.lib.scanner
        for scope in ({'root':self.ids[0]}, {'force':1}, {'force':None},
                      {'library_id':None}, {'library_ids':None}, {'folder':None},
                      {'library_id':[]}, {'library_ids':'A'}, {'folder':[]},
                      {'library_id':self.ids[0],'library_ids':self.ids}):
            with self.subTest(scope=scope), self.assertRaises((TypeError,ValueError)):
                scanner.start_scan(**scope)
            self.assertFalse(self.lib.lock.locked())
        with patch('backend.library.scanner.threading.Thread') as worker:
            self.assertTrue(scanner.start_scan(force=True,library_id=self.ids[0],folder=''))
            try:
                self.assertEqual(worker.call_args.kwargs['kwargs'],dict(force=True,locked=True,library_id=self.ids[0],folder=''))
                worker.return_value.start.assert_called_once()
            finally: scanner._finish_scan('Scan complete')

    def test_normalized_new_root_scope(self):
        base=Path(self.tmp.name)
        for name in ('C','D','E'): (base/name).mkdir()
        self.roots[0]['name']='Renamed'
        self.roots.extend([{'name':n,'path':str(base/n),'enabled':n!='E'} for n in ('C','D','E')])
        result=self.lib.settings.patch_config({'libraries':self.roots})
        new=[ident(str(base/n)) for n in ('C','D')]
        self.assertEqual(result['new_library_ids'],new)
        self.assertEqual(self.lib.settings.patch_config({'libraries':self.roots})['new_library_ids'],[])
        for scope in ({'library_ids':[]},{'library_ids':new,'library_id':self.ids[0]},{'library_ids':new+new},{'library_ids':new,'folder':'x'}):
            with self.assertRaises(ValueError): self.lib.scanner.start_scan(**scope)
        with patch.object(self.lib.scanner,'scan_files',side_effect=lambda *_:iter(())) as walk:
            self.lib.scanner.scan(library_ids=new)
            self.assertEqual([str(call.args[0]) for call in walk.call_args_list],[str(base/'C'),str(base/'D')])
        self.assertEqual(self.lib.tracks.tracks()['total'],2)
