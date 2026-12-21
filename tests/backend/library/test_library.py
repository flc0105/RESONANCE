from listening_fixture import legacy_play, segment
import tempfile, unittest, shutil, subprocess, hashlib, io, os, unicodedata
from pathlib import Path
from mutagen.flac import FLAC, Picture
from PIL import Image
from backend.library.service import Library
from backend.library.paths import safe_path
from backend.collections.errors import DuplicatePlaylistTrack
from backend.core.identity import ident
from backend.media.lyrics import parse_lrc, resolve

@unittest.skipUnless(shutil.which('ffmpeg'),'ffmpeg needed for synthetic fixture')
class LibraryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(); cls.base=Path(cls.tmp.name); cls.music=cls.base/'Music'; cls.music.mkdir(); cls.lyrics=cls.base/'Lyrics'; cls.lyrics.mkdir()
        cls.album=cls.music/'Japanese'/'Artist'/'Record [mora]'; cls.album.mkdir(parents=True)
        cls.file=cls.album/'01.flac'; subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=frequency=440:duration=2:sample_rate=96000','-ac','2','-c:a','flac','-sample_fmt','s32','-bits_per_raw_sample','24',str(cls.file)],check=True)
        a=FLAC(cls.file); a.tags[:]=[('TITLE','晴る'),('ARTIST','ヨルシカ'),('ALBUM','試験盤'),('ALBUMARTIST','ヨルシカ'),('TRACKNUMBER','1'),('DISCNUMBER','1'),('DATE','2024'),('X-Custom','A'),('X-Custom','B'),('Source','mora')]
        im=Image.new('RGB',(100,100),'purple'); b=io.BytesIO(); im.save(b,format='PNG'); pic=Picture();pic.type=3;pic.mime='image/png';pic.width=100;pic.height=100;pic.depth=24;pic.data=b.getvalue();a.add_picture(pic);a.save()
        cls.digest=hashlib.sha256(cls.file.read_bytes()).hexdigest()
        (cls.album/'01.lrc').write_text('[00:00.20]原文\n[00:00.20]译文\n[00:01.00]次の行\n[00:01.00]下一行',encoding='utf-8')
        (cls.lyrics/'ヨルシカ - 晴る.lrc').write_text('[00:00.50]外置\n[00:00.50]external',encoding='utf-8')
    @classmethod
    def tearDownClass(cls): cls.tmp.cleanup()
    def setUp(self):
        self.work=tempfile.TemporaryDirectory(); self.addCleanup(self.work.cleanup)
        self.lib=Library(Path(self.work.name)/'data',Path(self.work.name)/'config.json'); self.lib.settings.set_config({'libraries':[{'name':'Music','path':str(self.music)}],'lyrics':{'directory':str(self.lyrics),'priority':['sidecar_lrc','directory_lrc','tag','metadata']}});self.lib.scanner.scan()
        self.track=self.lib.tracks.tracks()['items'][0]
    def merge_fixture(self):
        music=Path(self.work.name)/'merge';music.mkdir()
        for name in ('old.flac','new.flac','copy.flac'): shutil.copy2(self.file,music/name)
        self.lib.settings.set_config({'libraries':[{'name':'Merge','path':str(music)}]});self.lib.scanner.scan()
        tracks={t['rel']:t['id'] for t in self.lib.tracks.tracks()['items']}
        return music,tracks['old.flac'],tracks['new.flac'],tracks['copy.flac']

    def test_manual_merge_preserves_personal_data_and_live_copies(self):
        import uuid
        from backend.media.lyrics import save_lyric_offset, lyric_offset
        music,a,b,d=self.merge_fixture()
        for id in (a,b):
            self.lib.favorites.favorite(id,True)
            legacy_play(self.lib,id,2)
        p=self.lib.playlists.create_playlist('both')['id'];q=self.lib.playlists.create_playlist('old only')['id']
        self.lib.playlists.add_items(p,[a,d,b]);self.lib.playlists.add_items(q,[a])
        with self.lib.database.connect() as c:
            c.execute("UPDATE favorites SET added='2020-01-01' WHERE track_id=?",(a,))
            c.execute('UPDATE tracks SET added_at=100 WHERE id=?',(a,))
            c.execute('UPDATE tracks SET added_at=200 WHERE id=?',(b,))
        save_lyric_offset(self.lib,a,200);save_lyric_offset(self.lib,b,-100)
        before=self.lib.playlists.get(p)['items'][0]['item_id'];target=self.lib.tracks.track(b)
        (music/'old.flac').unlink();self.lib.scanner.scan()
        self.assertIn(a,[t['id'] for t in self.lib.maintenance.unavailable_tracks()['items']])
        self.assertEqual({t['id'] for t in self.lib.tracks.related_tracks(a)},{b,d})
        preview=self.lib.maintenance.merge_preview(a,b)
        self.assertEqual(preview['source']['plays'],1);self.assertEqual(preview['target']['offset_ms'],-100)
        with self.assertRaises(ValueError):self.lib.maintenance.merge_tracks(a,b,[200,-100],signature=preview['signature'])
        with self.assertRaises(ValueError):self.lib.maintenance.merge_tracks(a,b,[200,0],'source',signature=preview['signature'])
        sub=self.lib.events.subscribe();self.addCleanup(sub.close)
        result=self.lib.maintenance.merge_tracks(a,b,[200,-100],'source',signature=preview['signature'])
        self.assertEqual(result['id'],b);self.assertEqual(result['plays'],2)
        self.assertEqual(lyric_offset(self.lib,b),200)
        self.assertEqual(self.lib.collections.state()['favorites'],[b])
        self.assertEqual([t['id'] for t in self.lib.playlists.get(p)['items']],[b,d])
        self.assertEqual(self.lib.playlists.get(p)['items'][0]['item_id'],before)
        self.assertEqual(self.lib.playlists.get(q)['items'][0]['id'],b)
        self.assertEqual(self.lib.tracks.track(b),dict(target,added_at=100));self.assertEqual(self.lib.tracks.track(d)['available'],1)
        self.assertEqual(self.lib.tracks.related_tracks(b)[0]['id'],d)
        self.assertTrue(any('collection.changed' in frame for frame in sub.wait(0)))
        with self.assertRaises(KeyError):self.lib.tracks.track(a)
        with self.lib.database.connect() as c:
            for table in ('favorites','play_events','playlist_items','lyric_offsets','track_artists'):
                self.assertEqual(c.execute(f'SELECT count(*) FROM {table} WHERE track_id=?',(a,)).fetchone()[0],0)
            self.assertEqual(c.execute('SELECT added FROM favorites WHERE track_id=?',(b,)).fetchone()[0],'2020-01-01')
        for name in ('new.flac','copy.flac'):self.assertEqual(hashlib.sha256((music/name).read_bytes()).hexdigest(),self.digest)
        with self.assertRaises(KeyError):self.lib.favorites.favorite(a,True)
        with self.assertRaises(KeyError):save_lyric_offset(self.lib,a,100)

    def test_manual_merge_rejects_live_stale_and_rolls_back(self):
        import sqlite3
        music,a,b,d=self.merge_fixture();self.lib.favorites.favorite(a,True)
        with self.assertRaises(ValueError):self.lib.maintenance.merge_preview(a,b)
        with self.lib.database.connect() as c:c.execute('UPDATE tracks SET available=0 WHERE id=?',(a,))
        with self.assertRaises(ValueError):self.lib.maintenance.merge_tracks(a,b,[None,None])
        moved=music.with_name('offline');music.rename(moved)
        try:
            with self.assertRaises(ValueError):self.lib.maintenance.merge_preview(a,b)
        finally:moved.rename(music)
        (music/'old.flac').unlink()
        with self.assertRaises(ValueError):self.lib.maintenance.merge_tracks(a,a,[None,None])
        with self.lib.lock:
            with self.assertRaises(ValueError):self.lib.maintenance.merge_tracks(a,b,[None,None])
        original=(music/'new.flac').stat();os.utime(music/'new.flac',ns=(original.st_atime_ns,original.st_mtime_ns+1000000000))
        with self.assertRaises(ValueError):self.lib.maintenance.merge_preview(a,b)
        os.utime(music/'new.flac',ns=(original.st_atime_ns,original.st_mtime_ns))
        with self.lib.database.connect() as c:c.execute("CREATE TRIGGER block_merge BEFORE DELETE ON tracks BEGIN SELECT RAISE(ABORT,'test rollback'); END")
        with self.assertRaises(sqlite3.IntegrityError):self.lib.maintenance.merge_tracks(a,b,[None,None],signature=self.lib.maintenance.merge_preview(a,b)['signature'])
        self.assertEqual(self.lib.collections.state()['favorites'],[a]);self.assertEqual(self.lib.tracks.track(a)['available'],0)
        self.assertFalse(self.lib.lock.locked())
        with self.lib.database.connect() as c:c.execute('DROP TRIGGER block_merge')
        self.lib.maintenance.merge_tracks(a,b,[None,None],signature=self.lib.maintenance.merge_preview(a,b)['signature']);self.assertEqual(self.lib.collections.state()['favorites'],[b])

    def test_manual_merge_same_file_path_alias_after_scan(self):
        from unittest.mock import patch
        from backend.media.lyrics import save_lyric_offset, lyric_offset
        music,a,b,d=self.merge_fixture()
        self.lib.favorites.favorite(a,True)
        playlist=self.lib.playlists.create_playlist('alias')['id'];self.lib.playlists.add_items(playlist,[a])
        save_lyric_offset(self.lib,a,135)
        # Simulate a case spelling change on an insensitive filesystem: the
        # enumerated name changes, but the old spelling still resolves.
        renamed=music/'OLD.flac';(music/'old.flac').rename(renamed)
        self.lib.scanner.scan();self.lib.scanner.scan(True)
        new=next(t['id'] for t in self.lib.tracks.tracks()['items'] if t['rel']=='OLD.flac')
        self.assertEqual(self.lib.tracks.track(a)['available'],0)
        original_path=self.lib.settings.path
        def path(t): return renamed if t['id']==a else original_path(t)
        with patch.object(self.lib.settings,'path',side_effect=path):
            preview=self.lib.maintenance.merge_preview(a)
            self.assertEqual([t['id'] for t in preview['same_file_targets']],[new])
            self.assertEqual(preview['same_file_targets'][0]['path'],str(music/'OLD.flac'))
            self.assertTrue(Path(preview['same_file_targets'][0]['path']).is_absolute())
            self.assertIsNone(preview['target'])
            with self.assertRaises(ValueError):self.lib.maintenance.merge_preview(a,b)
            with self.assertRaises(ValueError):self.lib.maintenance.merge_tracks(a,d,[135,None])
            self.assertEqual(self.lib.maintenance.merge_preview(a,new)['target']['id'],new)
            self.lib.maintenance.merge_tracks(a,new,[135,None],signature=self.lib.maintenance.merge_preview(a,new)['signature'])
        self.assertEqual(self.lib.playlists.get(playlist)['items'][0]['id'],new)
        self.assertEqual(self.lib.collections.state()['favorites'],[new])
        self.assertEqual(lyric_offset(self.lib,new),135)
        self.assertEqual(renamed.read_bytes(),self.file.read_bytes())
        with self.assertRaises(KeyError):self.lib.tracks.track(a)

    def test_same_spelling_different_file_remains_protected(self):
        from unittest.mock import patch
        music,a,b,d=self.merge_fixture()
        other=music/'OTHER.flac';shutil.copy2(self.file,other)
        self.lib.scanner.scan()
        # The stale relative path may match a candidate's normalized spelling,
        # but must never bypass protection if it resolves to a different inode.
        with self.lib.database.connect() as c:
            c.execute("UPDATE tracks SET rel='other.flac',available=0 WHERE id=?",(a,))
        new=next(t['id'] for t in self.lib.tracks.tracks()['items'] if t['rel']=='OTHER.flac')
        original_path=self.lib.settings.path
        def path(t): return music/'old.flac' if t['id']==a else original_path(t)
        with patch.object(self.lib.settings,'path',side_effect=path):
            with self.assertRaisesRegex(ValueError,'没有对应的可用索引'):self.lib.maintenance.merge_preview(a)
            with self.assertRaises(ValueError):self.lib.maintenance.merge_tracks(a,new,[None,None])
        self.assertEqual(self.lib.tracks.track(a)['available'],0)
        self.assertEqual((music/'old.flac').read_bytes(),other.read_bytes())

    def test_unicode_path_alias_after_scan(self):
        from unittest.mock import patch
        music=Path(self.work.name)/'unicode';music.mkdir()
        original=music/'が.flac';shutil.copy2(self.file,original)
        self.lib.settings.set_config({'libraries':[{'path':str(music)}]});self.lib.scanner.scan()
        new=self.lib.tracks.tracks()['items'][0]['id']
        # Seed the previous spelling independently of the host filesystem's
        # enumeration normalization, which differs between APFS and HFS+.
        with self.lib.database.connect() as c:
            stale=dict(c.execute('SELECT * FROM tracks WHERE id=?',(new,)).fetchone())
            rel=stale['rel'];alternate=unicodedata.normalize('NFD',rel)
            if alternate==rel: alternate=unicodedata.normalize('NFC',rel)
            self.assertNotEqual(rel,alternate)
            old=ident(stale['library_id'],alternate)
            stale.update(id=old,rel=alternate,available=0)
            self.lib.indexer.index_track(c,stale)
        self.lib.scanner.scan(True)
        self.assertEqual(self.lib.tracks.track(old)['available'],0)
        original_path=self.lib.settings.path
        actual=music/rel
        with patch.object(self.lib.settings,'path',side_effect=lambda t:actual if t['id']==old else original_path(t)):
            self.assertEqual([t['id'] for t in self.lib.maintenance.merge_preview(old)['same_file_targets']],[new])
            self.lib.maintenance.merge_tracks(old,new,[None,None],signature=self.lib.maintenance.merge_preview(old,new)['signature'])
        self.assertEqual(self.lib.tracks.track(new)['available'],1)
        with self.assertRaises(KeyError):self.lib.tracks.track(old)

    def test_present_unindexed_file_reports_scan_problem(self):
        music,a,b,d=self.merge_fixture()
        (music/'old.flac').write_bytes(b'not a FLAC')
        self.lib.scanner.scan(True)
        self.assertEqual(self.lib.tracks.track(a)['available'],0)
        self.assertTrue(any('old.flac' in e for e in self.lib.scanner.scan_status()['errors']))
        with self.assertRaisesRegex(ValueError,'没有对应的可用索引'):
            self.lib.maintenance.merge_preview(a)
        with self.assertRaises(ValueError):self.lib.maintenance.merge_tracks(a,b,[None,None])
        self.assertEqual((music/'old.flac').read_bytes(),b'not a FLAC')

    def test_manual_merge_from_offline_or_removed_root(self):
        base=Path(self.work.name);oldroot=base/'old-root';newroot=base/'new-root'
        oldroot.mkdir();newroot.mkdir()
        shutil.copy2(self.file,oldroot/'old.flac');shutil.copy2(self.file,newroot/'new.flac')
        roots=[{'name':'Old','path':str(oldroot)},{'name':'New','path':str(newroot)}]
        self.lib.settings.set_config({'libraries':roots});self.lib.scanner.scan()
        tracks={t['rel']:t['id'] for t in self.lib.tracks.tracks()['items']};a,b=tracks['old.flac'],tracks['new.flac']
        self.lib.favorites.favorite(a,True)
        oldroot.rename(base/'unmounted');self.lib.scanner.scan()
        self.assertEqual(self.lib.maintenance.merge_preview(a,b)['target']['id'],b)
        self.lib.settings.set_config({'libraries':roots[1:]})
        self.assertEqual(self.lib.maintenance.merge_preview(a,b)['target']['id'],b)
        self.lib.maintenance.merge_tracks(a,b,[None,None],signature=self.lib.maintenance.merge_preview(a,b)['signature']);self.assertEqual(self.lib.collections.state()['favorites'],[b])
        self.assertEqual((base/'unmounted'/'old.flac').read_bytes(),(newroot/'new.flac').read_bytes())
        with self.assertRaises(KeyError):self.lib.tracks.track(a)

    def test_unavailable_cleanup_filters_and_protects_offline_roots(self):
        import uuid
        from backend.media.lyrics import save_lyric_offset
        from unittest.mock import patch
        base=Path(self.work.name); live=base/'live'; offline=base/'offline'; removed=base/'removed'
        for root,names in ((live,('missing.flac','empty.flac','present.flac','uncertain.flac','target.flac')),(offline,('offline.flac',)),(removed,('removed.flac',))):
            root.mkdir()
            for name in names: shutil.copy2(self.file,root/name)
        roots=[{'name':r.name,'path':str(r)} for r in (live,offline,removed)]
        self.lib.settings.set_config({'libraries':roots});self.lib.scanner.scan()
        self.lib.maintenance.remove_unavailable([self.track['id']],False,0,self.lib.maintenance.removal_preview([self.track['id']])['signature'])
        ids={t['rel']:t['id'] for t in self.lib.tracks.tracks()['items']}
        a,b,p,u,t,o,r=[ids[n+'.flac'] for n in ('missing','empty','present','uncertain','target','offline','removed')]
        for id in (a,t,o,r):self.lib.favorites.favorite(id,True)
        legacy_play(self.lib,a,2);save_lyric_offset(self.lib,a,100)
        playlist=self.lib.playlists.create_playlist('cleanup')['id'];self.lib.playlists.add_items(playlist,[a,t,o])
        (live/'missing.flac').unlink();(live/'empty.flac').unlink()
        offline.rename(base/'unmounted');self.lib.settings.set_config({'libraries':roots[:2]});self.lib.scanner.scan()
        with self.lib.database.connect() as c:c.execute('UPDATE tracks SET available=0 WHERE id IN (?,?)',(p,u))
        from backend.library.paths import safe_path as original
        def path_check(root,rel):
            if rel=='uncertain.flac': raise PermissionError('test')
            return original(root,rel)
        with patch('backend.library.tracks.maintenance.safe_path',side_effect=path_check):
            rows=self.lib.maintenance.unavailable_tracks(limit=100); self.assertEqual(rows['counts'],{'all':6,'personal':3,'empty':3})
            states={x['id']:x['unavailable_reason'] for x in rows['items']};self.assertEqual(states,{a:'missing',b:'missing',p:'present',u:'unknown',o:'offline',r:'removed'})
            self.assertEqual({x['id'] for x in self.lib.maintenance.unavailable_tracks(personal='personal')['items']},{a,o,r})
            self.assertEqual({x['id'] for x in self.lib.maintenance.unavailable_tracks(personal='empty')['items']},{b,p,u})
            plan=self.lib.maintenance.removal_preview();self.assertEqual(set(plan['ids']),{a,b,r});self.assertEqual(plan['personal'],2);self.assertEqual(plan['protected'],3)
            with self.assertRaises(ValueError):self.lib.maintenance.remove_unavailable([t],False,1)
            with self.assertRaises(ValueError):self.lib.maintenance.remove_unavailable([o],True,1)
            with self.assertRaises(ValueError):self.lib.maintenance.remove_unavailable(plan['ids'],True,0)
            sub=self.lib.events.subscribe();self.addCleanup(sub.close)
            self.assertEqual(self.lib.maintenance.remove_unavailable(plan['ids'],True,2,plan['signature']),{'removed':3,'albums_removed':0})
            self.assertTrue(any('collection.changed' in frame for frame in sub.wait(0)))
            self.assertEqual(set(self.lib.collections.state()['favorites']),{t,o})
            self.assertEqual([x['id'] for x in self.lib.playlists.get(playlist)['items']],[t,o])
            with self.lib.database.connect() as c:
                for table in ('favorites','play_events','playlist_items','lyric_offsets','track_artists'):
                    self.assertEqual(c.execute(f'SELECT count(*) FROM {table} WHERE track_id IN (?,?,?)',(a,b,r)).fetchone()[0],0)
            # Explicit selection may remove any unavailable record, without touching files.
            manual=self.lib.maintenance.removal_preview([o,p,u]);self.assertEqual(manual['offline'],1);self.assertEqual(manual['uncertain'],2)
            self.lib.maintenance.remove_unavailable(manual['ids'],False,manual['personal'],manual['signature'])
        self.assertEqual(self.lib.maintenance.unavailable_tracks()['total'],0)
        for file in (live/'present.flac',live/'uncertain.flac',live/'target.flac',base/'unmounted'/'offline.flac',removed/'removed.flac'):
            self.assertEqual(hashlib.sha256(file.read_bytes()).hexdigest(),self.digest)
        self.assertEqual(self.lib.collections.state()['favorites'],[t]);self.assertEqual(self.lib.tracks.track(t)['available'],1)

    def test_unavailable_cleanup_rechecks_preview_and_rolls_back(self):
        import sqlite3
        music,a,b,d=self.merge_fixture();self.lib.favorites.favorite(a,True)
        (music/'old.flac').unlink();self.lib.scanner.scan();plan=self.lib.maintenance.removal_preview()
        # A reappeared file and a disconnected root both invalidate default cleanup.
        shutil.copy2(self.file,music/'old.flac')
        with self.assertRaises(ValueError):self.lib.maintenance.remove_unavailable(plan['ids'],True,plan['personal'],plan['signature'])
        (music/'old.flac').unlink();moved=music.with_name('unmounted');music.rename(moved)
        with self.assertRaises(ValueError):self.lib.maintenance.remove_unavailable(plan['ids'],True,plan['personal'],plan['signature'])
        moved.rename(music)
        with self.lib.database.connect() as c:c.execute("CREATE TRIGGER stop_cleanup BEFORE DELETE ON tracks BEGIN SELECT RAISE(ABORT,'test rollback'); END")
        with self.assertRaises(sqlite3.IntegrityError):self.lib.maintenance.remove_unavailable(plan['ids'],True,plan['personal'],plan['signature'])
        self.assertEqual(self.lib.collections.state()['favorites'],[a]);self.assertEqual(self.lib.tracks.track(a)['available'],0)
        self.assertFalse(self.lib.lock.locked())
        with self.lib.lock:
            with self.assertRaises(ValueError):self.lib.maintenance.remove_unavailable(plan['ids'],True,plan['personal'],plan['signature'])
        with self.lib.database.connect() as c:c.execute('DROP TRIGGER stop_cleanup')
        self.lib.maintenance.remove_unavailable(plan['ids'],True,plan['personal'],plan['signature']);self.assertEqual(self.lib.collections.state()['favorites'],[])

    def test_unavailable_cleanup_personal_types_and_large_selection(self):
        import uuid
        from backend.media.lyrics import save_lyric_offset
        music,a,b,d=self.merge_fixture();old=self.track['id']
        self.lib.favorites.favorite(a,True)
        legacy_play(self.lib,b,2)
        save_lyric_offset(self.lib,d,200)
        playlist=self.lib.playlists.create_playlist('old')['id'];self.lib.playlists.add_items(playlist,[old])
        with self.lib.database.connect() as c:
            c.execute('UPDATE tracks SET available=0')
            # More than one page and one SQL deletion chunk, without copying audio.
            cols=[r['name'] for r in c.execute('PRAGMA table_info(tracks)') if r['name'] not in ('id','rel')]
            c.executemany('INSERT INTO tracks(id,rel,'+','.join(cols)+') SELECT ?,?,'+','.join(cols)+' FROM tracks WHERE id=?',
                          [(f'extra-{i}',f'absent-{i}.flac',a) for i in range(501)])
        data=self.lib.maintenance.unavailable_tracks(personal='personal',limit=100)
        self.assertEqual(data['counts'],{'all':505,'personal':4,'empty':501})
        self.assertEqual({t['id'] for t in data['items']},{a,b,d,old})
        self.assertTrue(all(t['has_personal_data'] for t in data['items']))
        empty=self.lib.maintenance.unavailable_tracks(personal='empty',limit=100,offset=500)
        self.assertEqual(len(empty['items']),1);self.assertFalse(empty['items'][0]['has_personal_data'])
        plan=self.lib.maintenance.removal_preview();self.assertEqual(len(plan['ids']),502);self.assertEqual(plan['protected'],3)
        self.assertEqual(self.lib.maintenance.remove_unavailable(plan['ids'],True,plan['personal'],plan['signature'])['removed'],502)
        self.assertEqual(self.lib.maintenance.unavailable_tracks()['counts'],{'all':3,'personal':3,'empty':0})
        remaining=self.lib.maintenance.removal_preview([a,b,d]);self.lib.maintenance.remove_unavailable(remaining['ids'],False,remaining['personal'],remaining['signature'])
        self.assertEqual(self.lib.maintenance.unavailable_tracks()['total'],0)
        for name in ('old.flac','new.flac','copy.flac'):self.assertEqual(hashlib.sha256((music/name).read_bytes()).hexdigest(),self.digest)
        with self.lib.database.connect() as c:
            for table in ('favorites','playlist_items','play_events','lyric_offsets','track_artists'):
                self.assertEqual(c.execute(f'SELECT count(*) FROM {table}').fetchone()[0],0)

    def test_dot_entries_are_excluded_from_scan_and_music_operations(self):
        from backend.library.locations import location
        from backend.media.lyrics import find_exact
        music=Path(self.work.name)/'hidden-fixture';music.mkdir()
        visible=music/'01.flac';shutil.copy2(self.file,visible)
        apple=music/'._01.flac';apple.write_bytes(b'AppleDouble, not FLAC')
        hidden=music/'.hidden';hidden.mkdir();shutil.copy2(self.file,hidden/'02.flac')
        (music/'.DS_Store').write_bytes(b'keep')
        (music/'.01.lrc').write_text('keep')
        self.lib.settings.set_config({'libraries':[{'path':str(music)}]});self.lib.scanner.scan()
        root=self.lib.settings.enabled_libraries()[0];rid=root['id']
        self.assertEqual(self.lib.scanner.scan_status()['error_count'],0)
        self.assertEqual(self.lib.scanner.scan_status()['processed'],1)
        self.assertEqual([t['rel'] for t in self.lib.tracks.tracks()['items']],['01.flac'])
        self.assertEqual([f['name'] for f in self.lib.folders.folder(rid)],['01.flac'])
        self.assertEqual([f['rel'] for f in self.lib.folders.folder(rid,q='flac')],['01.flac'])
        for rel in ('._01.flac','.hidden/02.flac','.hidden'):
            with self.assertRaises(ValueError):safe_path(music,rel)
            with self.assertRaises(ValueError):location(root,rel)
        with self.assertRaises(ValueError):self.lib.scanner.scan_targets(rid,'.hidden')
        self.assertIsNone(find_exact(music,'.01.lrc'))
        self.assertEqual(apple.read_bytes(),b'AppleDouble, not FLAC')
        self.assertTrue((hidden/'02.flac').is_file())
        self.assertTrue((music/'.DS_Store').is_file())
        # Ordinary directories containing dots remain available.
        dotted=music/'album.v2';dotted.mkdir();shutil.copy2(self.file,dotted/'03.flac')
        self.lib.scanner.scan();self.assertEqual(self.lib.scanner.scan_status()['processed'],2)
        self.assertEqual(self.lib.scanner.scan_status()['error_count'],0)

    def test_scan_specs_and_integrity(self):
        self.assertEqual(self.lib.discovery.stats()['tracks'],1); self.assertEqual(self.track['bits'],24);self.assertEqual(self.track['rate'],96000);self.assertEqual(self.track['channels'],2)
        self.assertEqual(self.track['source'],'mora');self.assertEqual(self.lib.albums.albums()['items'][0]['album'],'試験盤');self.assertTrue((self.lib.art/(self.track['cover']+'.jpg')).is_file())
        raw=self.lib.tracks.track(self.track['id'],True)['tags'];self.assertEqual([x for x in raw if x[0]=='X-Custom'],[['X-Custom','A'],['X-Custom','B']]);self.assertEqual(hashlib.sha256(self.file.read_bytes()).hexdigest(),self.digest)
        self.lib.scanner.scan();self.assertEqual(self.lib.scanner.scan_status()['indexed'],0);self.lib.scanner.scan(True);self.assertEqual(self.lib.scanner.scan_status()['indexed'],1);self.assertEqual(hashlib.sha256(self.file.read_bytes()).hexdigest(),self.digest)
        self.assertEqual(self.lib.tracks.track(self.track['id'])['added_at'],self.track['added_at']);self.assertEqual(self.lib.albums.albums()['items'][0]['added_at'],self.track['added_at'])
    def test_scoped_scan_isolates_prefixes_roots_and_missing_rows(self):
        from unittest.mock import patch
        from backend.core.identity import ident
        base=Path(self.work.name)
        music=base/'scoped'; other=base/'other'; other.mkdir()
        a=music/'Record_%'; sibling=music/'Record_% extra'; a.mkdir(parents=True); sibling.mkdir()
        nested=a/'CD1';nested.mkdir()
        for f in (a/'a.flac',nested/'b.flac',sibling/'c.flac',other/'d.flac'):shutil.copy2(self.file,f)
        self.lib.settings.set_config({'libraries':[{'path':str(music)},{'path':str(other)}]});self.lib.scanner.scan()
        root=ident(str(music)); other_root=ident(str(other)); before={t['rel']:t for t in self.lib.tracks.tracks()['items']}
        self.assertEqual(len(before),4)
        # A missing file inside the selected range is marked unavailable. Missing files
        # outside that range must retain their prior indexed state.
        (a/'a.flac').unlink();(sibling/'c.flac').unlink();(other/'d.flac').unlink()
        shutil.copy2(self.file,nested/'new.flac')
        with patch('backend.library.scanner.os.scandir',wraps=os.scandir) as walk:
            self.lib.scanner.scan(library_id=root,folder='Record_%')
            self.assertEqual({Path(c.args[0]) for c in walk.call_args_list},{a,nested})
        self.assertEqual(self.lib.scanner.scan_status()['processed'],2)
        self.assertEqual(self.lib.scanner.scan_status()['indexed'],1)
        self.assertEqual(self.lib.tracks.track(before['Record_%/a.flac']['id'])['available'],0)
        self.assertEqual(self.lib.tracks.track(before['Record_% extra/c.flac']['id'])['available'],1)
        self.assertEqual(self.lib.tracks.track(before['d.flac']['id'])['available'],1)
        self.assertEqual(self.lib.tracks.track(before['Record_%/CD1/b.flac']['id'])['available'],1)
        self.lib.scanner.scan(library_id=root)
        self.assertEqual(self.lib.tracks.track(before['Record_% extra/c.flac']['id'])['available'],0)
        self.assertEqual(self.lib.tracks.track(before['d.flac']['id'])['available'],1)
        self.lib.scanner.scan(library_id=other_root)
        self.assertEqual(self.lib.tracks.track(before['d.flac']['id'])['available'],0)
        self.assertEqual(self.lib.discovery.stats()['tracks'],2)

    def test_incremental_fast_path_and_cover_fingerprint_per_directory(self):
        from unittest.mock import patch
        from backend.media import artwork
        from backend.core.identity import ident
        base=Path(self.work.name)/'fast';base.mkdir();album=base/'album';album.mkdir()
        for i in range(4):shutil.copy2(self.file,album/f'{i}.flac')
        self.lib.settings.set_config({'libraries':[{'path':str(base)}]});self.lib.scanner.scan()
        with self.lib.database.connect() as c:
            c.executescript("CREATE TABLE scan_writes(id TEXT); CREATE TRIGGER count_scan_updates AFTER UPDATE ON tracks BEGIN INSERT INTO scan_writes VALUES(new.id); END;")
        root=ident(str(base))
        with patch.object(artwork,'folder_candidates',wraps=artwork.folder_candidates) as candidates, patch.object(self.lib.indexer,'read_track',wraps=self.lib.indexer.read_track) as reader:
            self.lib.scanner.scan(library_id=root)
            self.assertEqual(candidates.call_count,1);reader.assert_not_called()
            with self.lib.database.connect() as c:self.assertEqual(c.execute('SELECT count(*) FROM scan_writes').fetchone()[0],0)
            with self.lib.database.connect() as c:c.execute("UPDATE tracks SET available=0 WHERE library_id=? AND rel='album/0.flac'",(root,));c.execute('DELETE FROM scan_writes')
            self.lib.scanner.scan(library_id=root,folder='album')
            reader.assert_not_called();self.assertEqual(candidates.call_count,2)
            with self.lib.database.connect() as c:self.assertEqual(c.execute('SELECT count(*) FROM scan_writes').fetchone()[0],1)
            Image.new('RGB',(32,32),'blue').save(album/'cover.png')
            self.lib.scanner.scan(library_id=root,folder='album')
            self.assertEqual(reader.call_count,4);self.assertEqual(candidates.call_count,3)
            self.assertEqual(self.lib.scanner.scan_status()['indexed'],4)
            self.lib.scanner.scan(library_id=root,folder='album')
            self.assertEqual(reader.call_count,4);self.assertEqual(candidates.call_count,4)
            self.lib.scanner.scan(True,library_id=root,folder='album')
            self.assertEqual(reader.call_count,8);self.assertEqual(candidates.call_count,5)

    def test_scan_scope_validation_and_traversal_failure(self):
        from unittest.mock import patch
        root=self.track['library_id'];rel='Japanese/Artist/Record [mora]'
        for args in ({'folder':rel},{'library_id':'unknown'},{'library_id':root,'folder':'../Lyrics'},{'library_id':root,'folder':str(self.album)},{'library_id':root,'folder':[]},{'library_id':root,'folder':rel+'/01.flac'},{'library_id':root,'folder':'missing'}):
            with self.assertRaises((ValueError,KeyError,OSError)):self.lib.scanner.start_scan(**args)
            self.assertFalse(self.lib.lock.locked())
        link=self.music/'scan-link';link.symlink_to(self.album,target_is_directory=True)
        try:
            with self.assertRaises(ValueError):self.lib.scanner.start_scan(library_id=root,folder='scan-link')
            with patch('backend.library.scanner.os.scandir',side_effect=PermissionError('denied')):
                self.lib.scanner.scan(library_id=root,folder=rel)
            self.assertEqual(self.lib.scanner.scan_status()['error_count'],1)
            self.assertEqual(self.lib.tracks.track(self.track['id'])['available'],1)
        finally:link.unlink()

    def test_detail_stored_flac_metadata(self):
        from backend.media.flac.reader import read, streaminfo, tags
        snapshot=read(self.file); vendor, raw=tags(snapshot)
        detail=self.lib.tracks.track(self.track['id'],True)
        self.assertEqual(detail['audio_md5'],streaminfo(snapshot.blocks[0])['audio_md5'])
        self.assertEqual(detail['vendor'],vendor)
        self.assertEqual(detail['tags'],raw)
        self.assertEqual(detail['album_id'],self.track['album_id'])
        self.assertNotIn('audio_md5',self.lib.tracks.track(self.track['id']))
        self.assertNotIn('vendor',self.lib.tracks.tracks()['items'][0])
        self.assertEqual(hashlib.sha256(self.file.read_bytes()).hexdigest(),self.digest)
    def test_missing_detail_file_keeps_indexed_tags(self):
        moved=self.file.with_suffix('.temporarily-missing')
        self.file.rename(moved)
        try:
            detail=self.lib.tracks.track(self.track['id'],True)
            self.assertEqual(detail['title'],self.track['title'])
            self.assertIn(['DATE','2024'],detail['tags'])
            self.assertNotIn('audio_md5',detail)
        finally:moved.rename(self.file)
    def test_search_and_folder(self):
        self.assertEqual(self.lib.tracks.tracks(q='晴る')['total'],1);self.assertEqual(self.lib.tracks.tracks(q='MORA')['total'],1);self.assertEqual(self.lib.tracks.tracks(q='%')['total'],0)
        self.assertEqual(self.lib.folders.folder(self.track['library_id'],'')[0]['name'],'Japanese'); self.assertTrue(any('track' in x for x in self.lib.folders.folder(self.track['library_id'],'Japanese/Artist/Record [mora]')))
        with self.assertRaises(ValueError):safe_path(self.music,'../Lyrics')
        link=self.music/'escape';link.symlink_to(self.lyrics,target_is_directory=True)
        try:
            with self.assertRaises(ValueError):safe_path(self.music,'escape')
        finally:link.unlink()
    def test_folder_recursive_summary(self):
        root=self.track['library_id']; size=self.file.stat().st_size
        row=self.lib.folders.folder(root,'')[0]
        self.assertEqual((row['music_count'],row['music_size']),(1,size))
        row=self.lib.folders.folder(root,'Japanese/Artist')[0]
        self.assertEqual((row['music_count'],row['music_size']),(1,size))
        empty=self.album/'附属资料';empty.mkdir()
        try:
            (empty/'info.txt').write_text('not audio')
            row=next(x for x in self.lib.folders.folder(root,'Japanese/Artist/Record [mora]') if x['directory'])
            self.assertEqual((row['music_count'],row['music_size']),(0,0))
        finally:shutil.rmtree(empty)
        self.assertEqual(hashlib.sha256(self.file.read_bytes()).hexdigest(),self.digest)
    def test_lyrics(self):
        r=resolve(self.lib,self.track['id']);self.assertEqual(r['mode'],'sidecar');self.assertEqual(r['lines'][0],{'time_ms':200,'text':'原文','translation':'译文'})
        cfg=self.lib.settings.config();cfg['lyrics']['priority']=['directory_lrc','sidecar_lrc','tag','metadata'];self.lib.settings.set_config(cfg);self.assertEqual(resolve(self.lib,self.track['id'])['lines'][0]['translation'],'external')
        cfg['lyrics']['directory']='';(self.album/'01.lrc').unlink();self.lib.settings.set_config(cfg);self.assertEqual(resolve(self.lib,self.track['id'])['lines'],[])
    def test_playlists(self):
        p=self.lib.playlists.create_playlist('お気に入り');i=p['id'];t=self.track['id']
        with self.lib.database.connect() as c: c.execute("INSERT INTO tracks(id,library_id,rel,title,available) VALUES('second',?,'second.flac','Second',1)",(self.track['library_id'],))
        with self.assertRaises(DuplicatePlaylistTrack):self.lib.playlists.add_items(i,[t,t])
        self.assertEqual(self.lib.playlists.get(i)['items'],[])
        self.lib.playlists.add_items(i,[t,'second']);rows=self.lib.playlists.get(i)['items'];self.assertEqual(len(rows),2)
        with self.assertRaises(DuplicatePlaylistTrack):self.lib.playlists.add_items(i,[t])
        self.assertEqual(self.lib.playlists.get(i)['items'],rows)
        ids=[r['item_id'] for r in rows];self.lib.playlists.reorder(i,ids[::-1]);self.assertEqual(self.lib.playlists.get(i)['items'][0]['item_id'],ids[1]);self.lib.playlists.remove_item(i,ids[0]);self.lib.playlists.rename_playlist(i,'Test');self.assertEqual(self.lib.playlists.get(i)['name'],'Test');self.assertEqual(len(self.lib.playlists.get(i)['items']),1);self.lib.playlists.delete_playlist(i);self.assertEqual(self.lib.playlists.list(),[]);self.assertTrue(self.file.exists())
    def test_offline_preserves_index(self):
        p=self.lib.playlists.create_playlist('offline');self.lib.playlists.add_items(p['id'],[self.track['id']]);moved=self.music.with_name('Disconnected')
        self.music.rename(moved)
        try:
            self.lib.scanner.scan();self.assertEqual(self.lib.discovery.stats()['tracks'],0);self.assertEqual(self.lib.playlists.get(p['id'])['items'][0]['available'],0)
        finally:moved.rename(self.music)
        self.lib.scanner.scan();self.assertEqual(self.lib.discovery.stats()['tracks'],1);self.assertEqual(self.lib.tracks.track(self.track['id'])['available'],1)

class LyricsTests(unittest.TestCase):
    def test_same_file_and_timestamps(self):
        a=parse_lrc('[ar:X]\n[offset:100]\n[00:01.2][01:00.30]a\n[00:01.2][01:00.30]b\n[00:02]c\n[00:03.123]d');self.assertEqual([x['time_ms'] for x in a],[1300,2100,3223,60400]);self.assertEqual(a[-1]['translation'],'b')
    def test_blank_and_nonadjacent(self):
        a=parse_lrc('[00:01]a\n\n[00:01]b\n[00:02]\n[00:02]c');self.assertEqual(len(a),4);self.assertTrue(all(not x['translation'] for x in a))

if __name__=='__main__':unittest.main()
