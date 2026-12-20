import json
from backend.library.fields.values import Album
import sqlite3
from contextlib import closing
import tempfile
import time
import unittest
from pathlib import Path
from backend.library.service import Library


class LibraryDatesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.lib = Library(self.base/'data', self.base/'config.json')
        with self.lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('root','root',str(self.lib.data.parent / 'fixture-root')))

    def track(self, id, album, added=None, mtime=1, available=1):
        row = dict(id=id, library_id='root', rel=id+'.flac', title=id, artist='A', albumartist='A',
                   album=album, album_id=album, tags='[]', mtime=mtime, available=available)
        if added is not None: row['added_at'] = added
        with self.lib.database.connect() as c: self.lib.indexer.index_track(c, row)
        return self.lib.tracks.track(id)

    def albums(self):
        return {r['id']:(r['first_added_at'],r['added_at']) for r in self.lib.albums.albums()['items']}

    def test_new_library_and_track_dates_survive_restart_and_reindex(self):
        created = self.lib.discovery.stats()['libraries'][0]['created_at']
        self.assertLess(abs(created-int(time.time()*1000)),5000)
        a = self.track('a','one')
        self.assertLess(abs(a['added_at']-int(time.time()*1000)),5000)
        self.assertNotEqual(a['mtime'],a['added_at'])
        b = self.track('a','one',added=a['added_at']+10000,mtime=999)
        self.assertEqual(b['added_at'],a['added_at'])
        self.assertEqual(b['mtime'],999)
        self.lib = Library(self.base/'data', self.base/'config.json')
        with self.lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('root','root',str(self.lib.data.parent / 'fixture-root')))
        self.assertEqual(self.lib.discovery.stats()['libraries'][0]['created_at'],created)
        self.assertEqual(self.albums(),{'one':(a['added_at'],a['added_at'])})
        with self.lib.database.connect() as c: self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0],0)

    def test_album_dates_follow_membership_availability_deletion_and_rollback(self):
        self.track('a','one',100,mtime=900)
        self.track('b','one',300,mtime=1)
        self.track('c','two',200,mtime=9000)
        self.assertEqual(self.albums(),{'one':(100,300),'two':(200,200)})
        self.assertEqual([a['id'] for a in self.lib.albums.albums(sort='recent')['items']],['one','two'])
        self.assertEqual([t['id'] for t in self.lib.tracks.tracks(sort='recent')['items']],['b','c','a'])
        with self.lib.database.connect() as c: c.execute("UPDATE tracks SET available=0 WHERE id='b'")
        self.assertEqual(self.albums()['one'],(100,100))
        self.assertEqual([a['id'] for a in self.lib.home.read(shelves=('added',))['added']['items']],['two','one'])
        with self.lib.database.connect() as c: c.execute("UPDATE tracks SET available=0 WHERE id='a'")
        self.assertNotIn('one',self.albums())
        with self.lib.database.connect() as c: c.execute("UPDATE tracks SET available=1 WHERE id IN ('a','b')")
        self.assertEqual(self.albums()['one'],(100,300))
        self.track('b','two',500,mtime=2)
        self.assertEqual(self.albums(),{'one':(100,100),'two':(200,300)})
        with self.assertRaises(RuntimeError):
            with self.lib.database.connect() as c:
                c.execute("DELETE FROM tracks WHERE id='a'")
                raise RuntimeError('rollback')
        self.assertIn('one',self.albums())
        with self.lib.database.connect() as c: c.execute("DELETE FROM tracks WHERE id='a'")
        self.assertNotIn('one',self.albums())
        with self.lib.database.connect() as c: c.execute("DELETE FROM tracks WHERE id='b'")
        self.assertEqual(self.albums(),{'two':(200,200)})

    def test_old_schema_does_not_auto_migrate(self):
        base=self.base/'legacy'; base.mkdir()
        with closing(sqlite3.connect(base/'library.sqlite3')) as c, c:
            c.execute('CREATE TABLE tracks(id TEXT PRIMARY KEY,root TEXT,rel TEXT,album_id TEXT,disc INTEGER,track INTEGER,artist TEXT,title TEXT,available INTEGER,mtime INTEGER)')
        with self.assertRaises(sqlite3.OperationalError):
            Library(base,self.base/'config.json')
        with closing(sqlite3.connect(base/'library.sqlite3')) as c, c:
            self.assertNotIn('added_at',[r[1] for r in c.execute('PRAGMA table_info(tracks)')])
            self.assertIsNone(c.execute("SELECT name FROM sqlite_master WHERE name='library'").fetchone())



