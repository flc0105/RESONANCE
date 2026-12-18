import hashlib
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from mutagen.flac import FLAC
from backend.library.service import Library
from backend.core.identity import ident
from backend.core.text import norm


class RandomTracksTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name);self.lib=Library(self.base/'data',self.base/'config.json')
        with self.lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('r','r',str(self.lib.data.parent / 'fixture-r')))

    def test_bounded_random_matches_filters_and_excludes_pending_recent_unavailable(self):
        with self.lib.database.connect() as c:
            for i in range(260):
                self.lib.indexer.index_track(c,dict(id=str(i),library_id='r', rel=f'{i}.flac',album_id='a',album='album',albumartist='A',artist='A' if i<200 else 'B',title=str(i),source='Qobuz' if i<200 else 'mora',search='needle' if i<200 else 'other',tags='[]',available=int(i!=0)))
        first=self.lib.tracks.random_tracks({'q':'needle','source':'Qobuz'},[],[],100)
        self.assertEqual(first['total'],199);self.assertEqual(len(first['items']),100)
        ids=[t['id'] for t in first['items']];self.assertEqual(len(set(ids)),100);self.assertNotIn('0',ids)
        next=self.lib.tracks.random_tracks({'q':'needle','source':'Qobuz'},ids[:20],ids[20:],100)
        self.assertEqual(next['total'],199);self.assertEqual(len(next['items']),99);self.assertFalse(set(ids)&{t['id'] for t in next['items']})
        for i in range(1,12): self.lib.favorites.favorite(str(i),True)
        self.lib.favorites.favorite('0',True)
        p=self.lib.playlists.create_playlist('Random')['id'];self.lib.playlists.add_items(p,[str(i) for i in range(15)])
        selection={'favorite':True,'playlist':str(p)}
        result=self.lib.tracks.random_tracks(selection,['1'],['2','3'],100)
        self.assertEqual(result['total'],11);self.assertEqual({t['id'] for t in result['items']},{str(i) for i in range(4,12)})
        result=self.lib.tracks.random_tracks(selection,['1'],[str(i) for i in range(2,12)],100)
        self.assertEqual({t['id'] for t in result['items']},{str(i) for i in range(2,12)})
        result=self.lib.tracks.random_tracks(selection,[str(i) for i in range(1,12)],[],100)
        self.assertEqual(result,{'items':[],'total':11})
        with self.lib.database.connect() as c: aid=str(c.execute("SELECT id FROM artists WHERE name='A'").fetchone()[0])
        result=self.lib.tracks.random_tracks({'artist_id':aid},[],[],100);self.assertEqual(result['total'],199)
        for sel,exc,hist,limit in [({},[],[],101),({},['x']*202,[],1),({'favorite':'1'},[],[],1),({'invalid':'x'},[],[],1),({},[],[1],1)]:
            with self.assertRaises(ValueError):self.lib.tracks.random_tracks(sel,exc,hist,limit)
        with self.assertRaises(KeyError):self.lib.tracks.random_tracks({'playlist':'99999'},[],[],10)

    @unittest.skipUnless(shutil.which('ffmpeg'),'ffmpeg required')
    def test_mixed_dates_and_missing_date_use_same_album_and_preserve_entry_dates_on_rescan(self):
        music=self.base/'Music';folder=music/'flowering [Qobuz]';folder.mkdir(parents=True)
        fixture=self.base/'fixture.flac'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=frequency=440:duration=0.1','-c:a','flac',str(fixture)],check=True)
        for i in range(1,11):
            f=folder/f'{i:02}.flac';shutil.copyfile(fixture,f);a=FLAC(f)
            a.tags[:]=[('TITLE',f'Track {i}'),('ARTIST','TK'),('ALBUMARTIST','TK'),('ALBUM','flowering'),('TRACKNUMBER',str(i)),('ALBUMID','kvkxpq2m1tzuc'),('DATE','2012-11-07' if i in (8,10) else '2012-06-27')];a.save()
        # A missing date and no private ALBUMRELEASEDATE never affect identity.
        other=music/'other [mora]';other.mkdir()
        for i,date in enumerate(['','2012','2013']):
            f=other/f'{i}.flac';shutil.copyfile(fixture,f);a=FLAC(f);a.tags[:]=[('TITLE',str(i)),('ARTIST','M'),('ALBUM','Other'),('ALBUMARTIST','M')]+([('DATE',date)] if date else []);a.save()
        different=music/'different [Qobuz]';different.mkdir();f=different/'1.flac';shutil.copyfile(fixture,f);a=FLAC(f);a.tags[:]=[('TITLE','Another'),('ARTIST','TK'),('ALBUM','flowering'),('ALBUMARTIST','TK'),('ALBUMID','different-release')];a.save()
        self.lib.settings.set_config({'libraries':[{'name':'Music','path':str(music)}]});self.lib.scanner.scan()
        tracks=self.lib.tracks.tracks(limit=100)['items'];self.assertEqual(len(tracks),14)
        flowering=[t for t in tracks if t['rel'].startswith('flowering')];self.assertEqual(len({t['album_id'] for t in flowering}),1)
        self.assertEqual(len({t['album_id'] for t in tracks if t['rel'].startswith('other')}),1)
        self.assertEqual(len({t['album_id'] for t in tracks}),3)
        # Reproduce old 8+2 database grouping with identical file bytes, then force reindex.
        with self.lib.database.connect() as c:
            for t in flowering:
                old=ident(t['library_id'],norm(t['albumartist']),norm(t['album']),t['date'],'Qobuz','kvkxpq2m1tzuc')
                c.execute('UPDATE tracks SET album_id=?,added_at=? WHERE id=?',(old,1000+t['track'],t['id']))
        self.assertEqual(sorted(a['count'] for a in self.lib.albums.albums()['items']),[1,2,3,8])
        track_id=flowering[0]['id'];self.lib.favorites.favorite(track_id,True);pl=self.lib.playlists.create_playlist('Keep')['id'];self.lib.playlists.add_items(pl,[track_id])
        before={t['id']:t['added_at'] for t in self.lib.tracks.tracks(limit=100)['items']};digests={f:hashlib.sha256(f.read_bytes()).digest() for f in music.rglob('*.flac')}
        self.lib.scanner.scan(force=True)
        after=self.lib.tracks.tracks(limit=100)['items'];self.assertEqual({t['id']:t['added_at'] for t in after},before)
        self.assertEqual(sorted(a['count'] for a in self.lib.albums.albums()['items']),[1,3,10]);self.assertEqual(sorted(a['count'] for a in self.lib.home.read(shelves=('added',))['added']['items']),[1,3,10])
        self.assertEqual({t['date'] for t in after if t['rel'].startswith('flowering')},{'2012-06-27','2012-11-07'})
        self.assertEqual(self.lib.collections.state()['favorites'],[track_id]);self.assertEqual(self.lib.playlists.get(pl)['items'][0]['id'],track_id)
        self.assertEqual({f:hashlib.sha256(f.read_bytes()).digest() for f in music.rglob('*.flac')},digests)
        with self.lib.database.connect() as c:
            self.assertIsNone(c.execute("SELECT name FROM sqlite_master WHERE name='albums'").fetchone())
            self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok')
