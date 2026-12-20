"""Music library record and orphan-media lifecycle."""
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from backend.library.service import Library
from backend.library.artists import repository as artist_repo
from backend.library.artists.rules import ArtistRules
from backend.metadata import album as album_meta, repository as meta_repo
from backend.collections.favorites import repository as favorites
from backend.metadata import track as track_meta
from backend.media import lyric_repository
from backend.collections.playlists import repository as playlist_repo


class MaintenanceTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.base=Path(temp.name); self.music=self.base/'music'; self.music.mkdir()
        self.lib=Library(self.base/'data',self.base/'config.json')
        self.lib.settings.set_config({'libraries':[{'path':str(self.music)}]})
        self.root=self.lib.settings.enabled_libraries()[0]['id']
        self.m=self.lib.library_maintenance

    def add(self,tid,album,artist='Singer',available=1,composer=None,cover='',title=None,disc=1,track=1,album_id=None):
        p=self.music/(tid+'.flac')
        if available: p.write_bytes(b'audio'); st=p.stat()
        tags=[['ARTIST',artist],['ALBUMARTIST',artist]]
        if composer: tags.append(['COMPOSER',composer])
        with self.lib.database.connect() as c:
            self.lib.indexer.index_track(c,dict(id=tid,library_id=self.root, rel=p.name,album_id=album_id or album,album=album,artist=artist,albumartist=artist,title=title or tid,disc=disc,track=track,codec='FLAC',available=available,tags=json.dumps(tags),cover=cover,size=st.st_size if available else 4,mtime=st.st_mtime_ns if available else 0))

    def mark_personal(self,track_id):
        self.lib.favorites.favorite(track_id,True)

    def person(self,name):
        with self.lib.database.connect() as c: return self.lib.artists.ensure(c,name)

    def test_last_album_merge_removes_old_data_without_preserve_option(self):
        self.add('a','old',available=0); self.add('b','new')
        with self.lib.database.connect() as c:
            album_meta.put(c,'old',{'description':'old'},{'description':'custom'},{'apple':{'id':'old'}})
            album_meta.put(c,'new',{'description':'new'},{'description':'custom'},{'apple':{'id':'new'}})
            favorites.insert_album(c,'old')
        p=self.lib.maintenance.merge_preview('a','b')
        self.assertEqual(p['source']['path'],str(self.music/'a.flac'))
        self.assertEqual(p['target']['path'],str(self.music/'b.flac'))
        self.assertTrue(Path(p['source']['path']).is_absolute())
        kwargs=dict(signature=p['signature'],metadata_preview=[p['source']['saved_track_meta'],p['target']['saved_track_meta']])
        with self.assertRaises(ValueError): self.lib.maintenance.merge_tracks('a','b',[None,None],album_choice='keep',**kwargs)
        self.lib.maintenance.merge_tracks('a','b',[None,None],album_choice='remove',**kwargs)
        with self.lib.database.connect() as c:
            self.assertIsNone(c.execute("SELECT 1 FROM album_meta WHERE album_id='old'").fetchone())
            self.assertIsNone(favorites.album_favorite(c,'old'))
            self.assertEqual(meta_repo.identifiers_for(c,'new'),{'apple':{'id':'new'}})
            self.assertEqual(meta_repo.get_meta(c,'new')['meta'],{'description':'new'})
        self.assertEqual(self.lib.maintenance.removal_preview()['orphan_albums'],[])

    def test_album_list_contains_only_unavailable_track_groups(self):
        self.add('offline-a','Album A',available=0,title='One')
        self.add('live-a','Album A',available=1,title='Two')
        self.add('offline-b','Album B',available=0)
        with self.lib.database.connect() as c:
            album_meta.put(c,'orphan-meta',{'description':'Saved'},{'description':'custom'},{'apple':{'id':'1'}})
            favorites.insert_album(c,'orphan-favorite')
            self.assertIsNone(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='source_album_moves'").fetchone())
        listing=self.m.albums()
        self.assertEqual(listing['counts'],{'all':2,'personal':0,'empty':2})
        rows={row['id']:row for row in listing['items']}
        self.assertEqual(rows['Album A']['unavailable_tracks'],1)
        self.assertEqual(rows['Album A']['available_tracks'],1)
        self.assertEqual(rows['Album B']['unavailable_tracks'],1)
        self.assertNotIn('orphan-meta',rows)
        self.assertNotIn('orphan-favorite',rows)

    def test_album_tree_search_personal_filter_and_unassigned_tracks(self):
        self.add('needle-a','Album A',available=0,title='Needle Song')
        self.add('empty-a','Album A',available=0,title='Other Song')
        self.add('other-b','Album B',available=0,title='Other Song')
        self.add('unassigned','Unassigned release',available=0,title='Unassigned Song')
        with self.lib.database.connect() as c:
            c.execute("UPDATE tracks SET album_id=NULL WHERE id='unassigned'")
            c.execute("UPDATE tracks SET search='needle song singer album a' WHERE id='needle-a'")
            c.execute("UPDATE tracks SET search='other song singer album a' WHERE id='empty-a'")
            c.execute("UPDATE tracks SET search='other song singer album b' WHERE id='other-b'")
            c.execute("UPDATE tracks SET search='unassigned song singer unassigned release' WHERE id='unassigned'")
            album_meta.put(c,'Album A',{'description':'Saved'},{'description':'custom'}, {})
        self.mark_personal('needle-a')
        search=self.m.albums(q='Needle')
        self.assertEqual([row['id'] for row in search['items']],['Album A'])
        self.assertEqual(search['counts'],{'all':1,'personal':1,'empty':0})
        self.assertEqual(search['unassigned']['total'],0)
        all_albums=self.m.albums()
        self.assertEqual(all_albums['counts'],{'all':2,'personal':1,'empty':1})
        personal=self.m.albums(personal='personal')
        self.assertEqual({row['id'] for row in personal['items']},{'Album A'})
        empty=self.m.albums(personal='empty')
        self.assertEqual({row['id'] for row in empty['items']},{'Album B'})
        self.assertEqual(self.m.album_tracks('Album A',personal='personal')['items'][0]['id'],'needle-a')
        self.assertEqual(self.m.album_tracks('Album A',personal='empty')['items'][0]['id'],'empty-a')
        unassigned=self.m.albums(q='Unassigned')
        self.assertEqual(unassigned['items'],[])
        self.assertEqual(unassigned['unassigned']['total'],1)
        self.assertEqual([row['id'] for row in self.m.unassigned_tracks(q='Unassigned')['items']],['unassigned'])

    def test_album_batch_preview_blocks_offline_source_tracks(self):
        self.add('offline-source','Old album',available=0,title='Song')
        self.add('available-target','New album',available=1,title='Song')
        self.mark_personal('offline-source')
        with patch('backend.library.tracks.maintenance.Path.is_dir',return_value=False):
            plan=self.m.album_transfer_preview('Old album','New album')
            self.assertEqual(plan['blocked'],1)
            self.assertIn('暂时离线',plan['pairs'][0]['blocked_reason'])
            self.assertFalse(plan['can_transfer'])
            with self.assertRaisesRegex(ValueError,'没有可以安全迁移的匹配曲目'):
                self.m.transfer_album_data('Old album','New album',plan['signature'],mappings=[],choices={})
        with self.lib.database.connect() as c:
            self.assertIsNotNone(c.execute("SELECT 1 FROM tracks WHERE id='offline-source'").fetchone())

    def test_album_without_personal_data_is_cleanup_only(self):
        self.add('old','Old album',available=0,title='Song',album_id='old')
        self.add('target','New album',available=1,title='Song',album_id='new')
        listing=self.m.albums()
        source=next(row for row in listing['items'] if row['id']=='old')
        self.assertFalse(source['has_personal_data'])
        self.assertEqual(source['personal_tracks'],0)
        with self.assertRaisesRegex(ValueError,'没有需要迁移的个人数据'):
            self.m.album_target_candidates('old')
        with self.assertRaisesRegex(ValueError,'没有需要迁移的个人数据'):
            self.m.album_transfer_preview('old','new')
        cleanup=self.lib.maintenance.removal_preview(['old'])
        self.assertEqual(cleanup['ids'],['old'])
        self.assertEqual(cleanup['personal'],0)

    def test_album_target_candidates_handle_sqlite_rows_when_track_positions_conflict(self):
        self.add('old','Album',available=0,title='Song',disc=1,track=1,album_id='old')
        self.add('new','Album',available=1,title='Song',disc=1,track=2,album_id='new')
        self.mark_personal('old')
        result=self.m.album_target_candidates('old')
        self.assertEqual(len(result['items']),1)
        self.assertEqual(result['items'][0]['matched_tracks'],0)
        self.assertEqual(result['items'][0]['positioned_matches'],0)

    def test_album_target_candidates_auto_match_unique_same_album_and_track_evidence(self):
        self.add('old-1','Album',available=0,title='One',disc=1,track=1,album_id='old')
        self.add('old-2','Album',available=0,title='Two',disc=1,track=2,album_id='old')
        self.add('new-1','Album',available=1,title='One',disc=1,track=1,album_id='new')
        self.add('new-2','Album',available=1,title='Two',disc=1,track=2,album_id='new')
        self.mark_personal('old-1')
        result=self.m.album_target_candidates('old')
        self.assertEqual(result['suggested_target_id'],'new')
        self.assertEqual(result['items'][0]['matched_tracks'],2)
        self.assertEqual(result['items'][0]['positioned_matches'],2)

    def test_album_target_candidates_discover_release_by_track_identity_even_when_album_tags_differ(self):
        self.add('old-1','Old title',artist='Album Artist',available=0,title='Song A',disc=1,track=1,album_id='old')
        self.add('old-2','Old title',artist='Album Artist',available=0,title='Song B',disc=1,track=2,album_id='old')
        self.add('new-1','New title',artist='Album Artist',available=1,title='Song A',disc=1,track=1,album_id='new')
        self.add('new-2','New title',artist='Album Artist',available=1,title='Song B',disc=1,track=2,album_id='new')
        self.mark_personal('old-1')
        result=self.m.album_target_candidates('old')
        self.assertEqual(result['suggested_target_id'],'new')
        self.assertEqual(result['items'][0]['matched_tracks'],2)
        self.assertFalse(result['items'][0]['album_identity_match'])

    def test_album_target_candidates_do_not_auto_choose_a_single_track_from_another_release(self):
        self.add('old','Original album',artist='Album Artist',available=0,title='Opening',disc=1,track=1,album_id='old')
        self.add('new','Compilation',artist='Album Artist',available=1,title='Opening',disc=1,track=1,album_id='compilation')
        self.mark_personal('old')
        result=self.m.album_target_candidates('old')
        self.assertIsNone(result['suggested_target_id'])
        self.assertEqual(result['items'][0]['id'],'compilation')
        self.assertEqual(result['items'][0]['matched_tracks'],1)

    def test_album_target_candidates_can_reuse_available_members_of_the_same_album(self):
        self.add('offline','Album',available=0,title='One',disc=1,track=1,album_id='same')
        self.add('available','Album',available=1,title='One',disc=1,track=1,album_id='same')
        self.mark_personal('offline')
        result=self.m.album_target_candidates('same')
        self.assertEqual(result['suggested_target_id'],'same')
        self.assertEqual(result['items'][0]['matched_tracks'],1)

    def test_album_merge_can_reconcile_unavailable_tracks_into_same_album(self):
        self.add('offline','Album',available=0,title='One',disc=1,track=1,album_id='same')
        self.add('available','Album',available=1,title='One',disc=1,track=1,album_id='same')
        self.mark_personal('offline')
        plan=self.m.album_transfer_preview('same','same')
        self.assertEqual(plan['matched'],1)
        result=self.m.transfer_album_data('same','same',plan['signature'],mappings=[],choices={})
        self.assertEqual(result['moved_tracks'],1)
        self.assertEqual(result['remaining_tracks'],1)
        with self.lib.database.connect() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM tracks WHERE album_id='same'").fetchone()[0],1)
            self.assertEqual(c.execute("SELECT id FROM tracks WHERE album_id='same'").fetchone()[0],'available')

    def test_album_target_candidates_do_not_choose_between_equally_matching_releases(self):
        self.add('old-1','Album',available=0,title='One',disc=1,track=1,album_id='old')
        self.add('new-a','Album',available=1,title='One',disc=1,track=1,album_id='new-a')
        self.add('new-b','Album',available=1,title='One',disc=1,track=1,album_id='new-b')
        self.mark_personal('old-1')
        result=self.m.album_target_candidates('old')
        self.assertIsNone(result['suggested_target_id'])
        self.assertEqual({row['id'] for row in result['items']},{'new-a','new-b'})
        self.assertTrue(all(row['matched_tracks']==1 for row in result['items']))

    def test_album_maintenance_exposes_source_and_target_library_paths(self):
        target_root=self.base/'music-two';target_root.mkdir()
        self.lib.settings.set_config({'libraries':[
            {'path':str(self.music),'name':'Source Music'},
            {'path':str(target_root),'name':'Target Music'}]})
        libraries={row['name']:row for row in self.lib.settings.config()['libraries']}
        source_dir=self.music/'Artist'/'Old Album';source_dir.mkdir(parents=True)
        target_dir=target_root/'Artist'/'New Album';target_dir.mkdir(parents=True)
        target_file=target_dir/'target.flac';target_file.write_bytes(b'audio')
        target_stat=target_file.stat()
        tags=json.dumps([['ARTIST','Singer'],['ALBUMARTIST','Singer']])
        with self.lib.database.connect() as c:
            self.lib.indexer.index_track(c,dict(id='source',library_id=libraries['Source Music']['id'],
                rel='Artist/Old Album/source.flac',album_id='old',album='Old Album',artist='Singer',albumartist='Singer',
                title='Song',disc=1,track=1,codec='FLAC',available=0,tags=tags,cover='',size=4,mtime=0))
            self.lib.indexer.index_track(c,dict(id='target',library_id=libraries['Target Music']['id'],
                rel='Artist/New Album/target.flac',album_id='new',album='New Album',artist='Singer',albumartist='Singer',
                title='Song',disc=1,track=1,codec='FLAC',available=1,tags=tags,cover='',
                size=target_stat.st_size,mtime=target_stat.st_mtime_ns))
            c.execute("UPDATE tracks SET search='song singer new album' WHERE id='target'")
        self.mark_personal('source')
        listing=self.m.albums()
        source=next(row for row in listing['items'] if row['id']=='old')
        self.assertEqual(source['locations'][0]['library_name'],'Source Music')
        self.assertEqual(source['locations'][0]['path'],str(source_dir))
        candidates=self.m.album_target_candidates('old')
        target=next(row for row in candidates['items'] if row['id']=='new')
        self.assertEqual(target['locations'][0]['library_name'],'Target Music')
        self.assertEqual(target['locations'][0]['path'],str(target_dir))
        manual=self.m.album_search_targets('New Album')
        self.assertEqual(manual['items'][0]['locations'][0]['path'],str(target_dir))
        plan=self.m.album_transfer_preview('old','new')
        self.assertEqual(plan['source']['locations'][0]['path'],str(source_dir))
        self.assertEqual(plan['target']['locations'][0]['path'],str(target_dir))
        self.assertEqual(plan['source']['personal_tracks'],1)

    def test_album_batch_merge_moves_tracks_personal_data_and_album_data_atomically(self):
        self.add('old-1','old',available=0,title='One',disc=1,track=1)
        self.add('old-2','old',available=0,title='Two',disc=1,track=2)
        self.add('new-1','new',available=1,title='One',disc=1,track=1)
        self.add('new-2','new',available=1,title='Two',disc=1,track=2)
        with self.lib.database.connect() as c:
            album_meta.put(c,'old',{'description':'Saved'},{'description':'custom'},{'mora':{'id':'old'}})
            album_meta.put(c,'new',{}, {}, {'qobuz':{'id':'new'}})
            c.execute("INSERT INTO album_favorites(album_id,added) VALUES('old','2020-01-01')")
            c.execute("INSERT INTO album_favorites(album_id,added) VALUES('new','2021-01-01')")
            track_meta.put(c,'old-1',{'meta':{'composer':['Composer']},'sources':{'composer':'custom'}})
            lyric_repository.upsert_offset(c,'old-1',120)
        self.lib.favorites.favorite('old-1',True)
        playlist=self.lib.playlists.create_playlist('Keep references')
        self.lib.playlists.add_items(playlist['id'],['old-1'])
        listing=self.m.albums()
        self.assertEqual(listing['total'],1)
        self.assertEqual(listing['items'][0]['id'],'old')
        plan=self.m.album_transfer_preview('old','new')
        self.assertEqual(plan['matched'],2)
        self.assertEqual(plan['remaining'],0)
        self.assertEqual(len(plan['pairs']),2)
        result=self.m.transfer_album_data('old','new',plan['signature'],mappings=[],choices={})
        self.assertEqual(result['moved_tracks'],2)
        self.assertTrue(result['album_data_transferred'])
        with self.lib.database.connect() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM tracks WHERE album_id='old'").fetchone()[0],0)
            self.assertEqual(c.execute("SELECT count(*) FROM tracks WHERE album_id='new' AND available=1").fetchone()[0],2)
            self.assertEqual(meta_repo.saved(c,'new-1')['meta'],{'composer':['Composer']})
            self.assertEqual(lyric_repository.offset_row(c,'new-1')[0],120)
            self.assertIsNone(lyric_repository.offset_row(c,'old-1'))
            self.assertEqual(playlist_repo.track_ids(c,playlist['id']),{'new-1'})
            self.assertTrue(favorites.is_favorite(c,'new-1'))
            self.assertFalse(favorites.is_favorite(c,'old-1'))
            self.assertEqual(meta_repo.get_meta(c,'new')['meta'],{'description':'Saved'})
            self.assertEqual(meta_repo.identifiers_for(c,'new'),{'mora':{'id':'old'},'qobuz':{'id':'new'}})
            self.assertEqual(favorites.album_favorite(c,'new'),'2020-01-01')
            self.assertIsNone(favorites.album_favorite(c,'old'))

    def test_partial_album_merge_keeps_source_album_data_until_all_members_move(self):
        self.add('offline','old',available=0,title='One',track=1)
        self.add('still-live','old',available=1,title='Extra',track=2)
        self.add('target','new',available=1,title='One',track=1)
        with self.lib.database.connect() as c:
            album_meta.put(c,'old',{'description':'Keep'},{'description':'custom'},{})
            favorites.insert_album(c,'old')
        plan=self.m.album_transfer_preview('old','new')
        self.assertEqual(plan['matched'],1)
        self.assertEqual(plan['remaining'],1)
        result=self.m.transfer_album_data('old','new',plan['signature'],mappings=[],choices={})
        self.assertEqual(result['moved_tracks'],1)
        self.assertEqual(result['remaining_tracks'],1)
        self.assertFalse(result['album_data_transferred'])
        with self.lib.database.connect() as c:
            self.assertEqual(meta_repo.get_meta(c,'old')['meta'],{'description':'Keep'})
            self.assertIsNotNone(favorites.album_favorite(c,'old'))
            self.assertIsNotNone(c.execute("SELECT 1 FROM tracks WHERE id='still-live'").fetchone())

    def test_album_batch_merge_requires_and_applies_track_and_album_conflict_choices(self):
        self.add('old','old',available=0,title='Song',track=1)
        self.add('new','new',available=1,title='Song',track=1)
        with self.lib.database.connect() as c:
            track_meta.put(c,'old',{'meta':{'composer':['Source']},'sources':{'composer':'custom'}})
            track_meta.put(c,'new',{'meta':{'composer':['Target']},'sources':{'composer':'custom'}})
            lyric_repository.upsert_offset(c,'old',100)
            lyric_repository.upsert_offset(c,'new',200)
            album_meta.put(c,'old',{'description':'Source'},{'description':'custom'},{'apple':{'id':'source'}})
            album_meta.put(c,'new',{'description':'Target'},{'description':'custom'},{'apple':{'id':'target'}})
        plan=self.m.album_transfer_preview('old','new')
        self.assertEqual(plan['pairs'][0]['metadata_conflicts'],['composer'])
        self.assertTrue(plan['pairs'][0]['offset_conflict'])
        self.assertEqual(plan['album_plan']['conflicts'],['description'])
        self.assertNotIn('identifier',json.dumps(plan))
        with self.assertRaises(ValueError):
            self.m.transfer_album_data('old','new',plan['signature'],mappings=[],choices={})
        result=self.m.transfer_album_data('old','new',plan['signature'],metadata_choice='target',
            mappings=[],choices={'old':{'metadata_choice':'source','offset_choice':'source'}})
        self.assertTrue(result['album_data_transferred'])
        with self.lib.database.connect() as c:
            self.assertEqual(meta_repo.saved(c,'new')['meta'],{'composer':['Source']})
            self.assertEqual(lyric_repository.offset_row(c,'new')[0],100)
            self.assertEqual(meta_repo.get_meta(c,'new')['meta'],{'description':'Target'})
            self.assertEqual(meta_repo.identifiers_for(c,'new'),{'apple':{'id':'target'}})

    def test_album_batch_merge_rolls_back_all_pairs_on_failure(self):
        self.add('old-1','old',available=0,title='One',track=1)
        self.add('old-2','old',available=0,title='Two',track=2)
        self.add('new-1','new',available=1,title='One',track=1)
        self.add('new-2','new',available=1,title='Two',track=2)
        self.mark_personal('old-1')
        plan=self.m.album_transfer_preview('old','new')
        with patch('backend.library.tracks.maintenance.track_meta.transfer',side_effect=RuntimeError('rollback')):
            with self.assertRaisesRegex(RuntimeError,'rollback'):
                self.m.transfer_album_data('old','new',plan['signature'],mappings=[],choices={})
        with self.lib.database.connect() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM tracks WHERE album_id='old'").fetchone()[0],2)
            self.assertEqual(c.execute("SELECT count(*) FROM tracks WHERE album_id='new'").fetchone()[0],2)

    def test_standard_removal_ignores_product_associations(self):
        self.add('a','old',available=0)
        with self.lib.database.connect() as c: album_meta.put(c,'old',{}, {},{'apple':{'id':'1'}})
        counts={'all':1,'personal':0,'empty':1}
        self.assertEqual(self.lib.maintenance.unavailable_tracks()['counts'],counts)
        self.assertEqual(self.m.albums()['counts'],counts)
        self.assertNotIn('identifier', json.dumps(self.m.albums()))
        self.assertEqual(self.m.albums(personal='personal')['total'],0)
        p=self.lib.maintenance.removal_preview(['a'])
        self.assertNotIn('identifiers',p['albums'][0]);self.assertEqual(p['personal'],0)
        with self.lib.database.connect() as c: album_meta.put(c,'old',{}, {},{'apple':{'id':'2'}})
        self.assertEqual(self.lib.maintenance.removal_preview(['a'])['signature'],p['signature'])
        self.lib.maintenance.remove_unavailable(p['ids'],p['safe_only'],p['personal'],p['signature'])
        with self.lib.database.connect() as c: self.assertEqual(meta_repo.identifiers_for(c,'old'),{})

    def test_orphan_album_recheck_and_opaque_cleanup(self):
        self.add('offline','offline',available=0)
        (self.music/'offline.flac').write_bytes(b'present')
        with self.lib.database.connect() as c:
            for aid in ('old','offline','association'):
                album_meta.put(c,aid,{'description':'saved'} if aid!='association' else {},{}, {'apple':{'id':aid}})
            favorites.insert_album(c,'favorite-only')
        maintenance=self.lib.maintenance
        p=maintenance.removal_preview();self.assertEqual(len(p['orphan_albums']),3)
        self.assertEqual(maintenance.removal_preview(['offline'])['orphan_albums'],[])
        self.assertTrue(all('identifiers' not in a for a in p['orphan_albums']))
        self.add('restored','old')
        with self.assertRaises(ValueError): maintenance.remove_unavailable(p['ids'],p['safe_only'],p['personal'],p['signature'])
        p=maintenance.removal_preview();self.assertEqual(len(p['orphan_albums']),2)
        self.assertEqual(maintenance.remove_unavailable(p['ids'],p['safe_only'],p['personal'],p['signature']),{'removed':0,'albums_removed':2})
        with self.lib.database.connect() as c:
            self.assertEqual(meta_repo.identifiers_for(c,'association'),{})
            self.assertIsNone(favorites.album_favorite(c,'favorite-only'))
            for aid in ('old','offline'): self.assertEqual(meta_repo.get_meta(c,aid)['meta'],{'description':'saved'})

    def test_global_track_cleanup_includes_orphans_atomically_but_selected_removal_does_not(self):
        self.add('a','old',available=0);self.add('b','other',available=0)
        with self.lib.database.connect() as c:
            album_meta.put(c,'orphan',{'description':'saved'},{},{})
            favorites.insert_album(c,'orphan')
        maintenance=self.lib.maintenance
        selected=maintenance.removal_preview(['a'])
        self.assertEqual(selected['orphan_albums'],[])
        self.assertEqual(maintenance.remove_unavailable(selected['ids'],False,selected['personal'],selected['signature']),{'removed':1,'albums_removed':0})
        plan=maintenance.removal_preview()
        self.assertEqual(plan['ids'],['b']);self.assertEqual([a['id'] for a in plan['orphan_albums']],['orphan'])
        with patch.object(meta_repo,'delete_albums',side_effect=RuntimeError('rollback')):
            with self.assertRaises(RuntimeError): maintenance.remove_unavailable(plan['ids'],True,plan['personal'],plan['signature'])
        self.assertEqual(maintenance.removal_preview()['signature'],plan['signature'])
        self.assertEqual(maintenance.remove_unavailable(plan['ids'],True,plan['personal'],plan['signature']),{'removed':1,'albums_removed':1})
        self.assertEqual(maintenance.removal_preview()['orphan_albums'],[])

    def test_people_protect_all_roles_aliases_and_personal_data(self):
        self.add('a','live',composer='Live Composer');self.add('b','offline','Offline Singer',available=0,composer='Offline Composer')
        old=self.person('Offline Composer');alias=self.person('Alias');pinned=self.person('Pinned');clean=self.person('Unused')
        self.lib.artists.rules=ArtistRules({'aliases':{'Alias':'Singer'}})
        self.lib.artists.set_pin(pinned,True,role='composer')
        rows={r['name']:r for r in self.m.people()['items']}
        self.assertNotIn('Singer',rows);self.assertNotIn('Offline Singer',rows);self.assertNotIn('Live Composer',rows)
        self.assertEqual(rows['Offline Composer']['protected_reason'],'track');self.assertEqual(rows['Alias']['protected_reason'],'alias')
        self.assertTrue(rows['Pinned']['personal']);self.assertFalse(rows['Unused']['personal'])
        self.assertEqual(self.m.people_preview()['ids'],[clean])
        for identity in (old,alias):
            with self.assertRaises(ValueError): self.m.people_preview([identity])
        plan=self.m.people_preview([clean]);self.lib.artists.set_pin(clean,True)
        with self.assertRaises(ValueError):self.m.remove_people(plan['ids'],plan['signature'])
        plan=self.m.people_preview([clean]);self.m.remove_people(plan['ids'],plan['signature'])
        # Deleted highest IDs are not reused, even when reopening the database.
        lib=Library(self.base/'data',self.base/'config.json')
        with lib.database.connect() as c: new=lib.artists.ensure(c,'New identity')
        self.assertGreater(new,clean)

    def test_shared_artwork_and_transaction_failure(self):
        a,b=self.person('A'),self.person('B')
        raw=io.BytesIO();Image.new('RGB',(8,8),'red').save(raw,'PNG')
        for aid in (a,b):self.lib.artist_artwork.replace(aid,raw.getvalue(),'cover.png')
        original=self.lib.artist_artwork.original(a)[0]
        p=self.m.people_preview([a])
        with patch.object(artist_repo,'remove_identities',side_effect=RuntimeError('rollback')):
            with self.assertRaises(RuntimeError):self.m.remove_people(p['ids'],p['signature'])
        self.assertTrue(original.exists());self.assertIn(a,self.m.people_preview([a])['ids'])
        self.m.remove_people(p['ids'],p['signature']);self.assertTrue(original.exists())
        p=self.m.people_preview([b]);self.m.remove_people(p['ids'],p['signature']);self.assertFalse(original.exists())

    def test_media_cleanup_preserves_live_and_unavailable_references(self):
        live='a'*64; offline='b'*64; orphan='c'*64
        self.add('a','a',cover=live);self.add('b','b',available=0,cover=offline)
        for key in (live,offline,orphan):(self.lib.art/(key+'.jpg')).write_bytes(b'img')
        outside=self.base/'outside';outside.write_bytes(b'keep')
        (self.lib.art/('f'*64+'.jpg')).symlink_to(outside)
        (self.lib.art/'unrelated.txt').write_bytes(b'keep')
        artwork=self.lib.artist_artwork.directory/('d'*64);artwork.mkdir();(artwork/'original.png').write_bytes(b'old')
        wave=self.lib.waveforms.root;wave.mkdir(parents=True)
        def wave_path(t):return wave/(hashlib.sha256(t.encode()).hexdigest()+'.json')
        for t in ('a','b','deleted'):wave_path(t).write_bytes(b'wave')
        self.assertEqual(self.m.cache_status(),{'artwork':{'count':1,'bytes':3},'cover':{'count':1,'bytes':3},'waveform':{'count':1,'bytes':4}})
        with self.lib.waveforms.lock:
            with self.assertRaises(ValueError): self.m.clean_cache(['waveform'])
        r=self.m.clean_cache(['cover','waveform']);self.assertEqual(r['removed']['cover']['bytes'],3);self.assertEqual(r['removed']['waveform']['count'],1);self.assertEqual(r['errors'],[])
        self.assertTrue(artwork.exists());self.m.clean_cache(['artwork']);self.assertFalse(artwork.exists())
        for key in (live,offline):self.assertTrue((self.lib.art/(key+'.jpg')).exists())
        for t in ('a','b'):self.assertTrue(wave_path(t).exists())
        self.assertEqual(outside.read_bytes(),b'keep');self.assertTrue((self.lib.art/'unrelated.txt').exists());self.assertTrue((self.lib.art/('f'*64+'.jpg')).is_symlink())
        self.assertTrue(all(v['count']==0 for v in self.m.cache_status().values()))
