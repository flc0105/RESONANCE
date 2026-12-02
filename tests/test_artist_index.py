import io
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mutagen.flac import FLAC
from PIL import Image
from backend.artist_index import ArtistRules
from backend.library import Library


class ArtistRulesTests(unittest.TestCase):
    def test_literal_protection_and_aliases(self):
        rules = ArtistRules(dict(separators=['、', ',', ' & ', '::', ':', '', ','],
            protected_names=['MYTH & ROID', 'A:B', 'A:B:C'],
            aliases={'Jay Chou': '周杰倫', '周杰倫': '周杰伦'}))
        for value, expected in [
            ('MYTH & ROID, Aimer', ['MYTH & ROID', 'Aimer']),
            ('Aimer & MYTH & ROID', ['Aimer', 'MYTH & ROID']),
            ('Aimer、 MYTH & ROID', ['Aimer', 'MYTH & ROID']),
            ('A:B:C::D', ['A:B:C', 'D']),
            ('prefixA:B:C', ['prefixA', 'B', 'C']),
            ('A:B:Cx', ['A:B', 'Cx']),
            ('A&B', ['A&B']), ('A,,B,', ['A', 'B']),
        ]:
            self.assertEqual(rules.split(value), expected, value)
        track = {'artist': 'not used', 'tags': json.dumps([['ARTIST', 'Jay Chou、周杰倫'], ['artist', 'Aimer'], ['©ART', 'MYTH & ROID'], ['TPE1', 'Aimer']])}
        self.assertEqual(rules.resolve(track), ['周杰伦', 'Aimer', 'MYTH & ROID'])
        self.assertEqual(rules.config['aliases']['Jay Chou'], '周杰伦')
        self.assertEqual(ArtistRules().resolve({'artist':'Unknown Artist','tags':'[]'}), ['Unknown Artist'])
        self.assertEqual(ArtistRules().resolve({'artist':'A / B','tags':'[["ARTIST","A"],["ARTIST","B"]]'}), ['A','B'])
        self.assertEqual(ArtistRules().resolve({'artist':'A / B','tags':'[["ARTIST","A / B"]]'}), ['A / B'])
        with self.assertRaises(ValueError): ArtistRules({'aliases':{'A':'B','B':'A'}})


class ArtistIdentityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name); self.music = self.base/'music'; self.music.mkdir()
        self.lib = Library(self.base/'data', self.base/'config.json')
        self.lib.set_config({'roots':[{'path':str(self.music)}]})
        self.root = self.lib.roots()[0]['id']

    def add(self, tid, *values):
        row = dict(id=tid,root=self.root,rel=tid+'.flac',artist=' / '.join(values),tags=json.dumps([['ARTIST',v] for v in values]),title=tid,album_id='album',available=1)
        with self.lib.db() as c: self.lib.index_track(c, row)

    def rows(self): return {r['name']:r for r in self.lib.facets('artist')}

    def rules(self, **rules):
        self.lib.set_config(dict(self.lib.config(),artist_rules=rules))

    def test_rebuild_identity_pagination_and_raw_metadata(self):
        self.add('1','Jay Chou','周杰倫'); self.add('2','周杰伦、Aimer'); self.add('3','MYTH & ROID'); self.add('4','周杰伦')
        with self.lib.db() as c: before = [tuple(r) for r in c.execute('SELECT * FROM tracks ORDER BY id')]
        self.lib.collections.favorite('1',True)
        playlist = self.lib.create_playlist('Test'); self.lib.add_items(playlist['id'],['1','2'])
        self.rules(separators=['、',' & '],protected_names=['MYTH & ROID'],aliases={'Jay Chou':'周杰伦','周杰倫':'周杰伦'})
        rows=self.rows(); self.assertEqual({k:v['count'] for k,v in rows.items()},{'周杰伦':3,'Aimer':1,'MYTH & ROID':1})
        aid=rows['周杰伦']['id']
        self.assertEqual(self.lib.tracks(artist_id=aid,limit=1)['total'],3)
        self.assertEqual(self.lib.tracks(artist_id=aid,limit=1,offset=1)['items'][0]['id'],'2')
        self.assertEqual(self.lib.tracks(artist_id=aid,favorite=True)['total'],1)
        self.assertEqual(self.lib.stats()['tracks'],4); self.assertEqual(self.lib.stats()['artists'],3)
        with self.lib.db() as c:
            self.assertEqual([tuple(r) for r in c.execute('SELECT * FROM tracks ORDER BY id')],before)
            self.assertEqual(c.execute('PRAGMA foreign_key_check').fetchall(),[])
            plan=' '.join(r[3] for r in c.execute('EXPLAIN QUERY PLAN SELECT track_id FROM track_artists WHERE artist_id=?',(aid,)))
            self.assertIn('PRIMARY KEY',plan)
        self.assertEqual([x['id'] for x in self.lib.playlist(playlist['id'])['items']],['1','2'])
        self.add('2','Other')
        self.assertEqual(self.lib.tracks(artist_id=aid)['total'],2)
        self.assertNotIn('Aimer',self.rows())
        with self.lib.db() as c: c.execute("UPDATE tracks SET available=0 WHERE id='4'")
        self.assertEqual(self.lib.tracks(artist_id=aid)['total'],1)
        self.lib=Library(self.base/'data',self.base/'config.json')
        self.assertEqual(self.rows()['周杰伦']['id'],aid)
        self.assertEqual(self.rows()['周杰伦']['count'],1)
        self.rules(); self.assertIn('Jay Chou',self.rows());self.assertIn('周杰倫',self.rows())

    def test_merge_attributes_and_stable_rename(self):
        self.add('1','A');self.add('2','B')
        a,b=(self.rows()[x]['id'] for x in ('A','B'))
        raw=io.BytesIO();Image.new('RGB',(32,32),'red').save(raw,'PNG')
        self.lib.artist_artwork.replace(a,raw.getvalue(),'a.png'); self.lib.artists.set_pin(a,True)
        self.rules(aliases={'A':'B'})
        row=self.rows()['B'];self.assertEqual(row['id'],b);self.assertTrue(row['pinned']);self.assertTrue(row['custom_avatar']);self.assertEqual(row['count'],2)
        self.assertEqual(self.lib.artist_artwork.original(b)[0].read_bytes(),raw.getvalue())
        self.lib.artists.set_pin(b,False)
        self.lib=Library(self.base/'data',self.base/'config.json');self.assertFalse(self.rows()['B']['pinned'])
        self.rules(aliases={'A':'C','B':'C'})
        self.assertEqual(len(self.rows()),1);self.assertTrue(self.rows()['C']['custom_avatar']);self.assertEqual(self.rows()['C']['id'],b);self.assertFalse(self.rows()['C']['pinned'])
        self.rules(); self.assertIn('A',self.rows());self.assertIn('B',self.rows())
        # A new display name for an unmerged identity keeps its ID and configuration.
        self.add('3','D');did=self.rows()['D']['id'];self.lib.artists.set_pin(did,True)
        self.rules(aliases={'D':'Display'})
        self.assertEqual(self.rows()['Display']['id'],did);self.assertTrue(self.rows()['Display']['pinned'])

    def test_bad_rules_and_track_write_are_atomic(self):
        self.add('1','A'); before=self.lib.config(); aid=self.rows()['A']['id']
        with self.assertRaises(ValueError): self.rules(aliases={'A':'B','B':'A'})
        self.assertEqual(self.lib.config(),before);self.assertEqual(self.rows()['A']['id'],aid)
        with self.lib.db() as c:
            with self.assertRaises(ValueError): self.lib.index_track(c,dict(id='1',root=self.root,rel='1.flac',artist='B',tags='not json'))
        self.assertEqual(self.lib.tracks(artist_id=aid)['items'][0]['artist'],'A')

    @unittest.skipUnless(shutil.which('ffmpeg'),'FFmpeg required')
    def test_real_scan_and_rule_rebuild_do_not_write_audio(self):
        path=self.music/'test.flac'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=duration=0.2','-c:a','flac',str(path)],check=True)
        audio=FLAC(path);audio['ARTIST']=['A / B','C、D'];audio.save();before=path.read_bytes()
        self.lib.scan();self.assertEqual(set(self.rows()),{'A / B','C、D'})
        with patch.object(self.lib,'read_track',side_effect=AssertionError('must not read files')):
            self.rules(separators=['、'],aliases={'D':'C'})
            self.lib.scan()
        self.assertEqual(self.lib.scan_status()['error_count'],0)
        self.assertEqual(set(self.rows()),{'A / B','C'});self.assertEqual(self.rows()['C']['count'],1)
        self.assertEqual(path.read_bytes(),before)
