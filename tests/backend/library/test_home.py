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

    def add(self, id, artist, album, added_at, available=1, genres=()):
        from backend.metadata.repository import upsert_track
        with self.lib.database.connect() as c:
            self.lib.indexer.index_track(c,dict(id=id,library_id='root', rel=id+'.flac',title=id,artist=artist,albumartist='Primary',album=album,album_id=album,mtime=999999999,added_at=added_at,duration=180,codec='FLAC',bits=24,rate=96000,available=available,tags=json.dumps([['ARTIST',artist],['ALBUMARTIST','Primary'], *[['GENRE',g] for g in genres]])))
            if genres:
                upsert_track(c, id, {'meta': {'genre': list(genres)}, 'sources': {'genre': 'custom'}})

    def play(self,id,seconds,days=0,session=None):
        import time
        session=session or str(uuid.uuid4()); result=self.lib.listening.record(id,session,[segment(seconds,time.time()-days*86400-1)])
        return result,session

    def test_empty_home(self):
        result=self.home.read(shelves=('added','played'))
        self.assertEqual(result['summary'],{'seconds':0,'plays':0})
        for k in ('added','played',*self.home.DEFAULT_RANKS):self.assertEqual(result[k],{'items':[],'more':False})

    def test_periods_aggregates_and_available(self):
        self.add('a','A','one',20);self.add('b','B','one',30);self.add('c','A','two',10);self.add('gone','A','two',40,0)
        self.play('a',60); self.play('b',100,10); self.play('c',90,40); self.play('gone',40)
        r=self.home.read('30',shelves=('added','played'))
        self.assertEqual(r['summary'],{'seconds':200,'plays':3})
        self.assertEqual([(x['id'],x['added_at'],x['count']) for x in r['added']['items']],[('one',30,2),('two',10,1)])
        self.assertEqual([(x['id'],x['count']) for x in r['played']['items']],[('one',2),('two',1)])
        self.assertEqual([(x['id'],x['seconds']) for x in r['tracks']['items']],[('b',100),('a',60)])
        self.assertEqual([(x['name'],x['seconds']) for x in r['artists']['items']],[('B',100),('A',60)])
        self.assertEqual([(x['id'],x['count'],x['seconds']) for x in r['albums']['items']],[('one',2,160)])
        self.assertEqual(self.home.read('7',shelves=('added','played'))['summary']['seconds'],100)
        self.assertEqual(self.home.read('all',shelves=('added','played'))['summary']['seconds'],290)
        self.assertEqual(self.home.read('all',shelves=('added','played'))['albums']['items'][1]['id'],'two')

    def test_cumulative_event_idempotence(self):
        self.add('a','A','one',20);self.add('b','B','two',30)
        import time
        end=time.time()-120;session=str(uuid.uuid4());first=segment(30,end);second=segment(70,end+70)
        self.assertEqual(self.lib.listening.record('a',session,[second])['count'],1)
        self.assertEqual(self.lib.listening.record('a',session,[first])['count'],1)
        self.assertEqual(self.lib.listening.record('a',session,[first,second])['count'],1)
        with self.assertRaises(ValueError):self.lib.listening.record('b',session,[second])
        self.assertEqual(self.home.read(shelves=('added','played'))['summary'],{'seconds':100,'plays':1})
        self.assertEqual(self.lib.collections.state()['counts'],{'a':1})

    def test_more_and_filters(self):
        for i in range(14):self.add(str(i),'A','album'+str(i),i)
        self.add('extra','A','album13',100)
        result=self.home.read(shelves=('added','played'));self.assertEqual(len(result['added']['items']),12);self.assertTrue(result['added']['more'])
        page=self.home.read(section='added',limit=4,offset=12)
        self.assertEqual([x['id'] for x in page['added']['items']],['album1','album0']);self.assertFalse(page['added']['more'])
        with self.assertRaises(ValueError):self.home.read('bad')
        with self.assertRaises(ValueError):self.home.read(section='bad')

    def test_recent_album_dedup_and_recorded_duration_only(self):
        self.add('a','A','one',100);self.add('b','B','one',90);self.add('c','A','two',110)
        self.add('d','A','three',120);self.add('gone','A','one',200,0)
        for _ in range(6):self.play('a',30,days=2)
        self.play('b',32,days=1);self.play('c',31,days=40)
        r=self.home.read('7',shelves=('added','played'))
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
            self.assertEqual(self.home.read('7',shelves=('added','played'))['summary'],{'seconds':30,'plays':0})
            self.assertEqual(self.home.read('all',shelves=('added','played'))['summary'],{'seconds':80,'plays':1})
            self.assertEqual([x['id'] for x in self.home.read('7',shelves=('added','played'))['played']['items']],['one'])
            self.assertEqual([(x['id'],x['seconds']) for x in self.home.read('7',shelves=('added','played'))['tracks']['items']],[('a',30)])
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
            self.assertEqual(self.home.read('30',shelves=('added','played'))['summary'],{'seconds':30,'plays':1})
            self.assertEqual(self.home.read('7',shelves=('added','played'))['summary'],{'seconds':0,'plays':0})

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
        self.assertAlmostEqual(self.home.read('all',shelves=('added','played'))['summary']['seconds'],32)
        self.assertEqual({x['id'] for x in self.home.read('all',shelves=('added','played'))['played']['items']},{'one','three'})
        with self.lib.database.connect() as c:self.assertEqual(c.execute('SELECT count(*) FROM play_events').fetchone()[0],3)

    def test_new_short_track_cannot_bypass_history_floor(self):
        self.add('a','A','one',100)
        with self.lib.database.connect() as c:c.execute("UPDATE tracks SET duration=2 WHERE id='a'")
        self.assertEqual(self.lib.listening.record('a',str(uuid.uuid4()),[segment(2)])['count'],0)
        with self.lib.database.connect() as c:self.assertEqual(c.execute('SELECT count(*) FROM play_events').fetchone()[0],0)
        self.assertEqual(self.home.read('all',shelves=('added','played'))['summary'],{'seconds':0,'plays':0})


    def test_personalized_shelves_and_stats(self):
        from datetime import datetime, timezone
        from unittest.mock import patch
        now=datetime(2026,6,15,12,tzinfo=timezone.utc).timestamp()
        for name in ('old','recent','never','other','gone','hidden'):
            self.add(name,'A',name,10,available=int(name!='gone'))
        with self.lib.database.connect() as c:
            c.execute("INSERT INTO library(id,name,path,enabled,position) VALUES('disabled','disabled','/disabled',0,1)")
            c.execute("UPDATE tracks SET library_id='disabled' WHERE id='hidden'")
            c.execute("UPDATE tracks SET size=1024,source='Qobuz' WHERE id IN ('old','recent')")
            c.execute("UPDATE tracks SET size=2048,source='Apple Music' WHERE id IN ('never','other','gone','hidden')")
            c.execute("UPDATE tracks SET tags=? WHERE id='old'", (json.dumps([['COMPOSER','Writer']]),))
            for name in ('old','recent','never','gone','hidden'):
                c.execute('INSERT INTO album_favorites(album_id) VALUES(?)',(name,))
            for name,date in [('old','1999-06-15'),('recent','2020-06-15'),('never','2026-06-15'),('other','2020-06-14'),('gone','2010-06-15'),('hidden','2000-06-15')]:
                c.execute('INSERT INTO album_meta(album_id,meta,sources) VALUES(?,?,?)',(name,json.dumps({'release_date':date}),'{}'))
        for name,days in [('old',40),('recent',5),('other',60),('gone',50),('hidden',50)]:
            self.lib.listening.record(name,str(uuid.uuid4()),[segment(60,now-days*86400)])
        with patch('backend.library.home.service.time.time',return_value=now):
            result=self.home.read(shelves=('favorites',),rankings=False,composers=True,sources=True)
            self.assertEqual(set(result),{'favorites','composers','sources'})
            self.assertEqual(result['composers'],1)
            self.assertEqual({x['id'] for x in result['favorites']['items']},{'old','recent','never'})
            self.assertEqual({x['name']:x['count'] for x in result['sources']},{'Qobuz':2,'Apple Music':2})
            self.assertEqual([x['id'] for x in self.home.read(shelves=('rediscover',))['rediscover']['items']],['old'])
            self.assertEqual([x['id'] for x in self.home.read(shelves=('anniversary',))['anniversary']['items']],['recent','old'])
            full=self.home.read(shelves=('random',))['random']['items']
            self.assertEqual({x['id'] for x in full},{'old','recent','never','other'})
            first=self.home.read(section='random',limit=2)['random'];second=self.home.read(section='random',limit=2,offset=2)['random']
            self.assertTrue(first['more']);self.assertFalse(second['more'])
            self.assertEqual(first['items']+second['items'],full)
            self.assertIn('artists',self.home.read(section='artists',rankings=False))
            self.assertNotIn('calendar',self.home.read(shelves=('added',),rankings=False))
        stats=self.lib.discovery.stats()
        self.assertEqual(stats['size'],6144);self.assertEqual(stats['duration'],720)
        with self.assertRaises(ValueError):self.home.read(shelves=('bad',))
        with self.assertRaises(ValueError):self.home.read(timezone='Invalid/Zone')

    def test_calendar_local_midnight_dst_and_qualified_history(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        from unittest.mock import patch
        zone=ZoneInfo('America/Los_Angeles')
        midnight=datetime(2026,3,8,tzinfo=zone).timestamp()
        now=datetime(2026,3,9,12,tzinfo=zone).timestamp()
        self.add('a','A','one',10);self.add('b','B','two',20)
        self.lib.listening.record('a',str(uuid.uuid4()),[segment(60,midnight+30)])
        self.lib.listening.record('a',str(uuid.uuid4()),[segment(120,datetime(2026,3,9,0,1,tzinfo=zone).timestamp())])
        self.lib.listening.record('b',str(uuid.uuid4()),[segment(8,midnight+100)])
        # Preserve the legacy point event, without dividing by a zero-length interval.
        with self.lib.database.connect() as c:
            c.execute("INSERT INTO play_events(session_id,track_id,listened,counted_at) VALUES('point','a',30,?)",(midnight,))
            c.execute("INSERT INTO listening_segments VALUES('point','point',?,?,30)",(midnight,midnight))
        with patch('backend.library.home.service.time.time',return_value=now):
            result=self.home.read(calendar=True,timezone='America/Los_Angeles',rankings=False,shelves=('added',))
            days=result['calendar']['days'];self.assertEqual(len(days),365);self.assertEqual(result['calendar']['years'],[2026])
            self.assertEqual(days[-1]['date'],'2026-03-09')
            self.assertEqual(days[-3:],[{'date':'2026-03-07','seconds':30},{'date':'2026-03-08','seconds':120},{'date':'2026-03-09','seconds':60}])
            self.assertEqual(sum(d['seconds'] for d in days),210)
            self.assertEqual(self.home.read('all',shelves=('added','played'))['summary']['seconds'],210)
            self.assertNotIn('summary',result)

    def test_explicit_batch_preview_and_isolated_queries(self):
        from unittest.mock import patch
        from backend.library.home import repository as repo
        for i in range(30):self.add(str(i),'A','album'+str(i),i)
        with patch.object(repo,'added',wraps=repo.added) as added, patch.object(repo,'played',wraps=repo.played) as played, patch.object(repo,'summary',wraps=repo.summary) as summary:
            result=self.home.read(shelves=('random','favorites','anniversary','rediscover'),rankings=False)
            self.assertEqual(set(result),{'random','favorites','anniversary','rediscover'})
            self.assertEqual(len(result['random']['items']),12)
            self.assertTrue(result['random']['more'])
            added.assert_not_called();played.assert_not_called();summary.assert_not_called()
            self.assertEqual(set(self.home.read(rankings=True)),{'summary','artists','albums','tracks'})
            added.assert_not_called();played.assert_not_called();summary.assert_called_once()
            self.assertEqual(set(self.home.read(rankings=False,calendar=True)),{'calendar'})
            summary.reset_mock()
            detail=self.home.read(section='random',limit=24)
            self.assertEqual(set(detail),{'random'});self.assertEqual(len(detail['random']['items']),24)
            self.assertTrue(detail['random']['more']);summary.assert_not_called()
            self.assertEqual(detail['random']['items'][:12],result['random']['items'])
            tail=self.home.read(section='random',limit=24,offset=24)['random']
            self.assertEqual(len(tail['items']),6);self.assertFalse(tail['more'])
        with self.assertRaises(ValueError):self.home.read(shelves=('random','random'))
        with self.assertRaises(ValueError):self.home.read(section='added',shelves=('random',))

    def test_selected_ranks_and_audio_spec_reuse(self):
        self.add('x','A','one',1,genres=['Genre']);self.add('y','B','two',2,genres=['Genre','Other']);self.play('x',60);self.play('y',90)
        with self.lib.database.connect() as c:
            c.execute("UPDATE tracks SET tags=? WHERE id='x'", (json.dumps([['COMPOSER','Writer']]),))
        result=self.home.read(rank_keys=('genres','composer-ranking'),audioSpecs=True)
        self.assertEqual(set(result),{'summary','genres','composer-ranking','audioSpecs'})
        self.assertEqual([(r['name'],r['seconds'],r['total_seconds']) for r in result['genres']['items']],[('Genre',150,240),('Other',90,240)])
        self.assertEqual([(r['name'],r['seconds']) for r in result['composer-ranking']['items']],[('Writer',60)])
        self.assertEqual(result['audioSpecs'],[{'name':'24bit/96kHz','count':2}])
        self.assertEqual(self.home.read(section='genres',limit=1,offset=1)['genres']['items'][0]['id'],'other')
        self.assertEqual(self.home.read(rank_keys=()),{'summary':{'seconds':150,'plays':2}})
        with self.assertRaises(ValueError):self.home.read(rank_keys=('bad',))

    def test_rank_only_projection_does_not_query_summary(self):
        from unittest.mock import patch
        from backend.library.home import repository as repo
        with patch.object(repo,'summary',wraps=repo.summary) as summary, patch.object(repo,'artists',wraps=repo.artists) as artists:
            self.assertEqual(set(self.home.read(rank_keys=('artists',),summary=False)),{'artists'})
            summary.assert_not_called();artists.assert_called_once()
            artists.reset_mock()
            self.assertEqual(set(self.home.read(rank_keys=(),summary=True)),{'summary'})
            summary.assert_called_once();artists.assert_not_called()

    def test_disabled_home_regions_do_not_execute_specialized_queries(self):
        from contextlib import ExitStack
        from unittest.mock import patch
        from backend.library.home import service
        self.add('x','A','one',1,genres=['Genre'])
        with ExitStack() as stack:
            # A disabled projection must not even execute its repository or index refresh.
            blocked = [(service.repo, name) for name in ('summary','artists','albums','tracks','composers','genres','played','favorites','random_albums','rediscover','anniversary')]
            blocked += [(self.home,'calendar'),(service.discovery_repo,'sources'),
                        (service.fields,'values'),(service.genre_repo,'track_distribution'),
                        (service.artist_repo,'count'),(service.genre_index,'refresh'),(service.composer_index,'refresh')]
            for obj, name in blocked:
                stack.enter_context(patch.object(obj, name, side_effect=AssertionError(f'Unexpected hidden query: {name}')))
            result=self.home.read(shelves=('added',),rankings=False,summary=False,rank_keys=(),
                                  calendar=False,sources=False,audioSpecs=False,libraryGenres=False,composers=False)
            self.assertEqual(set(result),{'added'})
            self.assertEqual(len(result['added']['items']),1)

    def test_calendar_natural_year_leap_future_and_cross_year(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        from unittest.mock import patch
        zone=ZoneInfo('Asia/Shanghai')
        midnight=datetime(2025,1,1,tzinfo=zone).timestamp()
        now=datetime(2025,1,1,12,tzinfo=zone).timestamp()
        self.add('a','A','one',10)
        self.lib.listening.record('a',str(uuid.uuid4()),[segment(120,midnight+60)])
        with patch('backend.library.home.service.time.time',return_value=now):
            def calendar(range):return self.home.read(rankings=False,calendar=True,calendar_range=range,timezone='Asia/Shanghai')['calendar']
            rolling=calendar('rolling');prior=calendar('2024');current=calendar('2025')
            self.assertEqual(len(rolling['days']),365);self.assertEqual(rolling['days'][-1],{'date':'2025-01-01','seconds':60})
            self.assertEqual(len(prior['days']),366);self.assertEqual(prior['days'][-1],{'date':'2024-12-31','seconds':60})
            self.assertEqual(current['days'][0],{'date':'2025-01-01','seconds':60});self.assertTrue(all(d['seconds'] is None for d in current['days'][1:]));self.assertEqual(current['years'],[2025,2024]);self.assertEqual(prior['years'],current['years'])
            for bad in ('2026','0','abcd','202','２０２４',''):
                with self.assertRaises(ValueError):calendar(bad)

    def test_library_genres_use_visible_track_denominator_and_canonical_memberships(self):
        self.add('a','A','one',10,genres=['Rock','Pop']);self.add('b','B','two',20,genres=['rock']);self.add('c','C','three',30);self.add('d','D','four',40,available=0,genres=['Hidden'])
        result=self.home.read(rankings=False,libraryGenres=True)
        self.assertEqual(set(result),{'libraryGenres'});self.assertEqual(result['libraryGenres']['total'],3)
        self.assertEqual(result['libraryGenres']['items'],[{'id':'rock','name':'Rock','count':2},{'id':'pop','name':'Pop','count':1}])
        with self.lib.database.connect() as c:c.execute("UPDATE library SET enabled=0 WHERE id='root'")
        self.assertEqual(self.home.read(rankings=False,libraryGenres=True)['libraryGenres'],{'total':0,'items':[]})

    def test_specs_survive_a_removed_or_renamed_browse_dimension(self):
        from unittest.mock import patch
        from dataclasses import replace
        from backend.library.discovery import browse
        self.add('x','A','one',1)
        path = 'track.audio.spec'
        renamed = replace(browse.dimension('audio_spec'), id='quality')
        for fields, target in [({}, None), ({'quality': renamed}, 'quality')]:
            with patch.object(browse, '_FIELDS', fields):
                self.assertEqual(self.home.read(rankings=False,audioSpecs=True)['audioSpecs'],
                                 [{'name':'24bit/96kHz','count':1}])
                self.assertEqual(self.lib.discovery.stats()['browseTargets'].get(path), target)
