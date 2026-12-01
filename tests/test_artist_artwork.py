import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from backend.library import Library
from backend.artwork import cache_image, MAX_BYTES


def image_bytes(color, size=(1600, 1600), fmt='PNG'):
    stream = io.BytesIO()
    Image.new('RGB', size, color).save(stream, fmt)
    return stream.getvalue()


class ArtistArtworkTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.lib = Library(self.base/'data', self.base/'config.json')
        self.art = self.lib.artist_artwork
        self.raw = image_bytes('blue', (3000,3000), 'JPEG')
        self.key = hashlib.sha256(self.raw).hexdigest()
        self.default = cache_image(self.raw, self.lib.art)
        with self.lib.db() as c:
            c.executemany('INSERT INTO tracks(id,root,rel,artist,title,album,cover,available) VALUES(?,?,?,?,?,?,?,1)', [
                ('1','r','a.flac','A / B','Track','Album',self.default),
                ('2','r','b.flac','Other','Track','Album',self.default)])

    def row(self, artist='A / B'):
        return next(r for r in self.lib.facets('artist') if r['name']==artist)

    def test_original_preview_restart_and_delete(self):
        self.assertEqual(self.row()['cover'], self.default)
        self.assertFalse(self.row()['custom_avatar'])
        self.art.replace('A / B',self.raw,'../高清图.jpeg')
        self.assertEqual(self.row()['cover'],'artist-'+self.key)
        self.assertTrue(self.row()['custom_avatar'])
        original,name=self.art.original('A / B')
        self.assertEqual(name,'高清图.jpg'); self.assertEqual(original.read_bytes(),self.raw)
        preview=self.art.preview_path('artist-'+self.key)
        with Image.open(preview) as img:
            self.assertEqual(img.size,(640,640)); self.assertEqual(img.format,'JPEG')
        self.assertEqual(self.row('Other')['cover'],self.default)
        self.assertEqual(self.lib.tracks()['items'][0]['cover'],self.default)
        self.lib=Library(self.base/'data',self.base/'config.json'); self.art=self.lib.artist_artwork
        self.assertEqual(self.row()['cover'],'artist-'+self.key)
        self.art.delete('A / B')
        self.assertEqual(self.row()['cover'],self.default); self.assertFalse(self.row()['custom_avatar'])
        self.assertFalse(original.exists());self.assertFalse(preview.exists());self.assertEqual(list(self.art.directory.iterdir()),[])
        self.assertTrue((self.lib.art/(self.default+'.jpg')).is_file())

    def test_shared_then_replace_and_remove_last_reference(self):
        self.art.replace('A / B',self.raw,'a.jpg');self.art.replace('Other',self.raw,'b.jpg')
        self.assertEqual(len(list(self.art.directory.iterdir())),1)
        replacement=image_bytes('red')
        self.art.replace('A / B',replacement,'new.png')
        self.assertTrue((self.art.directory/self.key).is_dir())
        self.art.delete('Other');self.assertFalse((self.art.directory/self.key).exists())
        new_key=hashlib.sha256(replacement).hexdigest()
        self.art.replace('A / B',replacement,'new.png')
        self.assertEqual([p.name for p in self.art.directory.iterdir()],[new_key])
        self.art.replace('A / B',self.raw,'a.jpg')
        self.assertFalse((self.art.directory/new_key).exists())
        self.art.delete('A / B');self.assertEqual(list(self.art.directory.iterdir()),[])

    def test_invalid_upload_leaves_existing_asset(self):
        self.art.replace('A / B',self.raw,'a.jpg')
        for raw in (b'', b'not an image', b'0'*(MAX_BYTES+1),image_bytes('green',fmt='GIF')):
            with self.assertRaises(ValueError): self.art.replace('A / B',raw,'a.jpg')
        with self.assertRaises(KeyError): self.art.replace('Absent',image_bytes('red'),'a.png')
        with self.assertRaises(KeyError): self.art.preview_path('artist-../outside')
        self.assertEqual(self.row()['cover'],'artist-'+self.key)
        self.assertEqual([p.name for p in self.art.directory.iterdir()],[self.key])

    def test_missing_preview_fallback_and_orphan_recovery(self):
        self.art.replace('A / B',self.raw,'a.jpg');self.art.preview_path('artist-'+self.key).unlink()
        self.assertEqual(self.row()['cover'],self.default);self.assertTrue(self.row()['custom_avatar'])
        self.art.replace('A / B',self.raw,'a.jpg');self.assertEqual(self.row()['cover'],'artist-'+self.key)
        orphan=self.art.directory/('f'*64);orphan.mkdir();(orphan/'original.jpg').write_bytes(b'orphan')
        staging=self.art.directory/'.upload-interrupted';staging.mkdir()
        Library(self.base/'data',self.base/'config.json')
        self.assertFalse(orphan.exists());self.assertFalse(staging.exists());self.assertTrue((self.art.directory/self.key).exists())
