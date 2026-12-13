import sqlite3
from contextlib import closing
import tempfile
import time
import unittest
from pathlib import Path
from backend.library.service import Library
from backend.library.home import Home


class LibraryDatesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.lib = Library(self.base/'data', self.base/'config.json')

    def track(self, id, album, added=None, mtime=1, available=1):
        row = dict(id=id, root='root', rel=id+'.flac', title=id, artist='A', albumartist='A',
                   album=album, album_id=album, tags='[]', mtime=mtime, available=available)
        if added is not None: row['added_at'] = added
        with self.lib.database.connect() as c: self.lib.indexer.index_track(c, row)
        return self.lib.tracks.track(id)

    def albums(self):
        with self.lib.database.connect() as c:
            return {r['id']:(r['first_added_at'],r['added_at']) for r in c.execute('SELECT * FROM albums')}

    def test_new_library_and_track_dates_survive_restart_and_reindex(self):
        created = self.lib.discovery.stats()['created_at']
        self.assertLess(abs(created-int(time.time()*1000)),5000)
        a = self.track('a','one')
        self.assertLess(abs(a['added_at']-int(time.time()*1000)),5000)
        self.assertNotEqual(a['mtime'],a['added_at'])
        b = self.track('a','one',added=a['added_at']+10000,mtime=999)
        self.assertEqual(b['added_at'],a['added_at'])
        self.assertEqual(b['mtime'],999)
        self.lib = Library(self.base/'data', self.base/'config.json')
        self.assertEqual(self.lib.discovery.stats()['created_at'],created)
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
        self.assertEqual([a['id'] for a in Home(self.lib).read()['added']['items']],['two','one'])
        with self.lib.database.connect() as c: c.execute("UPDATE tracks SET available=0 WHERE id='a'")
        self.assertEqual(self.albums()['one'],(100,None))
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
