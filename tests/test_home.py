import json
import tempfile
import unittest
import uuid
from pathlib import Path
from backend.library import Library
from backend.home import Home


class HomeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        base=Path(self.tmp.name)
        self.lib=Library(base/'data',base/'config.json')
        self.home=Home(self.lib)

    def add(self, id, artist, album, mtime, available=1):
        with self.lib.db() as c:
            self.lib.index_track(c,dict(id=id,root='root',rel=id+'.flac',title=id,artist=artist,albumartist='Primary',album=album,album_id=album,mtime=mtime,duration=180,codec='FLAC',bits=24,rate=96000,available=available,tags=json.dumps([['ARTIST',artist],['ALBUMARTIST','Primary']])))

    def play(self,id,seconds,days=0,session=None):
        session=session or str(uuid.uuid4()); result=self.lib.collections.record(id,session,seconds)
        if days:
            with self.lib.db() as c:c.execute("UPDATE play_events SET played_at=datetime('now',?) WHERE session_id=?",(f'-{days} days',session))
        return result,session

    def test_empty_home(self):
        result=self.home.read()
        self.assertEqual(result['summary'],{'seconds':0,'plays':0})
        for k in Home.SECTIONS:self.assertEqual(result[k],{'items':[],'more':False})

    def test_periods_aggregates_and_available(self):
        self.add('a','A','one',20);self.add('b','B','one',30);self.add('c','A','two',10);self.add('gone','A','two',40,0)
        self.play('a',60); self.play('b',100,10); self.play('c',90,40); self.play('gone',40)
        r=self.home.read('30')
        self.assertEqual(r['summary'],{'seconds':200,'plays':3})
        self.assertEqual([(x['id'],x['mtime'],x['count']) for x in r['added']['items']],[('one',30,2),('two',10,1)])
        self.assertEqual([(x['id'],x['count']) for x in r['played']['items']],[('one',2),('two',1)])
        self.assertEqual([(x['id'],x['seconds']) for x in r['tracks']['items']],[('b',100),('a',60)])
        self.assertEqual([(x['name'],x['seconds']) for x in r['artists']['items']],[('B',100),('A',60)])
        self.assertEqual([(x['id'],x['count'],x['seconds']) for x in r['albums']['items']],[('one',2,160)])
        self.assertEqual(self.home.read('7')['summary']['seconds'],100)
        self.assertEqual(self.home.read('all')['summary']['seconds'],290)
        self.assertEqual(self.home.read('all')['albums']['items'][1]['id'],'two')

    def test_cumulative_event_idempotence(self):
        self.add('a','A','one',20);self.add('b','B','two',30)
        _,session=self.play('a',30)
        self.assertEqual(self.play('a',100,session=session)[0]['count'],1)
        self.assertEqual(self.play('a',45,session=session)[0]['count'],1)
        with self.assertRaises(ValueError):self.play('b',100,session=session)
        self.assertEqual(self.home.read()['summary'],{'seconds':100,'plays':1})
        self.assertEqual(self.lib.collections.state()['counts'],{'a':1})

    def test_more_and_filters(self):
        for i in range(14):self.add(str(i),'A','album'+str(i),i)
        self.add('extra','A','album13',100)
        result=self.home.read();self.assertEqual(len(result['added']['items']),12);self.assertTrue(result['added']['more'])
        page=self.home.read(section='added',limit=4,offset=12)
        self.assertEqual([x['id'] for x in page['added']['items']],['album1','album0']);self.assertFalse(page['added']['more'])
        with self.assertRaises(ValueError):self.home.read('bad')
        with self.assertRaises(ValueError):self.home.read(section='bad')

    def test_recent_album_dedup_and_recorded_duration_only(self):
        self.add('a','A','one',100);self.add('b','B','one',90);self.add('c','A','two',110)
        self.add('d','A','three',120);self.add('gone','A','one',200,0)
        for _ in range(6):self.play('a',30,days=2)
        self.play('b',32,days=1);self.play('c',31,days=40)
        r=self.home.read('7')
        self.assertEqual([(x['id'],x['mtime']) for x in r['added']['items']],[('three',120),('two',110),('one',100)])
        self.assertEqual([x['id'] for x in r['played']['items']],['one','two'])
        self.assertEqual(r['played']['items'][0]['count'],2)
        self.assertEqual(r['summary'],{'seconds':212,'plays':7})
        self.assertEqual([(x['id'],x['seconds']) for x in r['tracks']['items']],[('a',180),('b',32)])
        self.assertEqual([(x['id'],x['seconds']) for x in r['albums']['items']],[('one',212)])
        page=self.home.read('7',section='played',limit=1,offset=1)
        self.assertEqual([x['id'] for x in page['played']['items']],['two']);self.assertFalse(page['played']['more'])
        # A file without play events must not appear in listening rankings.
        self.assertNotIn('d',[x['id'] for x in r['tracks']['items']])
