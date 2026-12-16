from listening_fixture import segment
import json
import tempfile
import unittest
from pathlib import Path
from backend.library.service import Library


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        base=Path(temp.name);self.music=base/'music';self.music.mkdir()
        self.lib=Library(base/'data',base/'config.json')
        self.lib.settings.set_config({'libraries':[{'path':str(self.music)}]})
        self.root=self.lib.settings.enabled_libraries()[0]['id']
        with self.lib.database.connect() as c:
            for id,artist,primary,title,added_at,rel in [
                ('a','Zeta','Various Artists','Alpha',100,'One/Disc/Café.flac'),
                ('b','Alpha','Alpha','Zulu',300,'One/Disc/Zulu.flac'),
                ('c','Alpha','Alpha','Beta',200,'Two/Beta.flac')]:
                f=self.music/rel;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b'flac')
                self.lib.indexer.index_track(c,dict(id=id,library_id=self.root, rel=rel,artist=artist,albumartist=primary,album_id=id,title=title,mtime=999999999,added_at=added_at,size=4,duration=180,available=1,tags=json.dumps([['ARTIST',artist],['ALBUMARTIST',primary]])))
            c.executemany('INSERT INTO favorites(track_id,added) VALUES(?,?)',[('a','2026-02-01'),('b','2026-01-01')])
        import uuid
        for track in ('a','a','b','c','c'):self.lib.listening.record(track,str(uuid.uuid4()),[segment(30)])

    def test_tracks_sorts_and_favorites_date_before_pagination(self):
        for sort,expected in [('artist',['c','b','a']),('title',['a','c','b']),('recent',['b','c','a']),('plays',['c','a','b'])]:
            result=[self.lib.tracks.tracks(sort=sort,offset=i,limit=1)['items'][0]['id'] for i in range(3)]
            self.assertEqual(result,expected,sort)
        self.assertEqual([t['id'] for t in self.lib.tracks.tracks(favorite=True,sort='favorite_added')['items']],['a','b'])

    def test_artist_scope_plays_pin_and_search(self):
        all_artists=self.lib.artist_queries.facets('artist','all',sort='plays')
        self.assertEqual([(r['name'],r['total_plays']) for r in all_artists],[('Alpha',3),('Various Artists',2),('Zeta',2)])
        self.lib.artists.set_pin(all_artists[-1]['id'],True)
        self.assertEqual(self.lib.artist_queries.facets('artist',pinned=True),[])
        self.assertEqual([r['name'] for r in self.lib.artist_queries.facets('artist','all',pinned=True,q='ZE')],['Zeta'])
        self.assertEqual(self.lib.artist_queries.facets('artist','all',sort='plays')[0]['name'],'Zeta')

    def test_recursive_folder_search_hidden_links_and_scope(self):
        hidden=self.music/'One/.hidden';hidden.mkdir();(hidden/'Café.flac').write_bytes(b'x')
        (self.music/'One/link').symlink_to(self.music/'Two',target_is_directory=True)
        (self.music/'One/Café-link.flac').symlink_to(self.music/'One/Disc/Café.flac')
        (self.music/'One/Disc/Café.txt').write_text('sidecar')
        rows=self.lib.folders.folder(self.root,'One',q='CAFE\u0301')
        self.assertEqual([r['rel'] for r in rows],['One/Disc/Café.flac','One/Disc/Café.txt'])
        self.assertEqual(rows[0]['track']['id'],'a');self.assertNotIn('track',rows[1])
        self.assertEqual(self.lib.folders.folder(self.root,'One',q='Beta'),[])
        result=self.lib.folders.folder(self.root,'',q='disc')[0]
        self.assertEqual((result['rel'],result['music_count'],result['music_size']),('One/Disc',2,8))
        self.assertEqual([r['name'] for r in self.lib.folders.folder(self.root,'One')],['Disc'])
        with self.assertRaises(ValueError): self.lib.folders.folder(self.root,'../',q='a')

    def test_playlist_canonical_order_and_favorite_dates(self):
        p=self.lib.playlists.create_playlist('Test')['id'];self.lib.playlists.add_items(p,['c','a','b'])
        rows=self.lib.playlists.get(p)['items']
        self.assertEqual([r['id'] for r in rows],['c','a','b'])
        self.assertEqual([r['favorite_added'] for r in rows],[None,'2026-02-01','2026-01-01'])
        self.lib.playlists.reorder(p,[r['item_id'] for r in rows[::-1]])
        self.assertEqual([r['id'] for r in self.lib.playlists.get(p)['items']],['b','a','c'])
