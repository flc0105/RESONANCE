import json
import tempfile
import unittest
from pathlib import Path
from backend.library.service import Library
from backend.metadata.album import save_meta
from backend.metadata.effective import track_tags


def row(tid, aid, tags, **kw):
    return dict(dict(id=tid,library_id='r', rel=tid+'.flac',title=tid,artist='Performer',albumartist='Fallback',album=aid,album_id=aid,codec='FLAC',disc=1,track=1,available=1,tags=json.dumps(tags),search=tid,cover=aid), **kw)


class GenreTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.base=Path(temp.name);self.lib=Library(self.base/'data',self.base/'config.json')
        with self.lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('r','r',str(self.lib.data.parent / 'fixture-r')))

    def add(self,*rows):
        with self.lib.database.connect() as c:
            for r in rows:self.lib.indexer.index_track(c,r)

    def genres(self):
        return {r['id']:r for r in self.lib.discovery.genres()}

    def test_independent_overlays_and_case_identity(self):
        self.add(row('a','one',[('GENRE','j-pop'),('GENRE','J-POP'),('STYLE','Wrong')]),row('b','one',[('genre','J-Pop')]),row('c','two',[('GENRE','Rock')]),row('d','two',[('TCON','Wrong'),('GENRE','Wrong')],codec='MP3'))
        save_meta(self.lib,'two',{'genre':['Rock']},{'genre':'tag'},[{'id':'c','meta':{'genre':['Rock']},'sources':{'genre':'tag'}}])
        save_meta(self.lib,'one',{'genre':['J-Pop']},{'genre':'apple'},[{'id':'b','meta':{'genre':['Rock']},'sources':{'genre':'apple'}}, {'id':'a','meta':{'genre':['j-pop']},'sources':{'genre':'tag'}}])
        g=self.genres();self.assertEqual(set(g),{'j-pop','rock'});self.assertEqual((g['j-pop']['name'],g['j-pop']['albums'],g['j-pop']['tracks']),('J-Pop',1,1));self.assertEqual((g['rock']['albums'],g['rock']['tracks']),(1,3))
        self.assertEqual([x['id'] for x in self.lib.discovery.genres('rock','albums')['items']],['two'])
        self.assertEqual({x['id'] for x in self.lib.discovery.genres('rock','tracks')['items']},{'b','c','d'})
        self.assertEqual(self.lib.discovery.genres('rock','tracks',limit=1)['total'],3)
        self.assertEqual(self.lib.discovery.genres('rock','tracks',limit=1,offset=1)['items'][0]['id'],self.lib.discovery.genres('rock','tracks')['items'][1]['id'])
        save_meta(self.lib,'one',{'genre':['J-Pop']}, {'genre':'apple'},[{'id':'b','meta':{},'sources':{}}])
        self.assertEqual(self.genres()['j-pop']['tracks'],2)
        self.assertEqual(self.lib.tracks.tracks(album='one')['effective_album_meta']['sources']['genre'],'apple')
        with self.lib.database.connect() as c:c.execute("UPDATE tracks SET available=0 WHERE id='a'")
        self.assertEqual(self.genres()['j-pop']['tracks'],1)
        with self.lib.database.connect() as c:c.execute("UPDATE tracks SET album_id='three',tags=? WHERE id='b'",(json.dumps([['GENRE','Anime']]),))
        self.assertNotIn('j-pop',self.genres());self.assertEqual(self.genres()['anime']['tracks'],1)
        with self.lib.database.connect() as c:c.execute("DELETE FROM tracks WHERE id='b'")
        self.assertNotIn('anime',self.genres())

    def test_sibling_fallback_uses_full_available_album_and_refreshes(self):
        self.add(row('a','one',[]), row('b','one',[('GENRE','Soul')],track=2),
                 row('c','one',[('GENRE','Hidden')],available=0))
        page = self.lib.tracks.tracks(album='one', limit=1)
        self.assertEqual(page['effective_album_meta']['meta']['genre'], ['Soul'])
        self.assertEqual(self.lib.tracks.track('a',True)['effective']['track.effective.genre'], ['Soul'])
        self.assertEqual(self.genres()['soul']['tracks'], 2)
        with self.lib.database.connect() as c:
            c.execute("UPDATE tracks SET available=0 WHERE id='b'")
        self.assertEqual(self.genres(), {})
        self.assertIsNone(self.lib.tracks.track('a',True)['effective']['track.effective.genre'])

    def test_credits_and_strict_tags(self):
        self.add(row('a','one',[('ALBUMARTIST','Primary'),('ARTIST','Other'),('COMPOSER','A & B、a'),('LYRICIST','Writer'),('COPYRIGHT','Tag copyright'),('GENRE','Pop'),('TCOM','Wrong')]),row('b','one',[('ARTIST','Fallback'),('TCOM','Wrong'),('©wrt','Wrong'),('TCON','Wrong')]))
        self.assertEqual(self.lib.tracks.track('a',True)['credits'],{'primary_artist':['Primary'],'composer':['A','B'],'copyright':['Tag copyright'],'record_label':[]})
        self.assertEqual(self.lib.tracks.track('b',True)['credits'],dict(primary_artist=[],composer=[],copyright=[],record_label=[]))
        save_meta(self.lib,'one',{'copyright':'External copyright'},{'copyright':'apple'},[{'id':'a','meta':{'composer':['C'],'lyricist':[]},'sources':{'composer':'mora','lyricist':'custom'}}])
        self.assertEqual(self.lib.tracks.track('a',True)['credits'],{'primary_artist':['Primary'],'composer':['A','B'],'copyright':['External copyright'],'record_label':[]})
        self.assertNotIn('genre',self.lib.tracks.track('a')['track_meta']['meta'])
        self.assertEqual(track_tags(row('x','x',[('COMPOSER','A & B')],codec='MP3')), {})
        self.assertEqual(self.lib.tracks.tracks(album='one')['album_meta']['meta'],{'copyright':'External copyright'})

    def test_playback_and_index_share_composer_without_changing_saved_fields(self):
        self.add(row('a','one',[('COMPOSER','A & B'),('LYRICIST','Tag Writer')]))
        group={'Composer':['Detailed Composer'],'Lyrics':['AM Writer'],'Vocals':['Performer']}
        changes={'composer':['Outer Composer'],'lyricist':['mora Writer'],'credits':group}
        sources={'composer':'mora','lyricist':'mora','credits':'apple'}
        save_meta(self.lib,'one',{}, {},[{'id':'a','meta':changes,'sources':sources}])
        detail=self.lib.tracks.track('a',True)
        self.assertEqual(detail['credits']['composer'],['Detailed Composer'])
        self.assertNotIn('lyricist',detail['credits'])
        self.assertEqual(detail['track_meta']['meta']['lyricist'], ['mora Writer'])
        self.assertEqual(detail['track_meta']['meta']['credits'],group)
        self.assertEqual(detail['track_meta']['sources']['credits'],'apple')
        self.assertEqual([link['text'] for link in detail['composer_links']],['Detailed Composer'])
        self.assertEqual([x['name'] for x in self.lib.artist_queries.facets('composer')],['Detailed Composer'])
        # A missing Credits Composer uses the same original file evidence as the index.
        changes['composer']=[];sources['composer']='custom'
        group={'Lyrics':['AM Writer'],'Vocals':['Performer']}
        changes['credits']=group
        save_meta(self.lib,'one',{}, {},[{'id':'a','meta':changes,'sources':sources}])
        detail=self.lib.tracks.track('a',True)
        self.assertEqual(detail['credits']['composer'],['A','B'])
        self.assertEqual(detail['track_meta']['meta']['composer'], [])
        self.assertEqual([row['text'] for row in detail['composer_links']],['A','B'])
        self.assertEqual([row['name'] for row in self.lib.artist_queries.facets('composer')],['A','B'])
        self.assertEqual(detail['track_meta']['meta']['credits'],group)
        # An absent or incomplete group never reads the independent overlay.
        for group in ({}, {'Songwriter':['Writer']}):
            changes.update(composer=['Outer Composer'], credits=group)
            save_meta(self.lib,'one',{}, {},[{'id':'a','meta':changes,'sources':sources}])
            detail=self.lib.tracks.track('a',True)
            self.assertEqual(detail['credits']['composer'],['A','B'])
            self.assertEqual([x['name'] for x in self.lib.artist_queries.facets('composer')],['A','B'])

    def test_first_open_existing_database_and_transaction_rollback(self):
        self.add(row('a','one',[('GENRE','Anime')]))
        save_meta(self.lib,'one',{}, {},[{'id':'a','meta':{'genre':['Anime']},'sources':{'genre':'tag'}}])
        # Model an existing database before the derived-index schema was installed.
        with self.lib.database.connect() as c:
            for (name,) in c.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND name LIKE 'genre_%'").fetchall():c.execute('DROP TRIGGER '+name)
            for name in ('genre_dirty','album_genres','track_genres'):c.execute('DROP TABLE '+name)
        self.lib=Library(self.base/'data',self.base/'config.json')
        with self.lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('r','r',str(self.lib.data.parent / 'fixture-r')))
        self.assertEqual(self.genres()['anime']['tracks'],1)
        with self.assertRaises(RuntimeError):
            with self.lib.database.connect() as c:
                c.execute("UPDATE tracks SET tags='[]' WHERE id='a'");raise RuntimeError('rollback')
        self.assertEqual(self.genres()['anime']['tracks'],1)
        self.lib=Library(self.base/'data',self.base/'config.json')
        with self.lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('r','r',str(self.lib.data.parent / 'fixture-r')))
        self.assertEqual(self.genres()['anime']['tracks'],1)
