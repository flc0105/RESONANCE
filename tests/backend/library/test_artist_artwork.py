import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from backend.library.service import Library
from backend.media.artwork import cache_image


def image_bytes(color, size=(1600, 1600), fmt='PNG'):
    stream = io.BytesIO()
    Image.new('RGB', size, color).save(stream, fmt)
    return stream.getvalue()


class ArtistArtworkTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.lib = Library(self.base/'data', self.base/'config.json')
        with self.lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('r','r',str(self.lib.data.parent / 'fixture-r')))
        self.art = self.lib.artist_artwork
        self.raw = image_bytes('blue', (3000,3000), 'JPEG')
        self.key = hashlib.sha256(self.raw).hexdigest()
        self.default = cache_image(self.raw, self.lib.art)
        with self.lib.database.connect() as c:
            c.executemany('INSERT INTO tracks(id,library_id,rel,artist,title,album,cover,available) VALUES(?,?,?,?,?,?,?,1)', [
                ('1','r','a.flac','A / B','Track','Album',self.default),
                ('2','r','b.flac','Other','Track','Album',self.default)])
            self.lib.artists.rebuild(c,self.lib.artists.rules)

    def row(self, artist='A / B'):
        return next(r for r in self.lib.artist_queries.facets('artist') if r['name']==artist)

    def identity(self, name='A / B'):
        return self.row(name)['id']

    def test_track_cover_only_uses_associated_custom_previews(self):
        from backend.library.artists.rules import ArtistRules
        with self.lib.database.connect() as c:
            self.lib.artists.rebuild(c, ArtistRules({'separators': [' / ']}))
        self.assertIsNone(self.art.track_cover('1'))
        self.assertIsNone(self.art.track_cover('missing'))
        self.art.replace(self.identity('Other'), self.raw, 'other.jpg')
        self.assertIsNone(self.art.track_cover('1'))
        self.assertEqual(self.art.track_cover('2'), 'artist-'+self.key)
        self.art.replace(self.identity('B'), self.raw, 'b.jpg')
        self.assertEqual(self.art.track_cover('1'), 'artist-'+self.key)
        raw = image_bytes('red')
        first = 'artist-'+hashlib.sha256(raw).hexdigest()
        self.art.replace(self.identity('A'), raw, 'a.png')
        self.assertLess(self.identity('A'), self.identity('B'))
        self.assertEqual(self.art.track_cover('1'), first)
        self.art.preview_path(first).unlink()
        self.assertEqual(self.art.track_cover('1'), 'artist-'+self.key)
        self.art.delete(self.identity('B'))
        self.assertIsNone(self.art.track_cover('1'))

    def test_original_preview_restart_and_delete(self):
        self.assertEqual(self.row()['cover'], self.default)
        self.assertFalse(self.row()['custom_avatar'])
        self.art.replace(self.identity('A / B'),self.raw,'../高清图.jpeg')
        self.assertEqual(self.row()['cover'],'artist-'+self.key)
        self.assertTrue(self.row()['custom_avatar'])
        original,name=self.art.original(self.identity('A / B'))
        self.assertEqual(name,'高清图.jpg'); self.assertEqual(original.read_bytes(),self.raw)
        preview=self.art.preview_path('artist-'+self.key)
        with Image.open(preview) as img:
            self.assertEqual(img.size,(640,640)); self.assertEqual(img.format,'JPEG')
        self.assertEqual(self.row('Other')['cover'],self.default)
        self.assertEqual(self.lib.tracks.tracks()['items'][0]['cover'],self.default)
        self.lib=Library(self.base/'data',self.base/'config.json'); self.art=self.lib.artist_artwork
        with self.lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('r','r',str(self.lib.data.parent / 'fixture-r')))
        self.assertEqual(self.row()['cover'],'artist-'+self.key)
        self.art.delete(self.identity('A / B'))
        self.assertEqual(self.row()['cover'],self.default); self.assertFalse(self.row()['custom_avatar'])
        self.assertFalse(original.exists());self.assertFalse(preview.exists());self.assertEqual(list(self.art.directory.iterdir()),[])
        self.assertTrue((self.lib.art/(self.default+'.jpg')).is_file())

    def test_shared_then_replace_and_remove_last_reference(self):
        self.art.replace(self.identity('A / B'),self.raw,'a.jpg');self.art.replace(self.identity('Other'),self.raw,'b.jpg')
        self.assertEqual(len(list(self.art.directory.iterdir())),1)
        replacement=image_bytes('red')
        self.art.replace(self.identity('A / B'),replacement,'new.png')
        self.assertTrue((self.art.directory/self.key).is_dir())
        self.art.delete(self.identity('Other'));self.assertFalse((self.art.directory/self.key).exists())
        new_key=hashlib.sha256(replacement).hexdigest()
        self.art.replace(self.identity('A / B'),replacement,'new.png')
        self.assertEqual([p.name for p in self.art.directory.iterdir()],[new_key])
        self.art.replace(self.identity('A / B'),self.raw,'a.jpg')
        self.assertFalse((self.art.directory/new_key).exists())
        self.art.delete(self.identity('A / B'));self.assertEqual(list(self.art.directory.iterdir()),[])

    def test_invalid_upload_leaves_existing_asset(self):
        self.art.replace(self.identity('A / B'),self.raw,'a.jpg')
        for raw in (b'', b'not an image', image_bytes('green',fmt='GIF')):
            with self.assertRaises(ValueError): self.art.replace(self.identity('A / B'),raw,'a.jpg')
        from unittest.mock import patch
        with patch('backend.media.artist_artwork.MAX_BYTES', 8):
            with self.assertRaises(ValueError): self.art.replace(self.identity('A / B'),self.raw,'a.jpg')
        with self.assertRaises(KeyError): self.art.replace(999999,image_bytes('red'),'a.png')
        with self.assertRaises(KeyError): self.art.preview_path('artist-../outside')
        self.assertEqual(self.row()['cover'],'artist-'+self.key)
        self.assertEqual([p.name for p in self.art.directory.iterdir()],[self.key])

    def test_missing_preview_fallback_and_orphan_recovery(self):
        self.art.replace(self.identity('A / B'),self.raw,'a.jpg');self.art.preview_path('artist-'+self.key).unlink()
        self.assertEqual(self.row()['cover'],self.default);self.assertTrue(self.row()['custom_avatar'])
        self.art.replace(self.identity('A / B'),self.raw,'a.jpg');self.assertEqual(self.row()['cover'],'artist-'+self.key)
        orphan=self.art.directory/('f'*64);orphan.mkdir();(orphan/'original.jpg').write_bytes(b'orphan')
        staging=self.art.directory/'.upload-interrupted';staging.mkdir()
        Library(self.base/'data',self.base/'config.json')
        self.assertFalse(orphan.exists());self.assertFalse(staging.exists());self.assertTrue((self.art.directory/self.key).exists())

    def test_artist_pins_sort_persist_and_survive_avatar_removal(self):
        with self.lib.database.connect() as c:
            c.executemany('INSERT INTO tracks(id,library_id,rel,artist,title,album,available) VALUES(?,?,?,?,?,?,1)', [
                ('3','r','z.flac','zebra','T','Album'), ('4','r','b2.flac','beta','T','Album'),
                ('5','r','a2.flac','Alpha','T','Album')])
            self.lib.artists.rebuild(c,self.lib.artists.rules)
        baseline = [r['name'] for r in self.lib.artist_queries.facets('artist')]
        sources = self.lib.discovery.sources()
        self.assertEqual(baseline, ['A / B','Alpha','beta','Other','zebra'])
        self.assertTrue(all(not r['pinned'] for r in self.lib.artist_queries.facets('artist')))
        for name in ('zebra','Other','beta','Other'):
            self.assertEqual(self.lib.artists.set_pin(self.identity(name),True),{'pinned':True})
        rows = self.lib.artist_queries.facets('artist')
        self.assertEqual([r['name'] for r in rows],['beta','Other','zebra','A / B','Alpha'])
        self.assertEqual([r['pinned'] for r in rows],[True,True,True,False,False])
        self.art.replace(self.identity('Other'),self.raw,'a.jpg'); self.art.delete(self.identity('Other'))
        self.assertTrue(self.row('Other')['pinned']); self.assertFalse(self.row('Other')['custom_avatar'])
        self.lib = Library(self.base/'data',self.base/'config.json')
        with self.lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('r','r',str(self.lib.data.parent / 'fixture-r')))
        self.assertEqual([r['name'] for r in self.lib.artist_queries.facets('artist')],['beta','Other','zebra','A / B','Alpha'])
        with self.lib.database.connect() as c:
            c.execute("UPDATE tracks SET available=0 WHERE artist='Other'")
        self.assertNotIn('Other',[r['name'] for r in self.lib.artist_queries.facets('artist')])
        with self.lib.database.connect() as c:
            c.execute("UPDATE tracks SET available=1 WHERE artist='Other'")
        self.assertTrue(self.row('Other')['pinned'])
        for name in ('beta','zebra','Other','Other'):
            self.assertEqual(self.lib.artists.set_pin(self.identity(name),False),{'pinned':False})
        self.assertEqual([r['name'] for r in self.lib.artist_queries.facets('artist')],baseline)
        self.assertEqual(self.lib.discovery.sources(),sources)
        for name,value in [('',True),(self.identity('Other'),'false'),(self.identity('Other'),1),(self.identity('Other'),None)]:
            with self.assertRaises(ValueError): self.lib.artists.set_pin(name,value)
        with self.assertRaises(KeyError): self.lib.artists.set_pin(999999,True)
        with self.lib.database.connect() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM artists WHERE pinned=1').fetchone()[0],0)
