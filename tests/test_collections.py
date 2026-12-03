from listening_fixture import segment
import tempfile, unittest, uuid
from pathlib import Path
from backend.library import Library, DuplicatePlaylistTrack
from backend.collections import play_threshold

class CollectionsTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.base=Path(temp.name); self.lib=Library(self.base/'data', self.base/'config.json');self.c=self.lib.collections
        with self.lib.db() as c:
            for id,duration in [('a',180),('b',29),('c',60)]:
                c.execute('INSERT INTO tracks(id,root,rel,title,album,artist,albumartist,album_id,duration,search,available) VALUES(?,?,?,?,?,?,?,?,?,?,1)',(id,'r',id+'.flac',id,'Test','Artist','Artist','album',duration,id))
    def record(self,id,seconds,key=None): return self.c.record(id,key or str(uuid.uuid4()),[segment(seconds)])
    def test_favorites_and_filter(self):
        self.c.favorite('b',True); self.c.favorite('b',True)
        self.assertEqual(self.c.state()['favorites'],['b']);self.assertEqual(self.lib.tracks(favorite=True)['total'],1)
        self.assertEqual(self.lib.tracks(favorite=True,album='album',q='b')['items'][0]['id'],'b');self.assertEqual(self.lib.tracks(favorite=True,q='a')['total'],0)
        self.c.favorite('b',False);self.assertEqual(self.c.state()['favorites'],[])
    def test_threshold_and_idempotency(self):
        import time
        key=str(uuid.uuid4());end=time.time()-100
        first=segment(20,end);second=segment(10,end+10)
        self.assertEqual(self.c.record('a',key,[first])['count'],0)
        self.assertEqual(self.c.record('a',key,[second])['count'],1)
        self.assertEqual(self.c.record('a',key,[first,second])['count'],1)
        self.assertEqual(self.record('a',30)['count'],2)
        with self.assertRaises(ValueError):self.c.record('c',key,[second])
        self.assertEqual(self.record('b',26)['count'],0)
        self.assertEqual(self.record('b',play_threshold(29))['count'],1)
        with self.assertRaises(ValueError):self.record('a',float('nan'))
        self.assertEqual([t['id'] for t in self.lib.tracks(sort='plays')['items']],['a','b','c'])
    def test_reindex_and_restart_preserve_data(self):
        self.c.favorite('a',True);self.record('a',30)
        with self.lib.db() as c:
            c.execute("INSERT OR REPLACE INTO tracks(id,root,rel,duration,available) VALUES('a','r','a.flac',180,0)")
        lib=Library(self.base/'data',self.base/'config.json')
        self.assertEqual(lib.collections.state(),{'favorites':['a'],'counts':{'a':1}})
        self.assertEqual(lib.tracks(favorite=True)['items'][0]['available'],0)
    def test_playlist_duplicates_atomic_and_concurrent(self):
        from concurrent.futures import ThreadPoolExecutor
        p=self.lib.create_playlist('One')['id'];q=self.lib.create_playlist('Two')['id']
        self.lib.add_items(p,['a']);self.lib.add_items(q,['a'])
        with self.assertRaises(DuplicatePlaylistTrack):self.lib.add_items(p,['b','a'])
        self.assertEqual([t['id'] for t in self.lib.playlist(p)['items']],['a'])
        def add():
            try:self.lib.add_items(p,['b']);return True
            except DuplicatePlaylistTrack:return False
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(lambda _:add(),range(2)))
        self.assertEqual(sorted(results),[False,True])
        self.assertEqual([t['id'] for t in self.lib.playlist(p)['items']],['a','b'])
        with self.assertRaises(KeyError):self.lib.add_items(p,['c','missing'])
        self.assertEqual(len(self.lib.playlist(p)['items']),2)
    def test_invalid_inputs(self):
        with self.assertRaises(ValueError): self.c.favorite('a','true')
        with self.assertRaises(KeyError): self.c.favorite('missing',True)
        with self.assertRaises(ValueError): self.c.record('a','invalid',[segment(30)])
        with self.assertRaises(ValueError): self.c.record('a',str(uuid.uuid4()),True)

    def test_segment_conflict_transaction_and_cleanup(self):
        import time
        key=str(uuid.uuid4());first=segment(12,time.time()-20)
        self.c.record('a',key,[first]);self.assertEqual(self.c.state()['counts'],{})
        second=segment(5);conflict={**first,'seconds':11}
        with self.assertRaises(ValueError):self.c.record('a',key,[second,conflict])
        with self.lib.db() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM listening_segments').fetchone()[0],1)
            self.assertEqual(c.execute('SELECT listened FROM play_events').fetchone()[0],12)
            self.c.transfer_track_data(c,'a','c',None)
            self.assertEqual(c.execute('SELECT count(*) FROM listening_segments').fetchone()[0],1)
            self.c.remove_track_data(c,['c'])
            self.assertEqual(c.execute('SELECT count(*) FROM listening_segments').fetchone()[0],0)
        for invalid in ({**first,'start':first['end']},{**first,'seconds':float('nan')},{**first,'end':time.time()+1000}):
            with self.assertRaises(ValueError):self.c.record('a',key,[invalid])
