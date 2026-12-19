import contextlib
import errno
import hashlib
import io
import shutil
import subprocess
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from mutagen.flac import FLAC
from backend.library.locations import manage_location, _stage, file_stamp, validate_locations
from backend.library.service import Library
from backend.core.identity import ident
from backend.metadata.album import save_meta
from backend.media.lyrics import save_lyric_offset, lyric_offset
from listening_fixture import legacy_play, segment

try:
    from backend.app import create_app
except ModuleNotFoundError:
    create_app = None


class FileLocationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        self.a, self.b, self.outside = (base / name for name in ('a', 'b', 'outside'))
        for path in (self.a, self.b, self.outside): path.mkdir()
        self.lib = Library(base / 'data', base / 'config.json')
        self.lib.settings.set_config({'libraries':[{'path':str(self.a)},{'path':str(self.b)}]})
        self.r, self.t = [r['id'] for r in self.lib.settings.enabled_libraries()]

    def op(self, action, path='', directory=True, root=None, **params):
        return manage_location(self.lib, dict(action=action, library_id=root or self.r, path=path, directory=directory, **params))

    def test_mkdir_rename_and_move_raw_file(self):
        result = self.op('mkdir', name='New Album')
        self.assertEqual(result,{'library_id':self.r,'path':'New Album','directory':True})
        folder = self.a / 'New Album'; self.assertTrue(folder.is_dir())
        self.assertEqual(self.lib.folders.folder(self.r)[0]['name'],'New Album')
        with self.assertRaisesRegex(ValueError,'已存在'): self.op('mkdir', name='New Album')
        note = folder / 'notes.txt'; note.write_bytes(b'raw notes')
        (folder/'other.txt').write_bytes(b'other')
        self.assertEqual(self.op('rename','New Album/notes.txt',False,name='notes 2.txt')['path'],'New Album/notes 2.txt')
        self.assertFalse(note.exists())
        result=self.op('move','New Album/notes 2.txt',False,target_library_id=self.t,target_path='')
        self.assertEqual(result['moved'],1);self.assertEqual(result['tracks'],0)
        self.assertEqual((self.b/'notes 2.txt').read_bytes(),b'raw notes'); self.assertTrue((folder/'other.txt').exists())
        self.assertFalse((folder/'notes 2.txt').exists())

    def test_whole_tree_empty_hidden_and_cross_device_copy(self):
        src = self.a/'Album'; src.mkdir(); (src/'Empty').mkdir(); (src/'.extra').mkdir()
        (src/'.extra'/'data').write_bytes(b'hidden'); (src/'.DS_Store').write_bytes(b'finder'); (src/'cover.jpg').write_bytes(b'cover')
        disc=src/'Disc'; disc.mkdir(); (disc/'01.flac').write_bytes(b'unindexed audio'); (disc/'._01.flac').write_bytes(b'AppleDouble')
        (src/'.link').symlink_to(self.outside,target_is_directory=True)
        (self.b/'Music').mkdir()
        with patch('backend.library.locations.os.link',side_effect=OSError(errno.EXDEV,'different device')):
            result=self.op('move','Album',target_library_id=self.t,target_path='Music')
        dest=self.b/'Music'/'Album';self.assertEqual(result['moved'],2)
        self.assertTrue((dest/'Empty').is_dir()); self.assertEqual((dest/'cover.jpg').read_bytes(),b'cover')
        self.assertEqual((dest/'Disc'/'01.flac').read_bytes(),b'unindexed audio')
        self.assertFalse((src/'Empty').exists()); self.assertFalse((src/'cover.jpg').exists()); self.assertFalse((disc/'01.flac').exists())
        self.assertEqual((src/'.extra'/'data').read_bytes(),b'hidden'); self.assertEqual((src/'.DS_Store').read_bytes(),b'finder')
        self.assertEqual((disc/'._01.flac').read_bytes(),b'AppleDouble'); self.assertTrue((src/'.link').is_symlink())
        self.assertFalse((dest/'.extra').exists()); self.assertFalse((dest/'.DS_Store').exists()); self.assertFalse((dest/'Disc'/'._01.flac').exists())
        self.assertEqual([x['name'] for x in self.lib.folders.folder(self.t,'Music/Album')],['Disc','Empty','cover.jpg'])
        self.op('rename','Music/Album',root=self.t,name='Album Renamed');self.assertFalse(dest.exists());self.assertTrue((self.b/'Music'/'Album Renamed'/'Empty').is_dir())
        self.op('move','Music/Album Renamed/Empty',root=self.t,target_library_id=self.r,target_path='')
        self.assertTrue((self.a/'Empty').is_dir())

    def test_appledouble_created_during_copy_is_not_a_second_move(self):
        src=self.a/'Album';src.mkdir();audio=src/'01.flac';audio.write_bytes(b'audio');sidecar=src/'._01.flac';sidecar.write_bytes(b'old resource fork')
        dest=self.b/'Album'; calls=[]
        def stage(source,target,**kwargs):
            calls.append(source.name)
            _stage(source,target,copy_only=True)
            # Model a filesystem creating an AppleDouble companion during a copy.
            target.with_name('._'+target.name).write_bytes(b'filesystem-generated companion')
        with patch('backend.library.locations._stage',side_effect=stage):
            result=self.op('move','Album',target_library_id=self.t,target_path='')
        self.assertEqual(calls,['01.flac']);self.assertEqual(result['moved'],1)
        self.assertEqual((dest/'01.flac').read_bytes(),b'audio');self.assertEqual((dest/'._01.flac').read_bytes(),b'filesystem-generated companion')
        self.assertEqual(sidecar.read_bytes(),b'old resource fork');self.assertFalse(audio.exists())
        self.assertEqual([x['name'] for x in self.lib.folders.folder(self.t,'Album')],['01.flac'])

    def test_hidden_paths_cannot_enter_direct_operations_or_plans(self):
        src=self.a/'Album';src.mkdir();(src/'._01.flac').write_bytes(b'AppleDouble');(src/'visible.txt').write_bytes(b'visible')
        for path in ('Album/._01.flac','Album/.DS_Store'):
            with self.assertRaises(ValueError):self.op('rename',path,False,name='new.txt')
        for rel,target in [('Album/._01.flac','file.flac'),('Album/visible.txt','._file.txt')]:
            entry=dict(library_id=self.r,rel=rel,target_library_id=self.t,target=target,stamp=file_stamp(self.a/rel))
            with self.assertRaises(ValueError):validate_locations(self.lib,[entry])
        self.assertEqual((src/'._01.flac').read_bytes(),b'AppleDouble')

    def test_hidden_stale_target_index_is_not_a_directory_conflict(self):
        src=self.a/'Album';src.mkdir();(src/'note.txt').write_text('original')
        with self.lib.database.connect() as c:
            for rel in ('Album/._01.flac','Album/.hidden/02.flac','Album/03.flac'):
                c.execute('INSERT INTO tracks(id,library_id,rel,available) VALUES(?,?,?,0)',(ident(self.t,rel),self.t,rel))
        with self.assertRaisesRegex(ValueError,'旧索引'):self.op('move','Album',target_library_id=self.t,target_path='')
        with self.lib.database.connect() as c:
            c.execute('DELETE FROM tracks WHERE id=?',(ident(self.t,'Album/03.flac'),))
        result=self.op('move','Album',target_library_id=self.t,target_path='')
        self.assertEqual(result['moved'],1);self.assertEqual((self.b/'Album'/'note.txt').read_text(),'original')

    def test_reject_conflicts_invalid_paths_and_busy_library(self):
        src=self.a/'Album';src.mkdir();(src/'Child').mkdir();(src/'song.txt').write_text('original')
        (self.b/'Album').mkdir();(self.b/'Album'/'song.txt').write_text('existing')
        with self.assertRaisesRegex(ValueError,'已存在'):self.op('move','Album',target_library_id=self.t,target_path='')
        self.assertEqual((self.b/'Album'/'song.txt').read_text(),'existing')
        for name in ('','..','x/y','x\\y','.hidden','x\x00y'):
            with self.subTest(name=name),self.assertRaises(ValueError):self.op('mkdir',name=name)
        for path in ('../outside',str(self.outside),'.hidden'):
            with self.subTest(path=path),self.assertRaises(ValueError):self.op('mkdir',path,name='escape')
        with self.assertRaises(ValueError):self.op('rename','',name='Root rename')
        with self.assertRaisesRegex(ValueError,'自身或子目录'):self.op('move','Album',target_library_id=self.r,target_path='Album/Child')
        with self.assertRaisesRegex(ValueError,'位置相同'):self.op('move','Album',target_library_id=self.r,target_path='')
        with self.assertRaisesRegex(ValueError,'类型已变化'):self.op('rename','Album/song.txt',True,name='wrong')
        (self.a/'Link').symlink_to(self.outside,target_is_directory=True)
        with self.assertRaises(ValueError):self.op('mkdir','Link',name='escape')
        with self.assertRaises(ValueError):self.op('move','Album/song.txt',False,target_library_id=self.r,target_path='Link')
        (src/'Link').symlink_to(self.outside,target_is_directory=True)
        with self.assertRaisesRegex(ValueError,'符号链接'):self.op('rename','Album',name='Other')
        self.assertFalse((self.a/'Other').exists());self.assertEqual(list(self.outside.iterdir()),[])
        self.lib.lock.acquire()
        try:
            with self.assertRaisesRegex(ValueError,'正在更新'):self.op('mkdir',name='blocked')
        finally:self.lib.lock.release()
        self.assertFalse((self.a/'blocked').exists())
        shutil.rmtree(self.b)
        with self.assertRaisesRegex(ValueError,'离线'):self.op('move','Album/song.txt',False,target_library_id=self.t,target_path='')
        self.assertEqual((src/'song.txt').read_text(),'original')

    def test_rollback_when_file_added_during_directory_move(self):
        src=self.a/'Album';src.mkdir();(src/'Empty').mkdir();(src/'note.txt').write_bytes(b'original')
        original=Path.rmdir
        def rmdir(path):
            if path==src:
                (src/'late.txt').write_bytes(b'new')
            return original(path)
        with patch.object(Path,'rmdir',rmdir):
            with self.assertRaises(OSError):self.op('move','Album',target_library_id=self.t,target_path='')
        self.assertEqual((src/'note.txt').read_bytes(),b'original');self.assertEqual((src/'late.txt').read_bytes(),b'new')
        self.assertTrue((src/'Empty').is_dir());self.assertFalse((self.b/'Album').exists())

    @unittest.skipUnless(shutil.which('ffmpeg'),'ffmpeg required')
    def test_index_and_personal_data_move_rollback(self):
        album=self.a/'Album';album.mkdir();(album/'Disc').mkdir();file=album/'Disc'/'Song.flac'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=frequency=440:duration=1:sample_rate=44100','-c:a','flac',str(file)],check=True)
        tags=FLAC(file);tags['artist']='Artist';tags['album']='Album';tags['title']='Song';tags.save()
        (file.with_suffix('.lrc')).write_text('[00:00.00]hello');(album/'Empty').mkdir()
        self.lib.scanner.scan();old=ident(self.r,'Album/Disc/Song.flac'); self.lib.favorites.favorite(old,True)
        legacy_play(self.lib,old,1)
        playlist=self.lib.playlists.create_playlist('Test')['id'];self.lib.playlists.add_items(playlist,[old]);item=self.lib.playlists.get(playlist)['items'][0]['item_id']
        save_lyric_offset(self.lib,old,123)
        album_id=self.lib.tracks.track(old)['album_id']
        self.lib.favorites.favorite_album(album_id,True)
        save_meta(self.lib,album_id,{}, {},[{'id':old,'meta':{'genre':['Rock']},'sources':{'genre':'apple'}}])
        with self.lib.database.connect() as c:c.execute('UPDATE tracks SET added_at=123456 WHERE id=?',(old,))
        digest=hashlib.sha256(file.read_bytes()).hexdigest()
        with self.assertRaisesRegex(ValueError,'扩展名'):self.op('rename','Album/Disc/Song.flac',False,name='Song.mp3')
        # A database failure rolls back all staged destination files.
        with self.lib.database.connect() as c:c.execute("CREATE TRIGGER block_move BEFORE DELETE ON tracks BEGIN SELECT RAISE(ABORT,'test'); END")
        with self.assertRaises(Exception):self.op('move','Album',target_library_id=self.t,target_path='')
        self.assertTrue(file.exists());self.assertFalse((self.b/'Album').exists());self.assertEqual(self.lib.collections.state()['favorites'],[old])
        self.assertEqual(self.lib.collections.state()['album_favorites'],[album_id])
        with self.lib.database.connect() as c:c.execute('DROP TRIGGER block_move')
        result=self.op('move','Album',target_library_id=self.t,target_path='');new=ident(self.t,'Album/Disc/Song.flac')
        self.assertEqual(result['tracks'],1);self.assertFalse(album.exists());dest=self.b/'Album'/'Disc'/'Song.flac'
        self.assertEqual(hashlib.sha256(dest.read_bytes()).hexdigest(),digest);self.assertTrue(dest.with_suffix('.lrc').exists())
        self.assertEqual(self.lib.tracks.track(new)['added_at'],123456);self.assertEqual(self.lib.collections.state(),{'album_favorites':[self.lib.tracks.track(new)['album_id']],'favorites':[new],'counts':{new:1}})
        self.assertEqual(self.lib.playlists.get(playlist)['items'][0]['item_id'],item);self.assertEqual(self.lib.playlists.get(playlist)['items'][0]['id'],new)
        self.assertEqual(lyric_offset(self.lib,new),123)
        self.assertEqual(self.lib.tracks.track(new)['track_meta']['meta'],{'genre':['Rock']})
        with self.lib.database.connect() as c:self.assertIsNone(c.execute('SELECT 1 FROM track_meta WHERE track_id=?',(old,)).fetchone())
        with self.assertRaises(KeyError):self.lib.tracks.track(old)
        self.assertEqual(self.lib.folders.folder(self.t,'Album',q='Song')[0]['track']['id'],new)
        # Single-file rename leaves LRC untouched and transfers the indexed track.
        self.op('rename','Album/Disc/Song.flac',False,root=self.t,name='Renamed.flac');renamed=ident(self.t,'Album/Disc/Renamed.flac')
        self.assertEqual(self.lib.collections.state()['favorites'],[renamed]);self.assertTrue(dest.with_suffix('.lrc').exists())
        self.assertFalse(dest.exists());self.assertEqual(hashlib.sha256(dest.with_name('Renamed.flac').read_bytes()).hexdigest(),digest)

    @unittest.skipUnless(shutil.which('ffmpeg'),'ffmpeg required')
    def test_cross_library_move_preserves_fields_and_target_product(self):
        from backend.metadata.repository import identifiers_for, get_meta
        from backend.metadata.repository import saved
        for root,name in ((self.a,'Old'),(self.b,'Target')):
            path=root/(name+'.flac')
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=frequency=440:duration=1','-c:a','flac',str(path)],check=True)
            tags=FLAC(path);tags['artist']='Artist';tags['album']='Album';tags['title']=name;tags.save()
        self.lib.scanner.scan()
        old=ident(self.r,'Old.flac');target=ident(self.t,'Target.flac')
        a=self.lib.tracks.track(old)['album_id'];b=self.lib.tracks.track(target)['album_id']
        self.assertNotEqual(a,b)
        save_meta(self.lib,a,{'description':'Old intro'},{'description':'apple'},identifier_changes={'apple':{'id':'123'}})
        from backend.metadata.repository import upsert_track
        with self.lib.database.connect() as c:
            upsert_track(c, old, {'meta': {'composer': ['Composer']}, 'sources': {'composer': 'apple'}})
        save_meta(self.lib,b,{'copyright':'Rights'},{'copyright':'apple'},identifier_changes={'apple':{'id':'456'}})
        digest=hashlib.sha256((self.a/'Old.flac').read_bytes()).hexdigest()
        self.op('move','Old.flac',False,target_library_id=self.t,target_path='')
        new=ident(self.t,'Old.flac')
        self.assertFalse((self.a/'Old.flac').exists())
        self.assertEqual(hashlib.sha256((self.b/'Old.flac').read_bytes()).hexdigest(),digest)
        with self.lib.database.connect() as c:
            self.assertEqual(identifiers_for(c,b),{'apple':{'id':'456'}})
            self.assertEqual(get_meta(c,b)['meta'],{'description':'Old intro','copyright':'Rights'})
            self.assertEqual(saved(c,new),{'meta':{'composer':['Composer']},'sources':{'composer':'apple'}})
            self.assertEqual(get_meta(c,a)['meta'],{})

    def test_unindexed_audio_keeps_unindexed_status(self):
        (self.a/'bad.flac').write_bytes(b'not parsed yet')
        result=self.op('move','bad.flac',False,target_library_id=self.t,target_path='')
        self.assertEqual(result['tracks'],0);self.assertEqual((self.b/'bad.flac').read_bytes(),b'not parsed yet');self.assertEqual(self.lib.discovery.stats()['tracks'],0)


@unittest.skipUnless(create_app,'Flask required')
class FileLocationApiTests(unittest.TestCase):
    def test_authenticated_write_and_conflict(self):
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp);music=base/'music';music.mkdir()
            with contextlib.redirect_stdout(io.StringIO()):app=create_app({'TESTING':True,'ADMIN_TOKEN':'x'*32,'SECRET_KEY':'z'*64,'DATA_DIR':str(base/'data'),'CONFIG_FILE':str(base/'data/config.json')})
            self.addCleanup(app.extensions['streaming'].close)
            lib=app.extensions['library'];lib.settings.set_config({'libraries':[{'path':str(music)}]});root=lib.settings.enabled_libraries()[0]['id']
            c=app.test_client();h={'Authorization':'Bearer '+'x'*32};url='/api/folders/operate';data={'action':'mkdir','library_id':root,'path':'','name':'New'}
            self.assertEqual(c.post(url,json=data).status_code,401)
            self.assertEqual(c.post(url,json=data,headers=h).json['path'],'New')
            self.assertEqual(c.post(url,json=data,headers=h).status_code,400)
            self.assertEqual(c.get('/api/folders/'+root,headers=h).json[0]['name'],'New')
