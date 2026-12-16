from backend.collections import reference_repository as references
from backend.collections.references import transfer_track_data
from listening_fixture import segment
import tempfile, unittest, uuid
from pathlib import Path
from backend.library.service import Library
from backend.collections.errors import DuplicatePlaylistTrack
from backend.collections.listening.service import play_threshold

class CollectionsTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.base=Path(temp.name); self.lib=Library(self.base/'data', self.base/'config.json');self.c=self.lib.collections
        with self.lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('r','r',str(self.lib.data.parent / 'fixture-r')))
        with self.lib.database.connect() as c:
            for id,duration in [('a',180),('b',29),('c',60)]:
                c.execute('INSERT INTO tracks(id,library_id,rel,title,album,artist,albumartist,album_id,duration,search,available) VALUES(?,?,?,?,?,?,?,?,?,?,1)',(id,'r',id+'.flac',id,'Test','Artist','Artist','album',duration,id))
    def record(self,id,seconds,key=None): return self.lib.listening.record(id,key or str(uuid.uuid4()),[segment(seconds)])
    def test_favorites_and_filter(self):
        self.lib.favorites.favorite('b',True); self.lib.favorites.favorite('b',True)
        self.assertEqual(self.c.state()['favorites'],['b']);self.assertEqual(self.lib.tracks.tracks(favorite=True)['total'],1)
        self.assertEqual(self.lib.tracks.tracks(favorite=True,album='album',q='b')['items'][0]['id'],'b');self.assertEqual(self.lib.tracks.tracks(favorite=True,q='a')['total'],0)
        self.lib.favorites.favorite('b',False);self.assertEqual(self.c.state()['favorites'],[])
    def test_album_favorites_independent_and_persistent(self):
        with self.lib.database.connect() as c:
            c.execute("INSERT INTO tracks(id,library_id,rel,title,album,artist,albumartist,album_id,duration,search,available) VALUES('d','r','d.flac','d','Other','Artist','Artist','other',60,'d',1)")
        self.lib.favorites.favorite('d',True)
        self.assertEqual(self.lib.albums.albums(favorite=True)['total'],0)
        self.lib.favorites.favorite_album('album',True);self.lib.favorites.favorite_album('album',True)
        self.assertEqual(self.c.state()['album_favorites'],['album'])
        self.assertEqual(self.c.state()['favorites'],['d'])
        self.assertEqual(self.lib.albums.albums()['total'],2)
        result=self.lib.albums.albums(favorite=True,limit=1,sort='recent')
        self.assertEqual((result['total'],result['items'][0]['id']),(1,'album'))
        self.assertEqual(self.lib.albums.albums(favorite=True,q='a')['total'],1)
        self.assertEqual(self.lib.albums.albums(favorite=True,q='d')['total'],0)
        self.assertEqual(self.lib.albums.albums(favorite=True,offset=1)['items'],[])
        with self.lib.database.connect() as c: c.execute("UPDATE tracks SET available=0 WHERE album_id='album'")
        self.assertEqual(self.lib.albums.albums(favorite=True)['total'],0)
        lib=Library(self.base/'data',self.base/'config.json')
        with lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('r','r',str(lib.data.parent / 'fixture-r')))
        self.assertEqual(lib.collections.state()['album_favorites'],['album'])
        with lib.database.connect() as c: c.execute("UPDATE tracks SET available=1 WHERE album_id='album'")
        self.assertEqual(lib.albums.albums(favorite=True)['total'],1)
        lib.favorites.favorite_album('album',False)
        self.assertEqual(lib.collections.state()['album_favorites'],[])
        self.assertEqual(lib.collections.state()['favorites'],['d'])
        with self.assertRaises(ValueError):lib.favorites.favorite_album('album','true')
        with self.assertRaises(KeyError):lib.favorites.favorite_album('missing',True)

    def test_threshold_and_idempotency(self):
        import time
        key=str(uuid.uuid4());end=time.time()-100
        first=segment(20,end);second=segment(10,end+10)
        self.assertEqual(self.lib.listening.record('a',key,[first])['count'],0)
        self.assertEqual(self.lib.listening.record('a',key,[second])['count'],1)
        self.assertEqual(self.lib.listening.record('a',key,[first,second])['count'],1)
        self.assertEqual(self.record('a',30)['count'],2)
        with self.assertRaises(ValueError):self.lib.listening.record('c',key,[second])
        self.assertEqual(self.record('b',26)['count'],0)
        self.assertEqual(self.record('b',play_threshold(29))['count'],1)
        with self.assertRaises(ValueError):self.record('a',float('nan'))
        self.assertEqual([t['id'] for t in self.lib.tracks.tracks(sort='plays')['items']],['a','b','c'])
    def test_reindex_and_restart_preserve_data(self):
        self.lib.favorites.favorite('a',True);self.record('a',30)
        with self.lib.database.connect() as c:
            c.execute("INSERT OR REPLACE INTO tracks(id,library_id,rel,duration,available) VALUES('a','r','a.flac',180,0)")
        lib=Library(self.base/'data',self.base/'config.json')
        with lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('r','r',str(lib.data.parent / 'fixture-r')))
        self.assertEqual(lib.collections.state(),{'album_favorites':[],'favorites':['a'],'counts':{'a':1}})
        self.assertEqual(lib.tracks.tracks(favorite=True)['items'][0]['available'],0)
    def test_playlist_duplicates_atomic_and_concurrent(self):
        from concurrent.futures import ThreadPoolExecutor
        p=self.lib.playlists.create_playlist('One')['id'];q=self.lib.playlists.create_playlist('Two')['id']
        self.lib.playlists.add_items(p,['a']);self.lib.playlists.add_items(q,['a'])
        with self.assertRaises(DuplicatePlaylistTrack):self.lib.playlists.add_items(p,['b','a'])
        self.assertEqual([t['id'] for t in self.lib.playlists.get(p)['items']],['a'])
        def add():
            try:self.lib.playlists.add_items(p,['b']);return True
            except DuplicatePlaylistTrack:return False
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(lambda _:add(),range(2)))
        self.assertEqual(sorted(results),[False,True])
        self.assertEqual([t['id'] for t in self.lib.playlists.get(p)['items']],['a','b'])
        with self.assertRaises(KeyError):self.lib.playlists.add_items(p,['c','missing'])
        self.assertEqual(len(self.lib.playlists.get(p)['items']),2)
    def test_invalid_inputs(self):
        with self.assertRaises(ValueError): self.lib.favorites.favorite('a','true')
        with self.assertRaises(KeyError): self.lib.favorites.favorite('missing',True)
        with self.assertRaises(ValueError): self.lib.listening.record('a','invalid',[segment(30)])
        with self.assertRaises(ValueError): self.lib.listening.record('a',str(uuid.uuid4()),True)

    def test_segment_conflict_transaction_and_cleanup(self):
        import time
        key=str(uuid.uuid4());first=segment(15,time.time()-20)
        self.lib.listening.record('a',key,[first]);self.assertEqual(self.c.state()['counts'],{})
        second=segment(5);conflict={**first,'seconds':11}
        with self.assertRaises(ValueError):self.lib.listening.record('a',key,[second,conflict])
        with self.lib.database.connect() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM listening_segments').fetchone()[0],1)
            self.assertEqual(c.execute('SELECT listened FROM play_events').fetchone()[0],15)
            transfer_track_data(c,'a','c',None)
            self.assertEqual(c.execute('SELECT count(*) FROM listening_segments').fetchone()[0],1)
            references.remove_track_data(c,['c'])
            self.assertEqual(c.execute('SELECT count(*) FROM listening_segments').fetchone()[0],0)
        for invalid in ({**first,'start':first['end']},{**first,'seconds':float('nan')},{**first,'end':time.time()+1000}):
            with self.assertRaises(ValueError):self.lib.listening.record('a',key,[invalid])
