import tempfile, unittest, shutil, subprocess, hashlib, io, os, unicodedata
from pathlib import Path
from mutagen.flac import FLAC, Picture
from PIL import Image
from backend.library import Library, safe_path, DuplicatePlaylistTrack
from backend.lyrics import parse_lrc, resolve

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
        self.lib=Library(Path(self.work.name)/'data',Path(self.work.name)/'config.json'); self.lib.set_config({'roots':[{'name':'Music','path':str(self.music)}],'lyrics':{'sidecar':True,'directory':str(self.lyrics)}});self.lib.scan()
        self.track=self.lib.tracks()['items'][0]
    def test_scan_specs_and_integrity(self):
        self.assertEqual(self.lib.stats()['tracks'],1); self.assertEqual(self.track['bits'],24);self.assertEqual(self.track['rate'],96000);self.assertEqual(self.track['channels'],2)
        self.assertEqual(self.track['source'],'mora');self.assertEqual(self.lib.albums()['items'][0]['album'],'試験盤');self.assertTrue((self.lib.art/(self.track['cover']+'.jpg')).is_file())
        raw=self.lib.track(self.track['id'],True)['tags'];self.assertEqual([x for x in raw if x[0]=='X-Custom'],[['X-Custom','A'],['X-Custom','B']]);self.assertEqual(hashlib.sha256(self.file.read_bytes()).hexdigest(),self.digest)
        self.lib.scan();self.assertEqual(self.lib.scan_status()['indexed'],0);self.lib.scan(True);self.assertEqual(self.lib.scan_status()['indexed'],1);self.assertEqual(hashlib.sha256(self.file.read_bytes()).hexdigest(),self.digest)
    def test_scoped_scan_isolates_prefixes_roots_and_missing_rows(self):
        from unittest.mock import patch
        from backend.library import ident
        base=Path(self.work.name)
        music=base/'scoped'; other=base/'other'; other.mkdir()
        a=music/'Record_%'; sibling=music/'Record_% extra'; a.mkdir(parents=True); sibling.mkdir()
        nested=a/'CD1';nested.mkdir()
        for f in (a/'a.flac',nested/'b.flac',sibling/'c.flac',other/'d.flac'):shutil.copy2(self.file,f)
        self.lib.set_config({'roots':[{'path':str(music)},{'path':str(other)}]});self.lib.scan()
        root=ident(str(music)); other_root=ident(str(other)); before={t['rel']:t for t in self.lib.tracks()['items']}
        self.assertEqual(len(before),4)
        # A missing file inside the selected range is marked unavailable. Missing files
        # outside that range must retain their prior indexed state.
        (a/'a.flac').unlink();(sibling/'c.flac').unlink();(other/'d.flac').unlink()
        shutil.copy2(self.file,nested/'new.flac')
        with patch('backend.library.os.scandir',wraps=os.scandir) as walk:
            self.lib.scan(root=root,folder='Record_%')
            self.assertEqual({Path(c.args[0]) for c in walk.call_args_list},{a,nested})
        self.assertEqual(self.lib.scan_status()['processed'],2)
        self.assertEqual(self.lib.scan_status()['indexed'],1)
        self.assertEqual(self.lib.track(before['Record_%/a.flac']['id'])['available'],0)
        self.assertEqual(self.lib.track(before['Record_% extra/c.flac']['id'])['available'],1)
        self.assertEqual(self.lib.track(before['d.flac']['id'])['available'],1)
        self.assertEqual(self.lib.track(before['Record_%/CD1/b.flac']['id'])['available'],1)
        self.lib.scan(root=root)
        self.assertEqual(self.lib.track(before['Record_% extra/c.flac']['id'])['available'],0)
        self.assertEqual(self.lib.track(before['d.flac']['id'])['available'],1)
        self.lib.scan(root=other_root)
        self.assertEqual(self.lib.track(before['d.flac']['id'])['available'],0)
        self.assertEqual(self.lib.stats()['tracks'],2)

    def test_incremental_fast_path_and_cover_fingerprint_per_directory(self):
        from unittest.mock import patch
        from backend import artwork
        from backend.library import ident
        base=Path(self.work.name)/'fast';base.mkdir();album=base/'album';album.mkdir()
        for i in range(4):shutil.copy2(self.file,album/f'{i}.flac')
        self.lib.set_config({'roots':[{'path':str(base)}]});self.lib.scan()
        with self.lib.db() as c:
            c.executescript("CREATE TABLE scan_writes(id TEXT); CREATE TRIGGER count_scan_updates AFTER UPDATE ON tracks BEGIN INSERT INTO scan_writes VALUES(new.id); END;")
        root=ident(str(base))
        with patch.object(artwork,'folder_candidates',wraps=artwork.folder_candidates) as candidates, patch.object(self.lib,'read_track',wraps=self.lib.read_track) as reader:
            self.lib.scan(root=root)
            self.assertEqual(candidates.call_count,1);reader.assert_not_called()
            with self.lib.db() as c:self.assertEqual(c.execute('SELECT count(*) FROM scan_writes').fetchone()[0],0)
            with self.lib.db() as c:c.execute("UPDATE tracks SET available=0 WHERE root=? AND rel='album/0.flac'",(root,));c.execute('DELETE FROM scan_writes')
            self.lib.scan(root=root,folder='album')
            reader.assert_not_called();self.assertEqual(candidates.call_count,2)
            with self.lib.db() as c:self.assertEqual(c.execute('SELECT count(*) FROM scan_writes').fetchone()[0],1)
            Image.new('RGB',(32,32),'blue').save(album/'cover.png')
            self.lib.scan(root=root,folder='album')
            self.assertEqual(reader.call_count,4);self.assertEqual(candidates.call_count,3)
            self.assertEqual(self.lib.scan_status()['indexed'],4)
            self.lib.scan(root=root,folder='album')
            self.assertEqual(reader.call_count,4);self.assertEqual(candidates.call_count,4)
            self.lib.scan(True,root=root,folder='album')
            self.assertEqual(reader.call_count,8);self.assertEqual(candidates.call_count,5)

    def test_scan_scope_validation_and_traversal_failure(self):
        from unittest.mock import patch
        root=self.track['root'];rel='Japanese/Artist/Record [mora]'
        for args in ({'folder':rel},{'root':'unknown'},{'root':root,'folder':'../Lyrics'},{'root':root,'folder':str(self.album)},{'root':root,'folder':[]},{'root':root,'folder':rel+'/01.flac'},{'root':root,'folder':'missing'}):
            with self.assertRaises((ValueError,KeyError,OSError)):self.lib.start_scan(**args)
            self.assertFalse(self.lib.lock.locked())
        link=self.music/'scan-link';link.symlink_to(self.album,target_is_directory=True)
        try:
            with self.assertRaises(ValueError):self.lib.start_scan(root=root,folder='scan-link')
            with patch('backend.library.os.scandir',side_effect=PermissionError('denied')):
                self.lib.scan(root=root,folder=rel)
            self.assertEqual(self.lib.scan_status()['error_count'],1)
            self.assertEqual(self.lib.track(self.track['id'])['available'],1)
        finally:link.unlink()

    def test_detail_stored_flac_metadata(self):
        from backend.flac_manager.reader import read, streaminfo, tags
        snapshot=read(self.file); vendor, raw=tags(snapshot)
        detail=self.lib.track(self.track['id'],True)
        self.assertEqual(detail['audio_md5'],streaminfo(snapshot.blocks[0])['audio_md5'])
        self.assertEqual(detail['vendor'],vendor)
        self.assertEqual(detail['tags'],raw)
        self.assertEqual(detail['album_id'],self.track['album_id'])
        self.assertNotIn('audio_md5',self.lib.track(self.track['id']))
        self.assertNotIn('vendor',self.lib.tracks()['items'][0])
        self.assertEqual(hashlib.sha256(self.file.read_bytes()).hexdigest(),self.digest)
    def test_missing_detail_file_keeps_indexed_tags(self):
        moved=self.file.with_suffix('.temporarily-missing')
        self.file.rename(moved)
        try:
            detail=self.lib.track(self.track['id'],True)
            self.assertEqual(detail['title'],self.track['title'])
            self.assertIn(['DATE','2024'],detail['tags'])
            self.assertNotIn('audio_md5',detail)
        finally:moved.rename(self.file)
    def test_search_and_folder(self):
        self.assertEqual(self.lib.tracks(q='晴る')['total'],1);self.assertEqual(self.lib.tracks(q='MORA')['total'],1);self.assertEqual(self.lib.tracks(q='%')['total'],0)
        self.assertEqual(self.lib.folder(self.track['root'],'')[0]['name'],'Japanese'); self.assertTrue(any('track' in x for x in self.lib.folder(self.track['root'],'Japanese/Artist/Record [mora]')))
        with self.assertRaises(ValueError):safe_path(self.music,'../Lyrics')
        link=self.music/'escape';link.symlink_to(self.lyrics,target_is_directory=True)
        try:
            with self.assertRaises(ValueError):safe_path(self.music,'escape')
        finally:link.unlink()
    def test_folder_recursive_summary(self):
        root=self.track['root']; size=self.file.stat().st_size
        row=self.lib.folder(root,'')[0]
        self.assertEqual((row['music_count'],row['music_size']),(1,size))
        row=self.lib.folder(root,'Japanese/Artist')[0]
        self.assertEqual((row['music_count'],row['music_size']),(1,size))
        empty=self.album/'附属资料';empty.mkdir()
        try:
            (empty/'info.txt').write_text('not audio')
            row=next(x for x in self.lib.folder(root,'Japanese/Artist/Record [mora]') if x['directory'])
            self.assertEqual((row['music_count'],row['music_size']),(0,0))
        finally:shutil.rmtree(empty)
        self.assertEqual(hashlib.sha256(self.file.read_bytes()).hexdigest(),self.digest)
    def test_lyrics(self):
        r=resolve(self.lib,self.track['id']);self.assertEqual(r['mode'],'sidecar');self.assertEqual(r['lines'][0],{'time_ms':200,'text':'原文','translation':'译文'})
        cfg=self.lib.config();cfg['lyrics']['priority']='directory';self.lib.set_config(cfg);self.assertEqual(resolve(self.lib,self.track['id'])['lines'][0]['translation'],'external')
        cfg['lyrics']['sidecar']=False;cfg['lyrics']['directory']='';self.lib.set_config(cfg);self.assertEqual(resolve(self.lib,self.track['id'])['lines'],[])
    def test_playlists(self):
        p=self.lib.create_playlist('お気に入り');i=p['id'];t=self.track['id']
        with self.lib.db() as c: c.execute("INSERT INTO tracks(id,root,rel,title,available) VALUES('second','r','second.flac','Second',1)")
        with self.assertRaises(DuplicatePlaylistTrack):self.lib.add_items(i,[t,t])
        self.assertEqual(self.lib.playlist(i)['items'],[])
        self.lib.add_items(i,[t,'second']);rows=self.lib.playlist(i)['items'];self.assertEqual(len(rows),2)
        with self.assertRaises(DuplicatePlaylistTrack):self.lib.add_items(i,[t])
        self.assertEqual(self.lib.playlist(i)['items'],rows)
        ids=[r['item_id'] for r in rows];self.lib.reorder(i,ids[::-1]);self.assertEqual(self.lib.playlist(i)['items'][0]['item_id'],ids[1]);self.lib.remove_item(i,ids[0]);self.lib.rename_playlist(i,'Test');self.assertEqual(self.lib.playlist(i)['name'],'Test');self.assertEqual(len(self.lib.playlist(i)['items']),1);self.lib.delete_playlist(i);self.assertEqual(self.lib.playlists(),[]);self.assertTrue(self.file.exists())
    def test_offline_preserves_index(self):
        p=self.lib.create_playlist('offline');self.lib.add_items(p['id'],[self.track['id']]);moved=self.music.with_name('Disconnected')
        self.music.rename(moved)
        try:
            self.lib.scan();self.assertEqual(self.lib.stats()['tracks'],0);self.assertEqual(self.lib.playlist(p['id'])['items'][0]['available'],0)
        finally:moved.rename(self.music)
        self.lib.scan();self.assertEqual(self.lib.stats()['tracks'],1);self.assertEqual(self.lib.track(self.track['id'])['available'],1)

class LyricsTests(unittest.TestCase):
    def test_same_file_and_timestamps(self):
        a=parse_lrc('[ar:X]\n[offset:100]\n[00:01.2][01:00.30]a\n[00:01.2][01:00.30]b\n[00:02]c\n[00:03.123]d');self.assertEqual([x['time_ms'] for x in a],[1300,2100,3223,60400]);self.assertEqual(a[-1]['translation'],'b')
    def test_blank_and_nonadjacent(self):
        a=parse_lrc('[00:01]a\n\n[00:01]b\n[00:02]\n[00:02]c');self.assertEqual(len(a),4);self.assertTrue(all(not x['translation'] for x in a))

if __name__=='__main__':unittest.main()
