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
from backend.library.artists.rules import ArtistRules
from backend.library.service import Library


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
        self.lib.settings.set_config({'libraries':[{'path':str(self.music)}]})
        self.root = self.lib.settings.enabled_libraries()[0]['id']

    def add(self, tid, *values):
        row = dict(id=tid,library_id=self.root, rel=tid+'.flac',artist=' / '.join(values),tags=json.dumps([['ARTIST',v] for v in values]),title=tid,album_id='album',available=1)
        with self.lib.database.connect() as c: self.lib.indexer.index_track(c, row)

    def test_artist_search_preserves_scope_and_normalizes_names(self):
        with self.lib.database.connect() as c:
            for tid,artist,primary in [('a','Guest','Aimer'),('b','Other','Cafe\u0301')]:
                self.lib.indexer.index_track(c,dict(id=tid,library_id=self.root, rel=tid+'.flac',artist=artist,albumartist=primary,album_id=tid,available=1,tags=json.dumps([['ARTIST',artist],['ALBUMARTIST',primary]])))
        self.assertEqual([r['name'] for r in self.lib.artist_queries.facets('artist',q='aIM')],['Aimer'])
        self.assertEqual([r['name'] for r in self.lib.artist_queries.facets('artist',q='CAFÉ')],['Cafe\u0301'])
        self.assertEqual(self.lib.artist_queries.facets('artist',q='guest'),[])
        self.assertEqual([r['name'] for r in self.lib.artist_queries.facets('artist','all',q='guest')],['Guest'])
        self.assertEqual(self.lib.artist_queries.facets('artist','all',q='%'),[])

    def rows(self): return {r['name']:r for r in self.lib.artist_queries.facets('artist')}

    def rules(self, **rules):
        config=dict(self.lib.settings.config(),artist_rules=rules)
        result=self.lib.settings.set_config(config)
        if "merge_plan" in result:
            self.lib.settings.set_config(dict(config,artist_merge={"signature":result["merge_plan"]["signature"]}))

    def test_rebuild_identity_pagination_and_raw_metadata(self):
        self.add('1','Jay Chou','周杰倫'); self.add('2','周杰伦、Aimer'); self.add('3','MYTH & ROID'); self.add('4','周杰伦')
        with self.lib.database.connect() as c: before = [tuple(r) for r in c.execute('SELECT * FROM tracks ORDER BY id')]
        self.lib.favorites.favorite('1',True)
        playlist = self.lib.playlists.create_playlist('Test'); self.lib.playlists.add_items(playlist['id'],['1','2'])
        self.rules(separators=['、',' & '],protected_names=['MYTH & ROID'],aliases={'Jay Chou':'周杰伦','周杰倫':'周杰伦'})
        rows=self.rows(); self.assertEqual({k:v['count'] for k,v in rows.items()},{'周杰伦':3,'Aimer':1,'MYTH & ROID':1})
        aid=rows['周杰伦']['id']
        self.assertEqual(self.lib.tracks.tracks(artist_id=aid,limit=1)['total'],3)
        self.assertEqual(self.lib.tracks.tracks(artist_id=aid,limit=1,offset=1)['items'][0]['id'],'2')
        self.assertEqual(self.lib.tracks.tracks(artist_id=aid,favorite=True)['total'],1)
        self.assertEqual(self.lib.discovery.stats()['tracks'],4); self.assertEqual(self.lib.discovery.stats()['artists'],3)
        with self.lib.database.connect() as c:
            self.assertEqual([tuple(r) for r in c.execute('SELECT * FROM tracks ORDER BY id')],before)
            self.assertEqual(c.execute('PRAGMA foreign_key_check').fetchall(),[])
            plan=' '.join(r[3] for r in c.execute('EXPLAIN QUERY PLAN SELECT track_id FROM track_artists WHERE artist_id=?',(aid,)))
            self.assertIn('PRIMARY KEY',plan)
        self.assertEqual([x['id'] for x in self.lib.playlists.get(playlist['id'])['items']],['1','2'])
        self.add('2','Other')
        self.assertEqual(self.lib.tracks.tracks(artist_id=aid)['total'],2)
        self.assertNotIn('Aimer',self.rows())
        with self.lib.database.connect() as c: c.execute("UPDATE tracks SET available=0 WHERE id='4'")
        self.assertEqual(self.lib.tracks.tracks(artist_id=aid)['total'],1)
        self.lib=Library(self.base/'data',self.base/'config.json')
        self.assertEqual(self.rows()['周杰伦']['id'],aid)
        self.assertEqual(self.rows()['周杰伦']['count'],1)
        self.rules(); self.assertIn('Jay Chou',self.rows());self.assertIn('周杰倫',self.rows())

    def test_scoped_merge_confirmation_preserves_latest_unrelated_settings(self):
        self.add('1','A'); self.add('2','B')
        settings=self.lib.settings
        original=settings.config()
        change={'artist_rules':{'aliases':{'A':'B'}}}
        preview=settings.patch_config(change)
        self.assertIn('merge_plan',preview)
        self.assertEqual(settings.config(),original)
        settings.patch_config({'streaming':{'ttl_hours':48}})
        settings.patch_config({'lyrics':{'priority':['metadata','sidecar_lrc','directory_lrc','tag']}})
        result=settings.patch_config({**change,'artist_merge':{'signature':preview['merge_plan']['signature']}})
        self.assertEqual(result['artist_rules']['aliases'],{'A':'B'})
        self.assertEqual(result['streaming']['ttl_hours'],48)
        self.assertEqual(result['lyrics']['priority'],['metadata','sidecar_lrc','directory_lrc','tag'])
        self.assertEqual(result['libraries'],original['libraries'])
        self.assertEqual(set(self.rows()),{'B'})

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
        self.assertEqual(len(self.rows()),1);self.assertTrue(self.rows()['C']['custom_avatar']);self.assertNotEqual(self.rows()['C']['id'],b);self.assertFalse(self.rows()['C']['pinned'])
        self.rules(); self.assertIn('A',self.rows());self.assertIn('B',self.rows())
        # A new display identity inherits configuration and keeps the source recoverable.
        self.add('3','D');did=self.rows()['D']['id'];self.lib.artists.set_pin(did,True)
        self.rules(aliases={'D':'Display'})
        self.assertNotEqual(self.rows()['Display']['id'],did);self.assertTrue(self.rows()['Display']['pinned'])

    def test_bad_rules_and_track_write_are_atomic(self):
        self.add('1','A'); before=self.lib.settings.config(); aid=self.rows()['A']['id']
        with self.assertRaises(ValueError): self.rules(aliases={'A':'B','B':'A'})
        self.assertEqual(self.lib.settings.config(),before);self.assertEqual(self.rows()['A']['id'],aid)
        with self.lib.database.connect() as c:
            with self.assertRaises(ValueError): self.lib.indexer.index_track(c,dict(id='1',library_id=self.root, rel='1.flac',artist='B',tags='not json'))
        self.assertEqual(self.lib.tracks.tracks(artist_id=aid)['items'][0]['artist'],'A')

    @unittest.skipUnless(shutil.which('ffmpeg'),'FFmpeg required')
    def test_real_scan_and_rule_rebuild_do_not_write_audio(self):
        path=self.music/'test.flac'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=duration=0.2','-c:a','flac',str(path)],check=True)
        audio=FLAC(path);audio['ARTIST']=['A / B','C、D'];audio.save();before=path.read_bytes()
        self.lib.scanner.scan();self.assertEqual(set(self.rows()),{'A / B','C、D'})
        with patch.object(self.lib.indexer,'read_track',side_effect=AssertionError('must not read files')):
            self.rules(separators=['、'],aliases={'D':'C'})
            self.lib.scanner.scan()
        self.assertEqual(self.lib.scanner.scan_status()['error_count'],0)
        self.assertEqual(set(self.rows()),{'A / B','C'});self.assertEqual(self.rows()['C']['count'],1)
        self.assertEqual(path.read_bytes(),before)

    def test_artist_primary_release_type_reads_saved_metadata_only(self):
        from backend.metadata.album import save_meta
        with self.lib.database.connect() as c:
            for tid,primary in [('a','Lead'),('b','Lead'),('c','Other'),('d','Lead')]:
                self.lib.indexer.index_track(c,dict(id=tid,library_id=self.root, rel=tid+'.flac',artist='Lead',albumartist=primary,
                    album=tid,album_id=tid,codec='FLAC',available=int(tid!='d'),tags=json.dumps([['ARTIST','Lead'],['ALBUMARTIST',primary],['RELEASETYPE','EP'],['COMPOSER','Lead']])))
        identity=self.rows()['Lead']['id']
        save_meta(self.lib,'a',{'release_type':'Album'},{'release_type':'custom'})
        save_meta(self.lib,'c',{'release_type':'Single'},{'release_type':'custom'})
        detail=self.lib.artist_queries.artist_detail(identity)
        self.assertEqual({a['id']:a['release_type'] for a in detail['primary']},{'a':'Album','b':None})
        self.assertEqual([a['id'] for a in detail['appearances']],['c'])
        self.assertNotIn('release_type',detail['appearances'][0])
        self.assertTrue(all('release_type' not in a for a in self.lib.albums.albums()['items']))
        composer=self.lib.artist_queries.artist_detail(identity,'composer')['primary']
        self.assertEqual({a['id'] for a in composer},{'a','b','c'})
        self.assertTrue(all('release_type' not in a for a in composer))
        save_meta(self.lib,'a',{'release_type':'EP'},{})
        self.assertEqual(self.lib.artist_queries.artist_detail(identity)['primary'][0]['release_type'],'EP')
        save_meta(self.lib,'a',{}, {})
        self.assertTrue(all(a['release_type'] is None for a in self.lib.artist_queries.artist_detail(identity)['primary']))

    def test_primary_and_participation_share_identity_and_complete_album_rows(self):
        self.rules(separators=[' & '],aliases={'Lead alias':'Lead'},protected_names=['MYTH & ROID'])
        def add(tid,album,artists,albumartists=None,available=1,year='2024'):
            tags=[['ARTIST',v] for v in artists]+[['ALBUMARTIST',v] for v in (albumartists or [])]
            row=dict(id=tid,library_id=self.root, rel=tid+'.flac',artist=' / '.join(artists),
                albumartist=albumartists[0] if albumartists else ' / '.join(artists),tags=json.dumps(tags),
                title=tid,album=album,album_id=album,date=year,available=available,source='mora',duration=50)
            with self.lib.database.connect() as c: self.lib.indexer.index_track(c,row)
        add('1','Main',['Lead alias','Guest'],['Lead','Co-owner'])
        add('2','Main',['Other'],['Lead','Co-owner'])
        add('3','Guest album',['Lead','Other'],['Various Artists'])
        add('4','Guest album',['Other'],['Various Artists'])
        add('5','Missing',['Lead'],['Lead'],0)
        add('6','Fallback',['Solo','MYTH & ROID'])
        primary=self.rows();all_rows={r['name']:r for r in self.lib.artist_queries.facets('artist','all')}
        self.assertEqual(set(primary),{'Lead','Co-owner','Various Artists','Solo','MYTH & ROID'})
        self.assertEqual(set(all_rows)-set(primary),{'Guest','Other'})
        self.assertEqual(self.lib.discovery.stats()['artists'],5)
        lead=primary['Lead']['id'];co=primary['Co-owner']['id'];guest=all_rows['Guest']['id']
        self.assertEqual({k:v['count'] for k,v in primary.items()},
                         {'Lead':2,'Co-owner':2,'Various Artists':2,'Solo':1,'MYTH & ROID':1})
        self.assertEqual({k:v['count'] for k,v in all_rows.items()},
                         {'Lead':3,'Co-owner':2,'Various Artists':2,'Solo':1,'MYTH & ROID':1,'Guest':1,'Other':3})
        various=primary['Various Artists']['id']
        self.assertEqual(self.lib.artist_queries.artist_detail(various)['primary'][0]['count'],2)
        self.assertEqual(self.lib.artist_queries.artist_detail(various)['artist']['count'],0)
        self.assertEqual(self.lib.tracks.tracks(artist_id=various)['total'],0)
        self.lib.favorites.favorite('1',True);self.lib.favorites.favorite('3',True);self.lib.favorites.favorite('5',True)
        detail=self.lib.artist_queries.artist_detail(lead)
        self.assertEqual(detail['artist']['count'],2)
        self.assertEqual([(a['id'],a['count']) for a in detail['primary']],[('Main',2)])
        self.assertEqual([(a['id'],a['count']) for a in detail['appearances']],[('Guest album',2)])
        self.assertEqual({t['id'] for t in detail['favorites']},{'1','3'});self.assertEqual(detail['favorite_count'],2)
        self.assertEqual({t['id'] for t in self.lib.tracks.tracks(artist_id=lead)['items']},{'1','3'})
        self.assertEqual(self.lib.artist_queries.artist_detail(co)['primary'][0]['id'],'Main')
        self.assertEqual(self.lib.artist_queries.artist_detail(guest)['primary'],[])
        self.assertEqual(self.lib.artist_queries.artist_detail(guest)['appearances'][0]['id'],'Main')
        # Re-index a track, preserve identity and pin; startup rebuild must agree.
        self.lib.artists.set_pin(lead,True)
        add('3','Guest album',['Other'],['Various Artists'])
        self.assertEqual(self.lib.artist_queries.artist_detail(lead)['appearances'],[])
        self.lib=Library(self.base/'data',self.base/'config.json')
        self.assertEqual(self.lib.artist_queries.artist_detail(lead)['artist']['id'],lead);self.assertTrue(self.lib.artist_queries.artist_detail(lead)['artist']['pinned'])
        self.rules(separators=[' & '],aliases={'Lead':'Display','Lead alias':'Display'},protected_names=['MYTH & ROID'])
        self.assertNotEqual(self.rows()['Display']['id'],lead)
        with self.lib.database.connect() as c:
            c.execute("UPDATE tracks SET available=0 WHERE album_id='Main'")
            self.assertEqual(c.execute('PRAGMA foreign_key_check').fetchall(),[])
        self.assertNotIn('Display',self.rows())
        with self.lib.database.connect() as c:
            c.execute("DELETE FROM tracks WHERE id='2'")
            self.assertEqual(c.execute("SELECT count(*) FROM primary_track_artists WHERE track_id='2'").fetchone()[0],0)
        with self.assertRaises(ValueError): self.lib.artist_queries.facets('artist','invalid')
        with self.assertRaises(KeyError): self.lib.artist_queries.artist_detail(999999)

    def test_detail_limits_favorite_preview_and_builds_high_resolution_photo(self):
        for i in range(8):
            self.add(str(i),'A');self.lib.favorites.favorite(str(i),True)
        aid=self.rows()['A']['id']
        self.assertEqual(self.lib.artist_queries.artist_detail(aid)['favorite_count'],8)
        self.assertEqual(len(self.lib.artist_queries.artist_detail(aid)['favorites']),6)
        raw=io.BytesIO();Image.new('RGB',(3000,1800),'red').save(raw,'PNG')
        self.lib.artist_artwork.replace(aid,raw.getvalue(),'a.png')
        artist=self.lib.artist_queries.artist_detail(aid)['artist'];self.assertTrue(artist['custom_avatar'])
        thumb=self.lib.artist_artwork.preview_path(artist['cover'])
        hero=self.lib.artist_artwork.preview_path(artist['photo'])
        with Image.open(thumb) as im:self.assertEqual(im.size,(640,384))
        with Image.open(hero) as im:self.assertEqual(im.size,(2560,1536))
        self.assertEqual(self.lib.artist_artwork.original(aid)[0].read_bytes(),raw.getvalue())
        with patch('backend.media.artist_artwork.cache_image',side_effect=AssertionError('must reuse preview')):
            self.assertEqual(self.lib.artist_artwork.preview_path(artist['photo']),hero)
        self.lib.artist_artwork.delete(aid);self.assertFalse(hero.exists());self.assertIsNone(self.lib.artist_queries.artist_detail(aid)['artist']['photo'])

    def test_artist_presentation_settings_persist_and_reset_crop_on_new_photo(self):
        self.add('1','A'); self.add('2','B')
        aid,bid=(self.rows()[n]['id'] for n in ('A','B'))
        defaults=dict(mode='avatar',x=50,y=20,blur=36)
        def detail(identity): return self.lib.artist_queries.artist_detail(identity)['artist']
        self.assertEqual(detail(aid)['presentation'],defaults)
        with self.assertRaises(ValueError):
            self.lib.artist_artwork.set_presentation(aid,dict(defaults,mode='banner',photo=None))
        raw=io.BytesIO();Image.new('RGB',(48,80),'red').save(raw,'PNG')
        self.lib.artist_artwork.replace(aid,raw.getvalue(),'a.png')
        photo=detail(aid)['photo']; thumb=detail(aid)['cover']
        values=dict(mode='banner',x=12.5,y=4,blur=17,photo=photo)
        expected={k:values[k] for k in defaults}
        self.assertEqual(self.lib.artist_artwork.set_presentation(aid,values),expected)
        self.assertEqual(detail(bid)['presentation'],defaults)
        self.lib=Library(self.base/'data',self.base/'config.json')
        self.assertEqual(detail(aid)['presentation'],expected)
        self.assertEqual(detail(aid)['cover'],thumb)
        self.assertEqual(self.lib.artist_artwork.original(aid)[0].read_bytes(),raw.getvalue())
        for bad in ({'mode':'other'},{'x':101},{'y':-1},{'blur':65},{'x':True},{'y':float('nan')},{'blur':'12'},{'photo':None}):
            with self.assertRaises(ValueError): self.lib.artist_artwork.set_presentation(aid,dict(values,**bad))
        self.assertEqual(detail(aid)['presentation'],expected)
        self.lib.artist_artwork.replace(aid,raw.getvalue(),'same.png')
        self.assertEqual(detail(aid)['presentation'],expected)
        other=io.BytesIO();Image.new('RGB',(80,48),'blue').save(other,'PNG')
        self.lib.artist_artwork.replace(aid,other.getvalue(),'b.png')
        reset=dict(expected,x=50,y=20)
        self.assertEqual(detail(aid)['presentation'],reset)
        with self.assertRaises(ValueError): self.lib.artist_artwork.set_presentation(aid,values)
        self.lib.artist_artwork.delete(aid)
        self.assertEqual(detail(aid)['presentation'],dict(reset,mode='avatar'))
        with self.assertRaises(ValueError):
            self.lib.artist_artwork.set_presentation(aid,dict(reset,photo=None))
        self.assertIsNone(detail(aid)['photo'])
        self.lib.artist_artwork.set_presentation(aid,dict(defaults,photo=None))
        self.assertEqual(detail(aid)['presentation'],defaults)
