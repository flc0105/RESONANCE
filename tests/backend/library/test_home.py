from listening_fixture import segment
import json
import tempfile
import unittest
import uuid
from pathlib import Path
from backend.library.service import Library


class HomeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        base=Path(self.tmp.name)
        self.lib=Library(base/'data',base/'config.json')
        with self.lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('root','root',str(self.lib.data.parent / 'fixture-root')))
        self.home=self.lib.home

    def add(self, id, artist, album, added_at, available=1):
        with self.lib.database.connect() as c:
            self.lib.indexer.index_track(c,dict(id=id,library_id='root', rel=id+'.flac',title=id,artist=artist,albumartist='Primary',album=album,album_id=album,mtime=999999999,added_at=added_at,duration=180,codec='FLAC',bits=24,rate=96000,available=available,tags=json.dumps([['ARTIST',artist],['ALBUMARTIST','Primary']])))

    def play(self,id,seconds,days=0,session=None):
        import time
        session=session or str(uuid.uuid4()); result=self.lib.listening.record(id,session,[segment(seconds,time.time()-days*86400-1)])
        return result,session

    def test_empty_home(self):
        result=self.home.read()
        self.assertEqual(result['summary'],{'seconds':0,'plays':0})
        for k in self.home.SECTIONS:self.assertEqual(result[k],{'items':[],'more':False})

    def test_periods_aggregates_and_available(self):
        self.add('a','A','one',20);self.add('b','B','one',30);self.add('c','A','two',10);self.add('gone','A','two',40,0)
        self.play('a',60); self.play('b',100,10); self.play('c',90,40); self.play('gone',40)
        r=self.home.read('30')
        self.assertEqual(r['summary'],{'seconds':200,'plays':3})
        self.assertEqual([(x['id'],x['added_at'],x['count']) for x in r['added']['items']],[('one',30,2),('two',10,1)])
        self.assertEqual([(x['id'],x['count']) for x in r['played']['items']],[('one',2),('two',1)])
        self.assertEqual([(x['id'],x['seconds']) for x in r['tracks']['items']],[('b',100),('a',60)])
        self.assertEqual([(x['name'],x['seconds']) for x in r['artists']['items']],[('B',100),('A',60)])
        self.assertEqual([(x['id'],x['count'],x['seconds']) for x in r['albums']['items']],[('one',2,160)])
        self.assertEqual(self.home.read('7')['summary']['seconds'],100)
        self.assertEqual(self.home.read('all')['summary']['seconds'],290)
        self.assertEqual(self.home.read('all')['albums']['items'][1]['id'],'two')

    def test_cumulative_event_idempotence(self):
        self.add('a','A','one',20);self.add('b','B','two',30)
        import time
        end=time.time()-120;session=str(uuid.uuid4());first=segment(30,end);second=segment(70,end+70)
        self.assertEqual(self.lib.listening.record('a',session,[second])['count'],1)
        self.assertEqual(self.lib.listening.record('a',session,[first])['count'],1)
        self.assertEqual(self.lib.listening.record('a',session,[first,second])['count'],1)
        with self.assertRaises(ValueError):self.lib.listening.record('b',session,[second])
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
        self.assertEqual([(x['id'],x['added_at']) for x in r['added']['items']],[('three',120),('two',110),('one',100)])
        self.assertEqual([x['id'] for x in r['played']['items']],['one','two'])
        self.assertEqual(r['played']['items'][0]['count'],2)
        self.assertEqual(r['summary'],{'seconds':212,'plays':7})
        self.assertEqual([(x['id'],x['seconds']) for x in r['tracks']['items']],[('a',180),('b',32)])
        self.assertEqual([(x['id'],x['seconds']) for x in r['albums']['items']],[('one',212)])
        page=self.home.read('7',section='played',limit=1,offset=1)
        self.assertEqual([x['id'] for x in page['played']['items']],['two']);self.assertFalse(page['played']['more'])
        # A file without play events must not appear in listening rankings.
        self.assertNotIn('d',[x['id'] for x in r['tracks']['items']])

    def test_exact_rolling_cutoff_count_and_resume(self):
        import time
        from unittest.mock import patch
        now=time.time()-100
        cutoff=now-7*86400
        self.add('a','A','one',100);self.add('b','B','two',200)
        key=str(uuid.uuid4())
        # A session qualifies before the cutoff; only the overlapping tail and
        # the later resumed interval are attributed to the new window.
        first=segment(60,cutoff+10);later=segment(20,now-5)
        self.lib.listening.record('a',key,[later])
        self.lib.listening.record('a',key,[first,later])
        self.lib.listening.record('b',str(uuid.uuid4()),[segment(8,now-1)])
        with patch('backend.library.home.service.time.time',return_value=now):
            self.assertEqual(self.home.read('7')['summary'],{'seconds':30,'plays':0})
            self.assertEqual(self.home.read('all')['summary'],{'seconds':80,'plays':1})
            self.assertEqual([x['id'] for x in self.home.read('7')['played']['items']],['one'])
            self.assertEqual([(x['id'],x['seconds']) for x in self.home.read('7')['tracks']['items']],[('a',30)])
        with self.lib.database.connect() as c:
            row=c.execute('SELECT listened,counted_at FROM play_events WHERE session_id=?',(key,)).fetchone()
            self.assertEqual(row['listened'],80);self.assertAlmostEqual(row['counted_at'],cutoff-20,places=5)

    def test_stored_history_preserved_without_inventing_intervals(self):
        import time
        self.add('a','A','one',100);key=str(uuid.uuid4())
        at=time.time()-8*86400
        with self.lib.database.connect() as c:
            c.execute("INSERT INTO play_events(session_id,track_id,listened,played_at,counted_at) VALUES(?,?,?,datetime(?,'unixepoch'),?)",(key,'a',30,at,at))
            c.execute('INSERT INTO listening_segments VALUES(?,?,?,?,?)',(key,key,at,at,30))
        base=Path(self.tmp.name);lib=Library(base/'data',base/'config.json')
        self.assertEqual(lib.home.read('all')['summary'],{'seconds':30,'plays':1})
        self.assertEqual(lib.home.read('7')['summary'],{'seconds':0,'plays':0})
        self.assertEqual(lib.collections.state()['counts'],{'a':1})
        with lib.database.connect() as c:
            r=c.execute('SELECT * FROM listening_segments').fetchone()
            self.assertEqual((r['started_at'],r['ended_at'],r['seconds']),(at,at,30))
            self.assertEqual(c.execute('PRAGMA foreign_key_check').fetchall(),[])

    def test_obsolete_listening_schema_rejected(self):
        import sqlite3
        from backend.collections.schema import initialize
        with self.lib.database.connect() as c:
            c.execute('DROP TABLE listening_segments');c.execute('DROP TABLE play_events')
            c.execute('CREATE TABLE play_events(session_id TEXT PRIMARY KEY,track_id TEXT NOT NULL,listened REAL NOT NULL,played_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)')
            c.execute('INSERT INTO play_events(session_id,track_id,listened) VALUES(?,?,?)',('old','a',30))
        with self.assertRaises(sqlite3.OperationalError):
            initialize(self.lib.database)
        with self.lib.database.connect() as c:
            self.assertNotIn('counted_at',[r['name'] for r in c.execute('PRAGMA table_info(play_events)')])
            self.assertEqual(c.execute('SELECT listened FROM play_events').fetchone()[0],30)

    def test_threshold_crossing_inside_30_day_window(self):
        import time
        from unittest.mock import patch
        now=time.time()-100;cutoff=now-30*86400
        self.add('a','A','one',100);key=str(uuid.uuid4())
        # Out-of-order delivery: the earlier 20 seconds move the threshold
        # crossing to 5 seconds after the cutoff, not to the final segment end.
        before=segment(20,cutoff-5);after=segment(35,cutoff+30)
        self.lib.listening.record('a',key,[after]);self.lib.listening.record('a',key,[before])
        with self.lib.database.connect() as c:
            row=c.execute('SELECT counted_at,listened FROM play_events WHERE session_id=?',(key,)).fetchone()
            self.assertAlmostEqual(row['counted_at'],cutoff+5);self.assertEqual(row['listened'],55)
        with patch('backend.library.home.service.time.time',return_value=now):
            self.assertEqual(self.home.read('30')['summary'],{'seconds':30,'plays':1})
            self.assertEqual(self.home.read('7')['summary'],{'seconds':0,'plays':0})

    def test_history_gate_and_legacy_preservation(self):
        from listening_fixture import legacy_play
        import time
        self.add('a','A','one',100);self.add('b','B','two',200);self.add('c','C','three',300)
        key=str(uuid.uuid4());first=segment(14.99);self.assertEqual(self.lib.listening.record('a',key,[first,first])['count'],0)
        with self.lib.database.connect() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM play_events').fetchone()[0],0)
            self.assertEqual(c.execute('SELECT count(*) FROM listening_segments').fetchone()[0],0)
        second=segment(.01);self.assertEqual(self.lib.listening.record('a',key,[first,second])['count'],0)
        tail=segment(15);self.assertEqual(self.lib.listening.record('a',key,[tail])['count'],1)
        self.assertEqual(self.lib.listening.record('a',key,[first,second,tail])['count'],1)
        legacy_play(self.lib,'b',8,counted=False);legacy_play(self.lib,'c',2,counted=True)
        self.assertAlmostEqual(self.home.read('all')['summary']['seconds'],32)
        self.assertEqual({x['id'] for x in self.home.read('all')['played']['items']},{'one','three'})
        with self.lib.database.connect() as c:self.assertEqual(c.execute('SELECT count(*) FROM play_events').fetchone()[0],3)

    def test_new_short_track_cannot_bypass_history_floor(self):
        self.add('a','A','one',100)
        with self.lib.database.connect() as c:c.execute("UPDATE tracks SET duration=2 WHERE id='a'")
        self.assertEqual(self.lib.listening.record('a',str(uuid.uuid4()),[segment(2)])['count'],0)
        with self.lib.database.connect() as c:self.assertEqual(c.execute('SELECT count(*) FROM play_events').fetchone()[0],0)
        self.assertEqual(self.home.read('all')['summary'],{'seconds':0,'plays':0})
