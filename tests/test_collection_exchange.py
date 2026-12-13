import json
import tempfile
import unittest
from pathlib import Path

from backend.collections.exchange import export_collection, parse_collection, preview_import
from backend.library.service import Library
from backend.collections.errors import DuplicatePlaylistTrack


class CollectionExchangeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.dirs = [base/'music', base/'cd']
        for directory in self.dirs:
            directory.mkdir()
        self.lib = Library(base/'data', base/'config.json')
        self.lib.settings.set_config({'roots': [{'name': name, 'path': str(p)} for name,p in zip(('Music','CD'), self.dirs)]})
        self.roots = [r['id'] for r in self.lib.settings.roots()]
        self.add('a', 'Ref:rain', 'Aimer', 'Penny Rain', 'new/01.flac')
        self.add('b', 'Brave Shine', 'Aimer', 'daydream', 'new/02.flac')
        self.add('c', 'Ref:rain', 'Aimer', 'Penny Rain', '01.flac', root=1)
        self.add('d', '夜', 'Café', 'Album', '03.flac', root=1)
        self.add('e', 'Ref:rain', 'Aimer', 'Other Album', '04.flac', root=1)

    def add(self, tid, title, artist, album, rel, root=0, available=1):
        path = self.dirs[root]/rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'fixture; no media parsing required')
        with self.lib.database.connect() as c:
            self.lib.indexer.index_track(c, dict(id=tid, root=self.roots[root], rel=rel, title=title, artist=artist,
                album=album, albumartist=artist, available=available, duration=290, codec='FLAC', bits=24,
                rate=96000, source='mora' if root==0 else 'CD', tags='[]', album_id=album))

    def entry(self, **kwargs):
        return dict(dict(library_id=self.roots[0],relative_path='new/01.flac',title='Ref:rain',artist='Aimer',album='Penny Rain'),**kwargs)

    def doc(self, entries, kind='resonance.playlist'):
        return json.dumps(dict(format=kind,name='Aimer Favorites',tracks=entries), ensure_ascii=False)

    def match(self, entries, mode='metadata'):
        return preview_import(self.lib,self.doc(entries),'json',mode)

    def test_exact_flat_schema_order_and_favorites(self):
        pl=self.lib.playlists.create_playlist('Aimer Favorites');self.lib.playlists.add_items(pl['id'],['d','b','a'])
        result=json.loads(export_collection(self.lib,'playlist',pl['id'],'json')['text'])
        self.assertEqual(set(result),{'format','name','tracks'})
        self.assertEqual(result['format'],'resonance.playlist')
        self.assertEqual(result['name'],'Aimer Favorites')
        self.assertEqual([r['title'] for r in result['tracks']],['夜','Brave Shine','Ref:rain'])
        self.assertEqual(result['tracks'][-1],self.entry())
        self.lib.collections.favorite('b',True);self.lib.collections.favorite('d',True)
        fav=json.loads(export_collection(self.lib,'favorites',None,'json')['text'])
        self.assertEqual(fav['format'],'resonance.favorites')
        self.assertEqual([r['title'] for r in fav['tracks']],['Brave Shine','夜'])
        self.assertEqual(set(fav['tracks'][0]),set(self.entry()))

    def test_modes_are_independent_and_metadata_uses_all_three_fields(self):
        changed=self.entry(library_id='old-drive',relative_path='old/location.flac')
        wrong_meta=self.entry(title='Brave Shine',album='daydream')
        metadata=self.match([changed,wrong_meta,self.entry(artist=' cafe\u0301 ',title='夜',album='ALBUM'),self.entry(album='Unknown')])
        self.assertEqual([x['candidates'] for x in metadata['entries']],[['a','c'] if self.roots[0]<self.roots[1] else ['c','a'],['b'],['d'],[]])
        paths=self.match([changed,wrong_meta],mode='path')
        self.assertEqual([x['candidates'] for x in paths['entries']],[[],['a']])
        self.assertEqual(metadata['candidates']['c']['source'],'CD')
        self.assertEqual(metadata['candidates']['a']['rel'],'new/01.flac')
        self.assertEqual(self.lib.playlists.list(),[])

    def test_m3u8_absolute_order_no_fallback(self):
        pl=self.lib.playlists.create_playlist('test');self.lib.playlists.add_items(pl['id'],['d','b'])
        text=export_collection(self.lib,'playlist',pl['id'],'m3u8')['text']
        self.assertTrue(text.startswith('#EXTM3U\n#EXTINF:290,Café - 夜\n'))
        self.assertEqual([x['candidates'] for x in preview_import(self.lib,text,'m3u8','path')['entries']],[['d'],['b']])
        # EXTINF is not used as matching information.
        missing=f'#EXTM3U\n#EXTINF:290,Aimer - Ref:rain\n{self.dirs[0]}/missing.flac\n'
        self.assertEqual(preview_import(self.lib,missing,'m3u8','path')['entries'][0]['candidates'],[])
        self.assertEqual(preview_import(self.lib,text.replace('\n','\r\n'),'m3u8','path')['entries'][0]['candidates'],['d'])
        for invalid in ('relative.flac','https://example.com/a.flac','/music/../a.flac'):
            with self.assertRaises(ValueError): preview_import(self.lib,invalid,'m3u8','path')
        with self.assertRaises(ValueError): preview_import(self.lib,text,'m3u8','metadata')

    def test_import_transaction_and_existing_duplicate_rules(self):
        out=self.lib.playlists.import_collection('new',['c','a','c','b'],name='Imported')
        self.assertEqual((out['added'],out['duplicates']),(3,1))
        pid=out['playlist_id'];self.assertEqual([x['id'] for x in self.lib.playlists.get(pid)['items']],['c','a','b'])
        out=self.lib.playlists.import_collection('playlist',['a','d'],playlist_id=pid)
        self.assertEqual((out['added'],out['duplicates']),(1,1))
        self.assertEqual([x['id'] for x in self.lib.playlists.get(pid)['items']],['c','a','b','d'])
        with self.assertRaises(DuplicatePlaylistTrack): self.lib.playlists.add_items(pid,['a','e'])
        self.assertEqual(len(self.lib.playlists.get(pid)['items']),4)
        self.lib.collections.favorite('e',True)
        out=self.lib.playlists.import_collection('favorites',['b','a','b','e'])
        self.assertEqual((out['added'],out['duplicates']),(2,2))
        self.assertEqual(self.lib.collections.state()['favorites'][:2],['b','a'])
        self.assertEqual(set(self.lib.collections.state()['favorites']),{'a','b','e'})
        with self.assertRaises(ValueError): self.lib.playlists.import_collection('new',['a','missing'],name='No partial')
        self.assertEqual(len(self.lib.playlists.list()),1)

    def test_unavailable_stale_and_invalid_inputs(self):
        (self.dirs[0]/'new/01.flac').unlink()
        self.assertEqual(self.match([self.entry()],'path')['entries'][0]['candidates'],[])
        self.assertEqual(self.match([self.entry()])['entries'][0]['candidates'],['c'])
        with self.assertRaises(ValueError): self.lib.playlists.import_collection('new',['a'],name='Stale')
        self.assertEqual(self.lib.playlists.list(),[])
        malformed=json.loads(self.doc([self.entry()]));malformed['version']=1
        with self.assertRaises(ValueError): parse_collection(json.dumps(malformed),'json')
        malformed.pop('version');malformed['tracks'][0]['duration']=10
        with self.assertRaises(ValueError): parse_collection(json.dumps(malformed),'json')
        with self.assertRaises(ValueError): self.match([self.entry(title=1)])
        with self.assertRaises(ValueError): self.lib.playlists.import_collection('new',[],name='Empty')
        self.lib.lock.acquire()
        try:
            with self.assertRaises(ValueError): self.lib.playlists.import_collection('favorites',['b'])
        finally: self.lib.lock.release()

    def test_export_unavailable_reference_and_removed_root(self):
        self.lib.collections.favorite('c',True)
        self.lib.settings.set_config({'roots':[{'name':'Music','path':str(self.dirs[0])}]})
        self.assertEqual(json.loads(export_collection(self.lib,'favorites',None,'json')['text'])['tracks'][0]['library_id'],self.roots[1])
        with self.assertRaises(ValueError): export_collection(self.lib,'favorites',None,'m3u8')
        self.assertEqual(self.match([self.entry(library_id=self.roots[1],relative_path='01.flac')],'path')['entries'][0]['candidates'],[])

    def test_favorite_export_order_matches_listing_and_roundtrips(self):
        # Deliberately make favorite time differ from album order, including timestamp ties.
        for t in ('b','d','a','e','c'):
            self.lib.collections.favorite(t,True)
        with self.lib.database.connect() as db:
            db.execute("UPDATE favorites SET added='2026-01-01' WHERE track_id IN ('a','c')")
            db.execute("UPDATE favorites SET added='2026-02-01' WHERE track_id IN ('b','d','e')")
            db.execute("UPDATE tracks SET added_at=123 WHERE id='b'")
        for sort in ('','artist','title','plays','recent','favorite_added'):
            expected=[r['id'] for r in self.lib.queries.tracks(favorite=True,sort=sort)['items']]
            for fmt in ('json','m3u8'):
                with self.subTest(sort=sort,fmt=fmt):
                    text=export_collection(self.lib,'favorites',None,fmt,sort)['text']
                    ids=[row['candidates'][0] for row in preview_import(self.lib,text,fmt,'path')['entries']]
                    self.assertEqual(ids,expected)
                    pid=self.lib.playlists.import_collection('new',ids,name='roundtrip')['playlist_id']
                    self.assertEqual([r['id'] for r in self.lib.playlists.get(pid)['items']],expected)
        self.assertNotEqual([r['id'] for r in self.lib.queries.tracks(favorite=True)['items']],
                            [r['id'] for r in self.lib.queries.tracks(favorite=True,sort='favorite_added')['items']])

    def test_batch_remove_is_scoped_and_atomic(self):
        pid=self.lib.playlists.create_playlist('source')['id']; other=self.lib.playlists.create_playlist('other')['id']
        self.lib.playlists.add_items(pid,['c','b','a','d']); self.lib.playlists.add_items(other,['b','d'])
        self.lib.collections.favorite('b',True)
        items=self.lib.playlists.get(pid)['items']; foreign=self.lib.playlists.get(other)['items'][0]['item_id']
        for invalid in ([items[0]['item_id'],foreign],[items[0]['item_id'],99999],[],[True],['1']):
            with self.assertRaises(ValueError): self.lib.playlists.remove_items(pid,invalid)
            self.assertEqual([t['id'] for t in self.lib.playlists.get(pid)['items']],['c','b','a','d'])
        self.lib.playlists.remove_items(pid,[items[1]['item_id'],items[3]['item_id']])
        self.assertEqual([t['id'] for t in self.lib.playlists.get(pid)['items']],['c','a'])
        self.assertEqual([t['id'] for t in self.lib.playlists.get(other)['items']],['b','d'])
        self.assertIn('b',self.lib.collections.state()['favorites'])
        self.assertTrue((self.dirs[0]/'new/02.flac').exists())
        self.lib.playlists.add_items(pid,['e'])
        self.assertEqual([t['id'] for t in self.lib.playlists.get(pid)['items']],['c','a','e'])
        self.lib.playlists.remove_item(pid,items[1]['item_id'])  # Existing single removal remains idempotent.