class AlbumYearTests(unittest.TestCase):
    def test_priority_without_directory_fallback(self):
        cases = [
            ([['YEAR','2014'],['DATE','2015-01-01']], '2015-01-01', 'A (2016)/01.flac', '2014'),
            ([['dAtE','2015-07-01']], '', 'A (2016)/01.flac', '2015'),
            ([['YEAR',''],['YEAR','2012'],['DATE','2015']], '2015', 'A (2016)/01.flac', '2012'),
            ([['DATE','unknown'],['ORIGINALDATE','2010']], 'unknown', 'A (2016)/01.flac', '2010'),
            ([['©day','2020-03-15']], '', 'A (2016)/01.m4a', '2020'),
            ([], '2018-12-31', 'A (2016)/01.flac', '2018'),
            ([['YEAR','unknown']], '', 'A (2016)/Disc 1/01.flac', ''),
            ([], '', 'Outer (2014)/Inner (2016)/01.flac', ''),
            ([], '', 'A/01 (2017).flac', ''),
            ([], '', 'A (2016 Remaster)/01.flac', ''),
            ([], '', 'A/01.flac', ''),
        ]
        for tags, date, rel, expected in cases:
            with self.subTest(tags=tags,rel=rel):
                album = Album({'meta': {}, 'sources': {}}, [dict(tags=json.dumps(tags), date=date, rel=rel)])
                self.assertEqual(str(album.get('album.effective.release_year') or ''), expected)

    def test_existing_index_album_year_consistency(self):
        with tempfile.TemporaryDirectory() as work:
            base=Path(work); lib=Library(base/'data',base/'config.json')
            with lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('root','root',str(lib.data.parent / 'fixture-root')))
            rows=[('a','root','Album (2014)/01.flac','A','Album','Artist','','release','first',json.dumps([])),
                  ('b','root','Album (2014)/02.flac','B','Album','Artist','','release','second',json.dumps([['YEAR','2015']])),
                  ('c','root','Other (2016)/01.flac','C','Other','Artist','','other','third',json.dumps([]))]
            with lib.database.connect() as c:
                c.executemany('INSERT INTO tracks(id,library_id,rel,title,album,albumartist,date,album_id,search,tags) VALUES (?,?,?,?,?,?,?,?,?,?)',rows)
            self.assertEqual(lib.albums.albums(q='first')['items'][0]['year'],'2015')
            self.assertEqual(lib.tracks.tracks(album='release',limit=1)['year'],'2015')
            self.assertEqual(lib.tracks.tracks(album='release',favorite=True)['year'],'2015')
            self.assertEqual(lib.tracks.tracks(album='other')['year'],'')
            self.assertEqual(lib.albums.albums()['items'][0]['date'],'')
            self.assertEqual(lib.tracks.track('a',True)['tags'],[])
            self.assertEqual(lib.tracks.track('b',True)['tags'],[['YEAR','2015']])
            self.assertEqual(lib.tracks.track('a')['album_id'],'release')
            self.assertNotIn('year',lib.tracks.tracks())

    def test_album_sorting_across_pages_and_search(self):
        with tempfile.TemporaryDirectory() as work:
            lib=Library(Path(work)/'data',Path(work)/'config.json')
            with lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('root','root',str(lib.data.parent / 'fixture-root')))
            rows=[('a','a','Alpha','Zulu',10,1,'match'),('b','b','Zulu','Alpha',20,1,'match'),
                  ('c','c','Beta','Beta',30,1,'match'),('aa','a','Alpha','Zulu',40,1,'other'),
                  ('gone','b','Zulu','Alpha',999,0,'other')]
            with lib.database.connect() as c:
                c.executemany('INSERT INTO tracks(id,album_id,album,albumartist,added_at,available,search,library_id,rel) VALUES (?,?,?,?,?,?,?,\'root\',?)', [(*r,r[0]+'.flac') for r in rows])
            ids=lambda **kw:[r['id'] for r in lib.albums.albums(**kw)['items']]
            self.assertEqual(ids(),['b','c','a'])
            self.assertEqual(ids(sort='album'),['a','c','b'])
            self.assertEqual(ids(sort='recent'),['a','c','b'])
            self.assertEqual(ids(q='match',sort='recent',limit=1,offset=1),['c'])
            self.assertEqual(ids(q='match',sort='recent'),['a','c','b'])
            with self.assertRaises(ValueError): lib.albums.albums(sort='invalid')

