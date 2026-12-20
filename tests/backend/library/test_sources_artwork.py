import hashlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from shutil import which

from mutagen.flac import FLAC, Picture
from PIL import Image
from backend.library.sources import detect_source
from backend.library.service import Library


class SourceTests(unittest.TestCase):
    def test_platform_rules_before_folders(self):
        cases = [({'45b1d925-1448-5784-b4da-b89901050a13':['10006001']}, 'mora'),
                 ({'comment':['Brought to you by OTOTOY.JP']}, 'OTOTOY'),
                 ({'comment':['https://open.qobuz.com/album/Abc']}, 'Qobuz')]
        for fields, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(detect_source(fields,'Album [YouTube]/track.flac'),expected)
        self.assertEqual(detect_source({'comment':['Brought to you by OTOTOY.JP x'],'description':['Interprètes']},'a.flac'),'OTOTOY')

    def test_fallback_only_directory(self):
        self.assertEqual(detect_source({'source':['mora'],'source_url':['qobuz.com'],'comment':['mora']},'a.flac'),'Unknown')
        self.assertEqual(detect_source({},'Japanese/Album [ototoy]/x.flac'),'ototoy')
        self.assertEqual(detect_source({},'x [mora].flac'),'Unknown')
        self.assertEqual(detect_source({},'Outer [mora]/Inner [Qobuz]/x.flac'),'Qobuz')
        self.assertEqual(detect_source({'comment':['not Brought to you by OTOTOY.JP'],'description':['other Interprètes']},'a.flac'),'Unknown')

    def test_raw_directory_labels(self):
        for path, expected in [
            ('957 - ラストシーン. (2025) [AMZ] [FLAC 24-48]/01.flac', 'AMZ'),
            ('tuki. - 15 (2025) [QBZ] [FLAC 16-44+24-48]/Disc 1/01.flac', 'QBZ'),
            ('Outer [AMZ]/Inner [My Custom 源]/x.flac', 'My Custom 源'),
            ('Outer [AMZ]/Inner []/x.flac', 'AMZ'),
            ('Album [FLAC 24-48]/x.flac', 'FLAC 24-48'),
            ('Album/x [AMZ].flac', 'Unknown'),
        ]:
            with self.subTest(path=path):
                self.assertEqual(detect_source({}, path), expected)


@unittest.skipUnless(which('ffmpeg'),'ffmpeg needed for synthetic fixture')
class ArtworkTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup); base=Path(temp.name)
        self.music=base/'music'; self.album=self.music/'Album [mora]'; self.album.mkdir(parents=True)
        self.file=self.album/'01.flac'; self.external=self.album/'cover.jpg'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=duration=0.1','-c:a','flac',str(self.file)],check=True)
        a=FLAC(self.file); a['TITLE']='Title'; a['ALBUM']='Album'; a['COMMENT']='Brought to you by OTOTOY.JP original'
        b=io.BytesIO(); Image.new('RGB',(100,100),'blue').save(b,'PNG'); pic=Picture(); pic.type=3; pic.data=b.getvalue(); pic.mime='image/png'; pic.width=100; pic.height=100; pic.depth=24; a.add_picture(pic); a.save()
        self.embedded=hashlib.sha256(pic.data).hexdigest(); self.digest=hashlib.sha256(self.file.read_bytes()).hexdigest()
        self.lib=Library(base/'data',base/'config.json'); self.lib.settings.set_config({'libraries':[{'path':str(self.music),'name':'Music'}]})
    def make_cover(self,color):
        Image.new('RGB',(32,32),color).save(self.external,'JPEG'); return hashlib.sha256(self.external.read_bytes()).hexdigest()
    def scan(self):
        self.lib.scanner.scan(); self.assertEqual(self.lib.scanner.scan_status()['error_count'],0); track=self.lib.tracks.tracks()['items'][0]; self.assertEqual(hashlib.sha256(self.file.read_bytes()).hexdigest(),self.digest); self.assertEqual(track['source'],'OTOTOY'); return track
    def test_priority_and_incremental_changes(self):
        first=self.make_cover('red'); t=self.scan(); self.assertEqual(t['cover'],first)
        self.scan(); self.assertEqual(self.lib.scanner.scan_status()['indexed'],0)
        second=self.make_cover('green'); self.assertNotEqual(first,second); self.assertEqual(self.scan()['cover'],second)
        cfg=self.lib.settings.config(); cfg['artwork']['priority']='embedded'; self.lib.settings.set_config(cfg); self.assertEqual(self.scan()['cover'],self.embedded)
        cfg['artwork']['priority']='directory'; self.lib.settings.set_config(cfg); self.assertEqual(self.scan()['cover'],second)
        self.external.write_bytes(b'invalid image'); self.assertEqual(self.scan()['cover'],self.embedded)
        self.external.unlink(); self.assertEqual(self.scan()['cover'],self.embedded)
        self.assertEqual(self.scan()['id'],t['id'])
    def test_source_policy_refreshes_unchanged_audio(self):
        audio=FLAC(self.file); del audio['COMMENT']; audio.save()
        album=self.album.with_name('Album [AMZ] [FLAC 24-48]'); self.album.rename(album)
        self.file=album/self.file.name
        before=self.file.read_bytes()
        self.lib.scanner.scan(); track=self.lib.tracks.tracks()['items'][0]
        self.assertEqual(track['source'],'AMZ')
        with self.lib.database.connect() as db:
            db.execute("UPDATE tracks SET source='Unknown', index_stamp='1:' || substr(index_stamp,3)")
        self.lib.scanner.scan(); self.assertEqual(self.lib.scanner.scan_status()['indexed'],1)
        self.assertEqual(self.lib.tracks.track(track['id'])['source'],'AMZ')
        self.lib.scanner.scan(); self.assertEqual(self.lib.scanner.scan_status()['indexed'],0)
        self.assertEqual(self.file.read_bytes(),before)

    def test_source_reclassification_leaves_album_data_outside_standard_maintenance(self):
        from backend.metadata import repository as metadata
        from backend.collections.favorites import repository as favorites
        initial=self.scan()
        with self.lib.database.connect() as c:
            c.execute("UPDATE tracks SET album_id='old',source='Unknown',index_stamp='2:old'")
            metadata.upsert_album(c,'old',{'description':'Keep'},{'description':'custom'},{'mora':'product'})
            favorites.insert_album(c,'old')
        updated=self.scan()
        self.assertEqual(updated['album_id'],initial['album_id'])
        with self.lib.database.connect() as c:
            self.assertEqual(metadata.get_meta(c,'old')['meta'],{'description':'Keep'})
            self.assertEqual(metadata.identifiers_for(c,'old'),{'mora':'product'})
            self.assertIsNotNone(favorites.album_favorite(c,'old'))
            self.assertIsNone(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='source_album_moves'").fetchone())
        self.assertEqual(self.lib.library_maintenance.albums()['total'],0)

    def test_existing_index_and_config_defaults(self):
        cfg=self.lib.settings.config(); cfg.pop('artwork'); cfg.pop('libraries'); self.lib.settings.config_file.write_text(json.dumps(cfg))
        self.assertEqual(self.lib.settings.config()['artwork']['priority'],'directory')
        self.scan()
        # Invalidate the current index stamp without changing the canonical schema.
        with self.lib.database.connect() as db:
            db.execute("UPDATE tracks SET source='mora',index_stamp=''")
        self.lib=Library(self.lib.data,self.lib.settings.config_file)
        self.assertEqual(self.scan()['source'],'OTOTOY'); self.assertEqual(self.lib.scanner.scan_status()['indexed'],1)

if __name__=='__main__': unittest.main()
