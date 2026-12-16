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


class MaintenanceTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.base=Path(temp.name); self.music=self.base/'music'; self.music.mkdir()
        self.lib=Library(self.base/'data',self.base/'config.json')
        self.lib.settings.set_config({'libraries':[{'path':str(self.music)}]})
        self.root=self.lib.settings.enabled_libraries()[0]['id']
        self.m=self.lib.library_maintenance

    def add(self,tid,album,artist='Singer',available=1,composer=None,cover=''):
        p=self.music/(tid+'.flac')
        if available: p.write_bytes(b'audio'); st=p.stat()
        tags=[['ARTIST',artist],['ALBUMARTIST',artist]]
        if composer: tags.append(['COMPOSER',composer])
        with self.lib.database.connect() as c:
            self.lib.indexer.index_track(c,dict(id=tid,library_id=self.root, rel=p.name,album_id=album,album=album,artist=artist,albumartist=artist,title=tid,codec='FLAC',available=available,tags=json.dumps(tags),cover=cover,size=st.st_size if available else 4,mtime=st.st_mtime_ns if available else 0))

    def person(self,name):
        with self.lib.database.connect() as c: return self.lib.artists.ensure(c,name)

    def test_last_album_merge_removes_old_data_without_preserve_option(self):
        self.add('a','old',available=0); self.add('b','new')
        with self.lib.database.connect() as c:
            album_meta.put(c,'old',{'description':'old'},{'description':'custom'},{'apple':{'id':'old'}})
            album_meta.put(c,'new',{'description':'new'},{'description':'custom'},{'apple':{'id':'new'}})
            favorites.insert_album(c,'old')
        p=self.lib.maintenance.merge_preview('a','b')
        kwargs=dict(signature=p['signature'],metadata_preview=[p['source']['saved_track_meta'],p['target']['saved_track_meta']])
        with self.assertRaises(ValueError): self.lib.maintenance.merge_tracks('a','b',[None,None],album_choice='keep',**kwargs)
        self.lib.maintenance.merge_tracks('a','b',[None,None],album_choice='remove',**kwargs)
        with self.lib.database.connect() as c:
            self.assertIsNone(c.execute("SELECT 1 FROM album_meta WHERE album_id='old'").fetchone())
            self.assertIsNone(favorites.album_favorite(c,'old'))
            self.assertEqual(meta_repo.identifiers_for(c,'new'),{'apple':{'id':'new'}})
            self.assertEqual(meta_repo.get_meta(c,'new')['meta'],{'description':'new'})
        self.assertEqual(self.lib.maintenance.removal_preview()['orphan_albums'],[])

    def test_standard_removal_ignores_product_associations(self):
        self.add('a','old',available=0)
        with self.lib.database.connect() as c: album_meta.put(c,'old',{}, {},{'apple':{'id':'1'}})
        self.assertEqual(self.lib.maintenance.unavailable_tracks()['counts'],{'all':1,'personal':0,'empty':1})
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
