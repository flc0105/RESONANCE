import json
import tempfile
import unittest
from pathlib import Path

from backend.collection_exchange import export_collection, parse_collection, preview_import
from backend.library import Library, DuplicatePlaylistTrack


class CollectionExchangeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.dirs = [base/'music', base/'cd']
        for directory in self.dirs:
            directory.mkdir()
        self.lib = Library(base/'data', base/'config.json')
        self.lib.set_config({'roots': [{'name': name, 'path': str(p)} for name,p in zip(('Music','CD'), self.dirs)]})
        self.roots = [r['id'] for r in self.lib.roots()]
        self.add('a', 'Ref:rain', 'Aimer', 'Penny Rain', 'new/01.flac')
        self.add('b', 'Brave Shine', 'Aimer', 'daydream', 'new/02.flac')
        self.add('c', 'Ref:rain', 'Aimer', 'Penny Rain', '01.flac', root=1)
        self.add('d', '夜', 'Café', 'Album', '03.flac', root=1)
        self.add('e', 'Ref:rain', 'Aimer', 'Other Album', '04.flac', root=1)

    def add(self, tid, title, artist, album, rel, root=0, available=1):
        path = self.dirs[root]/rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'fixture; no media parsing required')
        with self.lib.db() as c:
            self.lib.index_track(c, dict(id=tid, root=self.roots[root], rel=rel, title=title, artist=artist,
                album=album, albumartist=artist, available=available, duration=290, codec='FLAC', bits=24,
                rate=96000, source='mora' if root==0 else 'CD', tags='[]', album_id=album))

    def entry(self, **kwargs):
        return dict(dict(library_id=self.roots[0],relative_path='new/01.flac',title='Ref:rain',artist='Aimer',album='Penny Rain'),**kwargs)

    def doc(self, entries, kind='resonance.playlist'):
        return json.dumps(dict(format=kind,name='Aimer Favorites',tracks=entries), ensure_ascii=False)

    def match(self, entries, mode='metadata'):
        return preview_import(self.lib,self.doc(entries),'json',mode)

    def test_exact_flat_schema_order_and_favorites(self):
        pl=self.lib.create_playlist('Aimer Favorites');self.lib.add_items(pl['id'],['d','b','a'])
        result=json.loads(export_collection(self.lib,'playlist',pl['id'],'json')['text'])
        self.assertEqual(set(result),{'format','name','tracks'})
        self.assertEqual(result['format'],'resonance.playlist')
        self.assertEqual(result['name'],'Aimer Favorites')
        self.assertEqual([r['title'] for r in result['tracks']],['夜','Brave Shine','Ref:rain'])
        self.assertEqual(result['tracks'][-1],self.entry())
        self.lib.collections.favorite('b',True);self.lib.collections.favorite('d',True)
        fav=json.loads(export_collection(self.lib,'favorites',None,'json')['text'])
        self.assertEqual(fav['format'],'resonance.favorites')
        self.assertEqual([r['title'] for r in fav['tracks']],['夜','Brave Shine'])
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
        self.assertEqual(self.lib.playlists(),[])

    def test_m3u8_absolute_order_no_fallback(self):
        pl=self.lib.create_playlist('test');self.lib.add_items(pl['id'],['d','b'])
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
        out=self.lib.import_collection('new',['c','a','c','b'],name='Imported')
        self.assertEqual((out['added'],out['duplicates']),(3,1))
        pid=out['playlist_id'];self.assertEqual([x['id'] for x in self.lib.playlist(pid)['items']],['c','a','b'])
        out=self.lib.import_collection('playlist',['a','d'],playlist_id=pid)
        self.assertEqual((out['added'],out['duplicates']),(1,1))
        self.assertEqual([x['id'] for x in self.lib.playlist(pid)['items']],['c','a','b','d'])
        with self.assertRaises(DuplicatePlaylistTrack): self.lib.add_items(pid,['a','e'])
        self.assertEqual(len(self.lib.playlist(pid)['items']),4)
        self.lib.collections.favorite('e',True)
        out=self.lib.import_collection('favorites',['b','a','b','e'])
        self.assertEqual((out['added'],out['duplicates']),(2,2))
        self.assertEqual(self.lib.collections.state()['favorites'][:2],['b','a'])
        self.assertEqual(set(self.lib.collections.state()['favorites']),{'a','b','e'})
        with self.assertRaises(ValueError): self.lib.import_collection('new',['a','missing'],name='No partial')
        self.assertEqual(len(self.lib.playlists()),1)

    def test_unavailable_stale_and_invalid_inputs(self):
        (self.dirs[0]/'new/01.flac').unlink()
        self.assertEqual(self.match([self.entry()],'path')['entries'][0]['candidates'],[])
        self.assertEqual(self.match([self.entry()])['entries'][0]['candidates'],['c'])
        with self.assertRaises(ValueError): self.lib.import_collection('new',['a'],name='Stale')
        self.assertEqual(self.lib.playlists(),[])
        malformed=json.loads(self.doc([self.entry()]));malformed['version']=1
        with self.assertRaises(ValueError): parse_collection(json.dumps(malformed),'json')
        malformed.pop('version');malformed['tracks'][0]['duration']=10
        with self.assertRaises(ValueError): parse_collection(json.dumps(malformed),'json')
        with self.assertRaises(ValueError): self.match([self.entry(title=1)])
        with self.assertRaises(ValueError): self.lib.import_collection('new',[],name='Empty')
        self.lib.lock.acquire()
        try:
            with self.assertRaises(ValueError): self.lib.import_collection('favorites',['b'])
        finally: self.lib.lock.release()

    def test_export_unavailable_reference_and_removed_root(self):
        self.lib.collections.favorite('c',True)
        self.lib.set_config({'roots':[{'name':'Music','path':str(self.dirs[0])}]})
        self.assertEqual(json.loads(export_collection(self.lib,'favorites',None,'json')['text'])['tracks'][0]['library_id'],self.roots[1])
        with self.assertRaises(ValueError): export_collection(self.lib,'favorites',None,'m3u8')
        self.assertEqual(self.match([self.entry(library_id=self.roots[1],relative_path='01.flac')],'path')['entries'][0]['candidates'],[])
