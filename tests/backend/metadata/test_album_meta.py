import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from backend.extensions.catalog.registry import registry_for
from backend.extensions.catalog.identifiers import links_for, normalize_links
from backend.library.service import Library
from backend.metadata.album import save_meta, relocate_meta, release_date
from backend.metadata.repository import get_meta
from backend.extensions.catalog import mora
from backend.extensions.catalog.apple import AppleMetadata
from backend.extensions.catalog.meta_fields import release_type_from_title
from backend.extensions.catalog.metadata import OnlineMetadata
from backend.extensions.catalog.identifiers import cache_key



class AlbumMetaTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.lib = Library(self.base/'data', self.base/'config.json')
        with self.lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('root','root',str(self.lib.data.parent / 'fixture-root')))
        for tid, aid in [('one','album'),('two','album'),('three','other')]:
            with self.lib.database.connect() as c:
                self.lib.indexer.index_track(c, dict(id=tid, library_id='root', rel=tid+'.flac', album_id=aid,
                    artist='Artist', albumartist='Artist', album='Album', title=tid, available=1,
                    date='1990', tags=json.dumps([['DATE','1990'],['ALBUMRELEASEDATE','1995']]), duration=100, search=tid))

    def test_saved_meta_only_and_filtered_summary(self):
        self.assertEqual(self.lib.tracks.tracks(album='album')['album_meta'],{'meta':{},'sources':{}})
        meta = save_meta(self.lib,'album',{'description':'Intro','release_date':'2025/11/21 00:00:00'},{'description':'mora','release_date':'apple'})
        self.assertEqual(meta['meta'],{'description':'Intro','release_date':'2025-11-21'})
        with self.lib.database.connect() as c:
            self.assertEqual(c.execute("SELECT date FROM tracks WHERE id='one'").fetchone()[0],'1990')
            self.assertEqual(get_meta(c,'other')['meta'],{})
        self.lib = Library(self.base/'data',self.base/'config.json')
        with self.lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('root','root',str(self.lib.data.parent / 'fixture-root')))
        result = self.lib.tracks.tracks(album='album',q='one',limit=1)
        self.assertEqual(result['album_meta'],meta)
        self.assertEqual(result['album_summary'],{'count':2,'duration':200.0})
        self.assertEqual(result['total'],1)
        self.assertEqual(save_meta(self.lib,'album',{'description':'','release_date':' '},{}),{'meta':{},'sources':{}})
        with self.lib.database.connect() as c: self.assertEqual(c.execute('SELECT count(*) FROM album_meta').fetchone()[0],0)

    def test_clear_all_overlays_on_save_keeps_associations_and_other_album(self):
        from backend.metadata.repository import saved
        save_meta(self.lib,'album',{'description':'Intro'},{'description':'apple'},[
            {'id':'one','meta':{'isrc':['JPABC2512345']},'sources':{'isrc':'apple'}},
            {'id':'two','meta':{'composer':[]},'sources':{'composer':'custom'}}],identifier_changes=normalize_links({'apple':'123'}, registry_for(self.lib.data)))
        save_meta(self.lib,'other',{'description':'Other'},{},[
            {'id':'three','meta':{'composer':['Other']},'sources':{'composer':'custom'}}])
        with self.lib.database.connect() as c:
            c.execute("UPDATE tracks SET available=0 WHERE id='two'")
        with self.assertRaises(ValueError):
            save_meta(self.lib,'album',{}, {}, [{'id':'three','meta':{},'sources':{}}],clear_tracks=True)
        with self.lib.database.connect() as c:
            self.assertEqual(saved(c,'one')['meta']['isrc'],['JPABC2512345'])
            self.assertEqual(saved(c,'two')['meta'],{'composer':[]})
            self.assertEqual(get_meta(c,'album')['meta'],{'description':'Intro'})
        save_meta(self.lib,'album',{}, {},clear_tracks=True)
        with self.lib.database.connect() as c:
            self.assertEqual(get_meta(c,'album'),{'meta':{},'sources':{}})
            self.assertEqual(links_for(c,'album', registry_for(self.lib.data)),{'apple':'123'})
            for tid in ('one','two'): self.assertEqual(saved(c,tid),{'meta':{},'sources':{}})
            self.assertEqual(saved(c,'three')['meta'],{'composer':['Other']})
            self.assertEqual(get_meta(c,'other')['meta'],{'description':'Other'})
            self.assertEqual(c.execute("SELECT date FROM tracks WHERE id='one'").fetchone()[0],'1990')
        save_meta(self.lib,'album',{'description':'New'},{},[{'id':'one','meta':{'composer':['New']},'sources':{'composer':'custom'}}],clear_tracks=True)
        with self.lib.database.connect() as c: self.assertEqual(saved(c,'one')['meta'],{'composer':['New']})

    def test_clear_scopes_independently(self):
        from backend.metadata.repository import saved
        track = {'id':'one','meta':{'isrc':['JPABC2512345']},'sources':{'isrc':'apple'}}
        album = {'description':'Intro'}
        sources = {'description':'apple'}
        save_meta(self.lib,'album',album,sources,[track],identifier_changes=normalize_links({'apple':'123'}, registry_for(self.lib.data)))
        save_meta(self.lib,'album',{}, {})
        with self.lib.database.connect() as c:
            self.assertEqual(get_meta(c,'album')['meta'],{})
            self.assertEqual(saved(c,'one')['meta'],track['meta'])
            self.assertEqual(links_for(c,'album', registry_for(self.lib.data)),{'apple':'123'})
        save_meta(self.lib,'album',album,sources,clear_tracks=True)
        with self.lib.database.connect() as c:
            self.assertEqual(get_meta(c,'album'),{'meta':album,'sources':sources})
            self.assertEqual(saved(c,'one')['meta'],{})
            self.assertEqual(links_for(c,'album', registry_for(self.lib.data)),{'apple':'123'})

    def test_copyright_storage_and_missing_values(self):
        from backend.extensions.catalog.mapping import extract
        from backend.extensions.catalog.registry import preset_registry
        cfg=preset_registry().get('mora')
        for invalid in (None, '', '  ', 123, []):
            self.assertNotEqual(extract(cfg,'album','copyright',{'master':invalid}).status,'available')
        value='© 2025 Label ℗ 2025 Recording'
        saved=save_meta(self.lib,'album',{'description':'Intro','copyright':value},{'description':'mora','copyright':'qobuz'})
        self.assertEqual(saved['meta'],{'description':'Intro','copyright':value})
        self.assertEqual(self.lib.tracks.tracks(album='album')['album_meta']['sources']['copyright'],'qobuz')
        with self.assertRaises(ValueError):save_meta(self.lib,'album',{'copyright':123},{})
        self.assertEqual(self.lib.tracks.tracks(album='album')['album_meta'],saved)
        self.assertEqual(save_meta(self.lib,'album',{'description':'Intro','copyright':' '},{'copyright':'qobuz'})['meta'],{'description':'Intro'})

    def test_validation_and_atomicity(self):
        save_meta(self.lib,'album',{'release_date':'2025-11-21'}, {})
        for invalid in ['2025','2025-02-29','0000','2025-13-01','2025-11','2025/11-21',123]:
            with self.assertRaises(ValueError): save_meta(self.lib,'album',{'description':'bad','release_date':invalid},{})
        with self.assertRaises(ValueError): save_meta(self.lib,'album',{'genre':'Pop'}, {})
        with self.assertRaises(KeyError): save_meta(self.lib,'missing',{'description':'no'}, {})
        self.assertEqual(self.lib.tracks.tracks(album='album')['album_meta']['meta'],{'release_date':'2025-11-21'})
        self.assertEqual(release_date('2024.02.29'),'2024-02-29')

    def test_move_only_complete_album_and_conflict(self):
        original=save_meta(self.lib,'album',{'description':'Intro'}, {})
        with self.lib.database.connect() as c:
            c.execute("UPDATE tracks SET album_id='other' WHERE id='one'")
            relocate_meta(c,{'album':{'other'}})
            self.assertEqual(get_meta(c,'album'),original)
            self.assertEqual(get_meta(c,'other')['meta'],{})
        save_meta(self.lib,'other',{'description':'Other'}, {})
        with self.assertRaises(ValueError):
            with self.lib.database.connect() as c:
                c.execute("UPDATE tracks SET album_id='other' WHERE id='two'")
                relocate_meta(c,{'album':{'other'}})
        with self.lib.database.connect() as c:
            self.assertEqual(c.execute("SELECT album_id FROM tracks WHERE id='two'").fetchone()[0],'album')
        save_meta(self.lib,'other',{}, {})
        with self.lib.database.connect() as c:
            c.execute("UPDATE tracks SET album_id='other' WHERE id='two'")
            relocate_meta(c,{'album':{'other'}})
            self.assertEqual(get_meta(c,'other'),original)
            self.assertEqual(get_meta(c,'album')['meta'],{})
            c.execute("DELETE FROM tracks WHERE album_id='other'")
            self.assertEqual(get_meta(c,'other'),original)

    def test_mora_mapping_and_raw_cache(self):
        service=OnlineMetadata(self.lib.data); url='https://mora.jp/package/123/ABC/'
        source={'title':'Album','artistName':'Artist','packageComment':'紹介','metaDescription':'fallback',
                'startDate':'2025/11/21 00:00:00','dispStartDate':'2025/11/22 00:00:00',
                'master':'(P) 2025 sanapri','packageId':'CAT','trackList':[{'musicId':'ID','title':'Song'}]}
        raw='moraCallback('+json.dumps(source,ensure_ascii=False)+');'
        params={'provider':'mora','url':url,'field':'description'}
        with patch.object(mora,'metadata',return_value=(source,raw)) as fetch:
            result=service.candidate(params,{'native':{'catalogs':['CAT'],'trackIds':['ID']}})
            self.assertEqual(result['meta'],{'description':'紹介','release_date':'2025-11-22','copyright':'(P) 2025 sanapri'})
            self.assertEqual(result['catalogMatches'],['CAT'])
            # Reopen a new service and a new local album: cache hit, local matches recomputed.
            again=OnlineMetadata(self.lib.data).candidate(dict(params,field='copyright'),{'native':{'catalogs':[],'trackIds':[]}})
            self.assertEqual(again['raw'],raw);self.assertEqual(again['matchedTracks'],0);self.assertEqual(again['catalogMatches'],[])
            fetch.assert_called_once()
            service.candidate(dict(params,refresh=True),{'native':{'catalogs':[],'trackIds':[]}});self.assertEqual(fetch.call_count,2)
            # A different remote product may never reuse the first product's cache.
            service.candidate(dict(params,url='https://mora.jp/package/123/XYZ/'),{'native':{'catalogs':[],'trackIds':[]}});self.assertEqual(fetch.call_count,3)
        self.assertEqual(service.cache.load(*cache_key('mora',url))[0].decode(),raw)
        with self.assertRaises(ValueError):cache_key('mora','https://evil.test/package/123/ABC/')

    def test_mora_non_midnight_delivery_date_from_saved_cache(self):
        from backend.extensions.catalog.mapping import extract
        service=OnlineMetadata(self.lib.data); url='https://mora.jp/package/43000006/00602435247564/'
        source=dict(title='Wonder', artistName='Shawn Mendes', packageId='00602435247564',
                    dispStartDate='2020/12/04 14:00:00', dispStartDateStr='2020.12.04',
                    startDate='2023/03/15 00:00:00', trackList=[dict(musicId='ID',title='Song',startDate='2023/03/15 09:30:01')])
        raw='moraCallback('+json.dumps(source)+');'
        service.cache.save(*cache_key('mora',url),raw)
        with patch.object(mora,'metadata',side_effect=AssertionError('network forbidden')):
            for field in ('release_date','identifiers'):
                result=service.candidate(dict(provider='mora',url=url,field=field),{},cache_only=True)
                self.assertEqual(result['date'],'2020-12-04')
                self.assertEqual(result['meta']['release_date'],'2020-12-04')
                self.assertEqual(result['raw'],raw)
        cfg=service.registry.get('mora')
        self.assertEqual(extract(cfg,'track','release_date',source['trackList'][0]).value,['2023-03-15'])
        for invalid in ('2020/02/30 14:00:00','2020/12/04 24:00:00','2020/12/04 14:60:00','2020/12-04 14:00:00'):
            self.assertEqual(extract(cfg,'album','release_date',dict(source,dispStartDate=invalid)).reason,'value_invalid')
        with self.assertRaises(ValueError): release_date(source['dispStartDate'])

    def test_apple_mapping_and_cache_without_notes(self):
        service=OnlineMetadata(self.lib.data)
        attributes={'url':'https://music.apple.com/jp/album/a/1','name':'Album','artistName':'Artist','releaseDate':'2025-11-21','copyright':'℗ 2025 sanapri','trackCount':1}
        def payload():return {'data':[{'id':'1','type':'albums','attributes':dict(attributes),'relationships':{'tracks':{'data':[{'type':'songs','attributes':{'name':'Song'}}]}}}]}
        # Explicitly construct fixtures so each request owns its response.
        params={'provider':'apple','url':'1','field':'description'}; local={'native':{'catalogs':[],'trackIds':[]}}
        with patch.object(service.adapter('apple').client,'catalog',side_effect=lambda *a:payload()) as fetch:
            result=service.candidate(params,local)
            self.assertEqual(result['meta'],{'release_date':'2025-11-21','copyright':'℗ 2025 sanapri','release_type':'Album'})
            self.assertEqual(service.candidate(dict(params,field='copyright'),local)['raw'],result['raw']);self.assertEqual(fetch.call_count,2)
            attributes['editorialNotes']={'standard':'<p>Long &amp; full</p><p>Second</p>','short':'Short'}
            refreshed=service.candidate(dict(params,refresh=True),local)
            self.assertIn('Long & full',refreshed['meta']['description']);self.assertIn('Second',refreshed['meta']['description'])
            attributes['editorialNotes']={'standard':'   ','short':'Short'}
            self.assertEqual(service.candidate(dict(params,refresh=True),local)['fieldResult'].status,'missing')

    def test_genre_storage_normalization_and_clear(self):
        saved = save_meta(self.lib, 'album', {'genre':[' J-Pop ', 'j-pop','J-POP','ロック','Rock','EDM','Cafe\u0301','Café',''], 'copyright':'℗ Label'}, {'genre':'apple'})
        self.assertEqual(saved['meta']['genre'], ['J-Pop','ロック','Rock','EDM','Cafe\u0301'])
        self.assertEqual(self.lib.tracks.tracks(album='album')['album_meta'], saved)
        for invalid in (None, 'Rock', [1], ['x'*257], ['x']*129):
            with self.assertRaises(ValueError): save_meta(self.lib,'album',{'genre':invalid},{})
            self.assertEqual(self.lib.tracks.tracks(album='album')['album_meta'], saved)
        self.assertEqual(save_meta(self.lib,'album',{'genre':[], 'copyright':'℗ Label'},{'genre':'manual'}), {'meta':{'copyright':'℗ Label'},'sources':{'copyright':'custom'}})

    def test_apple_genre_localization_is_separate_and_cached(self):
        service=OnlineMetadata(self.lib.data)
        attributes={'url':'https://music.apple.com/jp/album/a/1','name':'Album','artistName':'Artist','releaseDate':'2025-11-21','trackCount':1,'genreNames':['J-Pop','ミュージック','アニメ'],'editorialNotes':{'standard':'日本語'}}
        def payload(country,path,deadline):
            if path.endswith('l=en-US'):
                return {'data':[{'id':'1','type':'albums','attributes':dict(attributes,genreNames=['J-Pop','Music','Anime','j-pop']),'relationships':{'tracks':{'data':[{'type':'songs','attributes':{'name':'Song'}}]}}}]}
            return {'data':[{'id':'1','type':'albums','attributes':dict(attributes),'relationships':{'tracks':{'data':[{'type':'songs','attributes':{'name':'Song'}}]}}}]}
        params={'provider':'apple','url':'1','field':'description'};local={'native':{'catalogs':[],'trackIds':[]}}
        with patch.object(service.adapter('apple').client,'catalog',side_effect=payload) as fetch:
            original=service.candidate(params,local)
            self.assertNotIn('genre',original['meta'])
            localized=service.candidate(dict(params,field='genre'),local)
            self.assertEqual(localized['meta']['genre'],['J-Pop','Music','Anime'])
            self.assertEqual(localized['meta']['description'],'日本語')
            self.assertEqual(localized['raw'],original['raw'])
            self.assertEqual(localized['fieldResult'].status,'available')
            self.assertEqual(fetch.call_count,2)
            self.assertEqual(fetch.call_args.args[1],'albums/1?include=tracks&include%5Bsongs%5D=credits&l=en-US')
            self.assertEqual(service.candidate(dict(params,field='genre'),local),dict(localized,cacheOrigin='cache'))
            self.assertEqual(fetch.call_count,2)
            self.assertEqual(service.candidate(params,local),dict(original,cacheOrigin='cache'))
            service.candidate(dict(params,field='genre',refresh=True),local)
            self.assertEqual(fetch.call_count,4)
        self.assertEqual(service.cache.load(*('apple','1','jp','ja'))[0].decode(),original['raw'])
        with patch.object(service.adapter('apple').client,'catalog',side_effect=ValueError('offline')):
            service.cache.save('apple','1','jp','en-US','{"data":[]}')
            self.assertEqual(service.candidate(dict(params,field='genre'),local)['fieldResult'].status,'unavailable')

    def test_qobuz_genre_is_explicitly_unsupported(self):
        from backend.extensions.catalog.mapping import extract
        from backend.extensions.catalog.registry import preset_registry
        cfg=preset_registry().get('qobuz')
        self.assertEqual(extract(cfg,'album','genre',{'genre':{'name':'Rock'}}).status,'unsupported')

    def test_release_type_title_and_compilation_only(self):
        for title, flag, expected in [('Song - Single',False,'Single'),('Song - EP',False,'EP'),('Song - EP',True,'Compilation'),('Song',False,'Album'),('Single',False,'Album'),('Long album - single',False,'Single'),('Single Story',False,'Album')]:
            self.assertEqual(release_type_from_title(title,flag),expected)
        self.assertIsNone(release_type_from_title(None,None))
        for value in ('Single','EP','Album','Compilation'):
            result=save_meta(self.lib,'album',{'release_type':value,'record_label':'Label'}, {'release_type':'apple','record_label':'mora'})
            self.assertEqual(result['meta'],{'release_type':value,'record_label':'Label'})
        with self.assertRaises(ValueError):save_meta(self.lib,'album',{'release_type':'Other'}, {})
