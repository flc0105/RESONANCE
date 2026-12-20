import tempfile, unittest
from pathlib import Path
from backend.library.service import Library

class RelatedTracksTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.lib=Library(Path(tmp.name)/'data',Path(tmp.name)/'config.json')
        with self.lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('r','r',str(self.lib.data.parent / 'fixture-r')))
        entries=[('a','Artist','Song','A',1),('b','Artist','Song','B',1),('c','Artist','Song','A',1),('d','Other','Song','B',1),('e','Artist','Other song','B',1),('f','Artist','Song','C',0),('g','artist','Song','C',1),('h','','Song','D',1),('i','','Song','E',1)]
        with self.lib.database.connect() as c:
            c.executemany('INSERT INTO tracks(id,library_id,rel,artist,title,album,album_id,available,search) VALUES(?,?,?,?,?,?,?,?,?)', [(i,'r',i+'.flac',artist,title,album,album,available,artist+' '+title+' '+album) for i,artist,title,album,available in entries])
    def test_matches_all_library_including_same_album(self):
        related={x['id']:x for x in self.lib.tracks.related_tracks('a')}
        self.assertEqual(set(related),{'b','c'})
        expected_root=self.lib.data.parent/'fixture-r'
        self.assertEqual(related['b']['library_name'],'r')
        self.assertEqual(related['b']['path'],str(expected_root/'b.flac'))
        self.assertTrue(Path(related['b']['path']).is_absolute())
        self.assertEqual({x['id'] for x in self.lib.tracks.related_tracks('b')},{'a','c'})
        self.assertEqual(self.lib.tracks.related_tracks('d'),[])
        self.assertEqual(self.lib.tracks.related_tracks('g'),[])
        self.assertEqual(self.lib.tracks.related_tracks('h'),[])
        with self.assertRaises(KeyError): self.lib.tracks.related_tracks('missing')
    def test_manual_search_candidates_include_absolute_path(self):
        result=self.lib.tracks.tracks(q='Song')
        item=next(row for row in result['items'] if row['id']=='b')
        expected_root=self.lib.data.parent/'fixture-r'
        self.assertEqual(item['library_name'],'r')
        self.assertEqual(item['path'],str(expected_root/'b.flac'))
        self.assertTrue(Path(item['path']).is_absolute())
    def test_counts_not_limited_by_page_or_filter(self):
        result=self.lib.tracks.tracks(album='B',limit=1)
        self.assertEqual(result['items'][0]['id'],'b')
        self.assertEqual(result['items'][0]['related_count'],2)
        all_rows={x['id']:x for x in self.lib.tracks.tracks()['items']}
        self.assertEqual({k:all_rows[k]['related_count'] for k in ('a','b','c','d','e','g','h','i')},{'a':2,'b':2,'c':2,'d':0,'e':0,'g':0,'h':0,'i':0})
    def test_playlist_and_live_updates(self):
        playlist=self.lib.playlists.create_playlist('Test')
        self.lib.playlists.add_items(playlist['id'],['a'])
        self.assertEqual(self.lib.playlists.get(playlist['id'])['items'][0]['related_count'],2)
        with self.lib.database.connect() as c:
            c.execute("UPDATE tracks SET available=0 WHERE id='b'")
            c.execute("UPDATE tracks SET title='Different' WHERE id='c'")
        self.assertEqual(self.lib.tracks.related_tracks('a'),[])
        self.assertEqual(self.lib.playlists.get(playlist['id'])['items'][0]['related_count'],0)
    def test_collection_membership_is_not_a_version_and_unavailable_can_find_replacement(self):
        p1=self.lib.playlists.create_playlist('First'); p2=self.lib.playlists.create_playlist('Second')
        self.lib.playlists.add_items(p1['id'],['d','f']); self.lib.playlists.add_items(p2['id'],['d'])
        with self.lib.database.connect() as c:
            c.execute("INSERT INTO favorites(track_id) VALUES('d')")
        self.assertEqual(self.lib.tracks.tracks(favorite=True)['items'][0]['related_count'],0)
        for p in (p1,p2):
            self.assertEqual(self.lib.playlists.get(p['id'])['items'][0]['related_count'],0)
        old=self.lib.playlists.get(p1['id'])['items'][1]
        self.assertEqual((old['available'],old['related_count']),(0,3))
        self.assertEqual({r['id'] for r in self.lib.tracks.related_tracks('f')},{'a','b','c'})
