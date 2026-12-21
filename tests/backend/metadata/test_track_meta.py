import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.extensions.catalog.registry import registry_for
from backend.extensions.catalog.identifiers import links_for, normalize_links
from backend.metadata.album import save_meta
from backend.library.service import Library
from backend.metadata.track import album_tracks, credit_values, split_credit_names, transfer
from backend.metadata.repository import saved, upsert_track
from backend.metadata.effective import track_tags
from backend.extensions.online_metadata_manager.service import MetadataManager
from metadata.test_support import manager_for
from backend.extensions.catalog.track_credits import match as _match
from backend.extensions.qobuz_downloader.tagging import values as qobuz_tag_values
from backend.library.sources import MORA_MARKER, MORA_TRACK, MORA_PRODUCT


def match(provider,result,rows,protected=(),*,localized_genres=None,**kwargs):
    # Build the actual English response, not a legacy production genre-map API.
    if localized_genres is not None:
        data=json.loads(result['raw'])
        for t in data['data'][0]['relationships']['tracks']['data']:
            t['attributes']['genreNames']=localized_genres.get(str(t['id']),[])
        kwargs['resource']=data
    return _match(provider,result,rows,protected,**kwargs)


def change(tid, values, source='apple'):
    return {'id':tid,'meta':{'genre':values},'sources':{'genre':source}}


def local(tid, title, track, tags=(), disc=1, duration=100, album='album'):
    return dict(id=tid,library_id='root', rel=tid+'.flac',album_id=album,artist='Artist',albumartist='Artist',album='Album',title=title,disc=disc,track=track,duration=duration,source='mora',codec='FLAC',available=1,tags=json.dumps(tags),search=title)


def apple_song(tid, title, track, composer=None, **kw):
    return {'id':tid,'type':'songs','attributes':dict(name=title,discNumber=1,trackNumber=track,composerName=composer,durationInMillis=100000,**kw)}


def apple_response(songs):
    return {'data':[{'id':'123','type':'albums','attributes':{'name':'Album','artistName':'Artist','url':'https://music.apple.com/jp/album/a/123','trackCount':len(songs)},'relationships':{'tracks':{'data':songs}}}]}


class TrackMetaTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        base=Path(temp.name);self.lib=Library(base/'data',base/'config.json')
        with self.lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('root','root',str(self.lib.data.parent / 'fixture-root')))
        self.rows=[local('a','A',1,[('COMPOSER','Local'),('COMPOSER','Earth, Wind & Fire')]),local('b','B',2),local('c','C',1,album='other')]
        with self.lib.database.connect() as c:
            for row in self.rows:self.lib.indexer.index_track(c,row)

    def test_tag_names_and_separators(self):
        self.assertEqual(split_credit_names('鎖那 & samayuzame, A&B、A;Ｂ'),['鎖那','samayuzame','A','B','Ｂ'])
        self.assertEqual(split_credit_names('Earth, Wind & Fire & A',['Earth, Wind & Fire']),['Earth, Wind & Fire','A'])
        self.assertEqual(credit_values([' e\u0301 ','É','B','b']),['e\u0301','B'])
        self.assertEqual(track_tags({'codec':'FLAC','tags':json.dumps([('©wrt','A,B')])}).get('composer',[]),[])
        self.assertEqual(track_tags({'codec':'FLAC','tags':json.dumps([('TCOM','A & B')])}).get('composer',[]),[])
        self.assertEqual(track_tags({'codec':'FLAC','tags':json.dumps([('COMPOSER','X'*300)])}).get('composer',[]),[])

    def test_credit_protected_name_with_spaced_slash(self):
        protected = ['MYTH & ROID']
        self.assertEqual(split_credit_names('MYTH & ROID / TK', protected), ['MYTH & ROID', 'TK'])
        self.assertEqual(split_credit_names('MYTH & ROID', protected), ['MYTH & ROID'])
        self.assertEqual(split_credit_names('TK / MYTH & ROID', protected), ['TK', 'MYTH & ROID'])
        self.assertEqual(split_credit_names('AC/DC / TK', protected + ['AC/DC']), ['AC/DC', 'TK'])
        self.assertEqual(split_credit_names(['MYTH & ROID / TK'], protected), ['MYTH & ROID / TK'])
        row = local('a', 'A', 1, [('COMPOSER', 'MYTH & ROID / TK'), ('LYRICIST', 'MYTH & ROID / TK')])
        expected = ['MYTH & ROID', 'TK']
        self.assertEqual(track_tags(row, protected), {'composer': expected, 'lyricist': expected})
        raw = 'moraCallback(' + json.dumps({'trackList': [{'musicId': '1', 'title': 'A', 'trackNo': 1, 'duration': 100, 'composer': 'MYTH & ROID / TK', 'lyrics': 'MYTH & ROID / TK'}]}) + ')'
        for field in ('composer', 'lyricist'):
            result = match('mora', {'raw': raw, 'catalogs': []}, [row], protected, field=field)
            self.assertTrue(result[0]['matched'])
            self.assertEqual(result[0][field], expected)

    def test_credit_unspaced_slash(self):
        value = "トミタカズキ/Diggy-MO'"
        expected = ['トミタカズキ', "Diggy-MO'"]
        for separator in ('/', ' /', '/ ', ' / '):
            self.assertEqual(split_credit_names(separator.join(expected)), expected)
            self.assertEqual(split_credit_names('MYTH & ROID'+separator+'TK', ['MYTH & ROID']), ['MYTH & ROID', 'TK'])
            self.assertEqual(split_credit_names('TK'+separator+'AC/DC', ['AC/DC']), ['TK', 'AC/DC'])
        self.assertEqual(split_credit_names('/A//B/A/'), ['A', 'B'])
        self.assertEqual(split_credit_names([value]), [value])
        row = local('a', 'A', 1, [('COMPOSER', value), ('LYRICIST', value)])
        self.assertEqual(track_tags(row), {'composer': expected, 'lyricist': expected})
        raw = 'moraCallback(' + json.dumps({'trackList': [{'musicId': '1', 'title': 'A', 'trackNo': 1, 'duration': 100, 'composer': value, 'lyrics': value}]}) + ')'
        for field in ('composer', 'lyricist'):
            result = match('mora', {'raw': raw, 'catalogs': []}, [row], [], field=field)
            self.assertTrue(result[0]['matched'])
            self.assertEqual(result[0][field], expected)

    def test_manual_structured_credits_save_preserves_independent_fields(self):
        original = {'Composer': ['Yuichi Ohno'], 'Vocals': ['reche'], 'Adapter': ['Earth, Wind & Fire']}
        meta = {'composer': ['Independent'], 'credits': original}
        sources = {'composer': 'mora', 'credits': 'apple'}
        with self.lib.database.connect() as c:
            upsert_track(c, 'a', {'meta': meta, 'sources': sources})
        edited = {'Composer': ['大野裕一'], 'Arrangement': ['Earth, Wind & Fire', 'A & B'],
                  'New Role': ['New Name']}
        manual = dict(meta, credits=edited)
        custom = dict(sources, credits='custom')
        save_meta(self.lib, 'album', {}, {}, [{'id': 'a', 'meta': manual, 'sources': custom}])
        with self.lib.database.connect() as c:
            self.assertEqual(saved(c, 'a'), {'meta': manual, 'sources': custom})
        self.assertEqual(self.lib.tracks.track('a', True)['credits']['composer'], ['大野裕一'])
        # Empty Credits is valid; empty role arrays are not.
        with self.assertRaises(ValueError):
            save_meta(self.lib, 'album', {}, {}, [{'id': 'a', 'meta': dict(meta, credits={'Composer': []}), 'sources': custom}])
        with self.lib.database.connect() as c:
            self.assertEqual(saved(c, 'a')['meta'], manual)
        save_meta(self.lib, 'album', {}, {}, [{'id': 'a', 'meta': dict(meta, credits={}), 'sources': custom}])
        with self.lib.database.connect() as c:
            self.assertEqual(saved(c, 'a'), {'meta': dict(meta, credits={}), 'sources': custom})
        self.assertEqual(self.lib.tracks.track('a', True)['credits']['composer'], ['Local', 'Earth, Wind & Fire'])

    def test_shared_overlay_atomic_save_and_reset(self):
        self.assertEqual(album_tracks(self.lib,'album')[0]['track_meta']['meta'],{})
        with self.lib.database.connect() as c:self.assertEqual(c.execute('SELECT count(*) FROM track_meta').fetchone()[0],0)
        save_meta(self.lib,'album',{'genre':['Rock'],'copyright':'© Label'},{},[change('b',['A','a','B'])])
        self.assertEqual(self.lib.tracks.track('b')['track_meta']['meta'],{'genre':['A','B']})
        playlist=self.lib.playlists.create_playlist('P')['id'];self.lib.playlists.add_items(playlist,['b'])
        self.assertEqual(self.lib.playlists.get(playlist)['items'][0]['track_meta'],self.lib.tracks.track('b')['track_meta'])
        with self.assertRaises(ValueError):save_meta(self.lib,'album',{'genre':['Pop']},{},[change('a',['Changed']),change('c',['Wrong'])])
        self.assertEqual(self.lib.tracks.tracks(album='album')['album_meta']['meta']['genre'],['Rock'])
        self.assertEqual(self.lib.tracks.track('a')['track_meta']['sources'],{})
        save_meta(self.lib,'album',{'genre':['Rock']},{},[change('a',[],'manual')])
        self.assertEqual(self.lib.tracks.track('a')['track_meta']['meta'],{'genre':[]})
        self.assertEqual(self.lib.tracks.track('a',True)['tags'],json.loads(self.rows[0]['tags']))
        save_meta(self.lib,'album',{'genre':['Rock']},{},[{'id':'a','meta':{},'sources':{}}])
        self.assertEqual(self.lib.tracks.track('a')['track_meta']['sources'],{})
        with self.lib.database.connect() as c:self.lib.indexer.index_track(c,self.rows[1])
        self.assertEqual(self.lib.tracks.track('b')['track_meta']['meta']['genre'],['A','B'])
        for changes in ([change('b',['A']),change('b',['B'])],[change('b','A')],[change('b',[],'tag')]):
            with self.assertRaises(ValueError):save_meta(self.lib,'album',{}, {},changes)

    def test_explicit_isrc_tag_persists_after_raw_tag_changes(self):
        from backend.library.sources import MORA_ISRC
        tags = [('COMPOSER','Local'),(MORA_ISRC,'jp-abc-25-12345'),('ISRC','USABC2512345')]
        with self.lib.database.connect() as c:
            c.execute('UPDATE tracks SET tags=? WHERE id=?',(json.dumps(tags),'a'))
        row=album_tracks(self.lib,'album')[0]
        self.assertEqual(row['saved_track_meta'],{'meta':{},'sources':{}})
        self.assertNotIn('tag_meta',row)
        self.assertEqual(row['track_meta']['meta'],{})
        manager = manager_for(self.lib)
        profile = manager.policy(); profile['track']['isrc'] = ['tag']
        manager.save_settings({'profile':profile})
        result = manager.fetch_metadata({'albumId':'album','provider':'tag','field':'isrc'})
        payload=dict(id='a',meta={'isrc':result['trackCredits'][0]['isrc']},sources={'isrc':'tag'})
        save_meta(self.lib,'album',{}, {},[payload])
        self.assertEqual(album_tracks(self.lib,'album')[0]['saved_track_meta'],{k:payload[k] for k in ('meta','sources')})
        self.assertEqual(self.lib.tracks.track('a',True)['tags'],[list(v) for v in tags])
        with self.lib.database.connect() as c:
            c.execute('UPDATE tracks SET tags=? WHERE id=?',(json.dumps([('COMPOSER','Changed'),('ISRC','GBABC2512345')]),'a'))
        save_meta(self.lib,'album',{}, {},[payload])
        self.assertEqual(self.lib.tracks.track('a')['track_meta']['meta'],payload['meta'])
        save_meta(self.lib,'album',{}, {},[dict(id='a',meta={},sources={})])
        self.assertEqual(album_tracks(self.lib,'album')[0]['saved_track_meta'],{'meta':{},'sources':{}})
        self.assertEqual(self.lib.tracks.track('a')['track_meta']['meta'],{})

    def test_empty_saved_genre_does_not_expose_original_tags(self):
        tags = [('COMPOSER', 'Local composer'), ('LYRICIST', 'Local writer'), ('GENRE', 'Rock')]
        row = dict(self.rows[0], tags=json.dumps(tags))
        with self.lib.database.connect() as c:
            self.lib.indexer.index_track(c, row)
        expected = {'genre': ['Rock']}
        self.assertEqual(track_tags(row)['genre'], expected['genre'])
        self.assertEqual(album_tracks(self.lib, 'album')[0]['track_meta']['meta'], {})
        empty = dict.fromkeys(expected, [])
        sources = dict.fromkeys(expected, 'custom')
        save_meta(self.lib, 'album', {}, {}, [{'id': 'a', 'meta': empty, 'sources': sources}])
        with self.lib.database.connect() as c:
            self.assertEqual(saved(c, 'a'), {'meta': empty, 'sources': sources})
        reopened = album_tracks(self.lib, 'album')[0]
        self.assertNotIn('tag_meta', reopened)
        self.assertEqual(reopened['track_meta'], {'meta': empty, 'sources': sources})
        self.assertEqual(self.lib.tracks.track('a', True)['tags'], [list(pair) for pair in tags])
        save_meta(self.lib, 'album', {}, {}, [{'id': 'a', 'meta': {}, 'sources': {}}])
        self.assertEqual(album_tracks(self.lib, 'album')[0]['track_meta']['meta'], {})

    def test_transfer_conflicts_and_cleanup(self):
        save_meta(self.lib,'album',{}, {},[change('a',['A']),change('b',['B'])])
        with self.assertRaises(ValueError):
            with self.lib.database.connect() as c:transfer(c,'a','b')
        with self.lib.database.connect() as c:
            self.assertEqual(saved(c,'a')['meta']['genre'],['A'])
            transfer(c,'a','b','source')
            self.assertEqual(saved(c,'a')['meta'],{})
            self.assertEqual(saved(c,'b')['meta']['genre'],['A'])
            c.execute("UPDATE tracks SET available=0 WHERE id='b'")
        self.assertEqual(self.lib.maintenance.removal_preview(['b'])['personal'],1)
        self.lib.maintenance.remove_unavailable(['b'],False,1,self.lib.maintenance.removal_preview(['b'])['signature'])
        with self.lib.database.connect() as c:self.assertEqual(saved(c,'b')['meta'],{})

    def test_apple_match_and_shared_cache(self):
        songs=[apple_song('2','B',2,'鎖那 & samayuzame'),apple_song('1','A',1,'First'),apple_song('3','Extra',3,'X')]
        data=apple_response(songs)
        svc=manager_for(self.lib);self.addCleanup(svc.close)
        url='https://music.apple.com/jp/album/a/123'
        with patch.object(svc.metadata.adapter('apple').client,'catalog',return_value=data) as fetch:
            svc.fetch_metadata({'albumId':'album','provider':'apple','url':url,'field':'description'})
            result=svc.fetch_metadata({'albumId':'album','provider':'apple','url':url,'field':'description'})
            self.assertEqual(fetch.call_count,2)
        self.assertEqual([r['composer'] for r in match('apple',result,self.rows[:2])],[['First'],['鎖那','samayuzame']])
        # Duplicate remote positions are rejected; a different title is accepted at a verified position and duration.
        bad=apple_response([apple_song('1','A',1,'X'),apple_song('2','A',1,'Y'),apple_song('3','Different',2,'Z')])
        result=match('apple',{'raw':json.dumps(bad),'catalogs':['123']},self.rows[:2])
        self.assertEqual([r['matched'] for r in result],[False,True])

    def test_mora_identity(self):
        row=local('m','M',8,[(MORA_MARKER,'10006001'),(MORA_PRODUCT,'CAT-S01001'),(MORA_TRACK,'1234')])
        track={'materialNo':1234,'distPartNo':'CAT-S01001','musicId':'PX0000001234','title':'M','composer':'A,B'}
        def result(t): return {'raw':'moraCallback('+json.dumps({'trackList':[t]})+');','catalogs':['CAT']}
        self.assertEqual(match('mora',result(track),[row])[0]['composer'],['A','B'])
        self.assertTrue(match('mora',result(dict(track,distPartNo='WRONG-S01001')),[row])[0]['matched'])
        self.assertTrue(match('mora',result(dict(track,distPartNo=None,title='Renamed')),[row])[0]['matched'])
        self.assertFalse(match('mora',result(dict(track,materialNo=5678,musicId='1234')),[row])[0]['matched'])
        self.assertFalse(match('mora',result(track),[dict(row,tags=json.dumps([(MORA_PRODUCT,'CAT-S01001'),(MORA_TRACK,'1234')]))])[0]['matched'])

    def test_mora_single_disc_user_response(self):
        # Relevant fields from the user's Hush a by little girl JSONP, first four complete tracks.
        tracks = [
            dict(musicId='PX0010649170', title='さよなら、テディベア', trackNo=1, duration=268, composer='mikito', lyrics='鎖那,mikito'),
            dict(musicId='PX0010649171', title='鍵っ子', trackNo=2, duration=239, composer='鎖那', lyrics='鎖那'),
            dict(musicId='PX0010649172', title='ひねくれ', trackNo=3, duration=252, composer='鎖那,岸田勇気', lyrics='鎖那'),
            dict(musicId='PX0010649173', title='彼女は旅に出る', trackNo=4, duration=220, composer='鎖那', lyrics='鎖那'),
        ]
        data = dict(title='Hush a by little girl', artistName='鎖那', packageId='TCJPR0000393903', materialNo=10649169, trackList=tracks)
        raw = 'moraCallback('+json.dumps(data, ensure_ascii=False)+');'
        expected = [['mikito'], ['鎖那'], ['鎖那','岸田勇気'], ['鎖那']]
        rows = [local('m'+str(t['trackNo']), t['title'], t['trackNo'], duration=t['duration'], album='mora-example') for t in tracks]
        for row in rows:
            row.update(source='Qobuz', artist='鎖那', albumartist='鎖那', album=data['title'])
        result = match('mora', {'raw':raw, 'catalogs':[data['packageId']]}, rows)
        self.assertEqual([r['matched'] for r in result], [True]*4)
        self.assertEqual([r['composer'] for r in result], expected)
        # Exercise actual Organizer candidate and cache paths without a network request.
        with self.lib.database.connect() as c:
            for row in rows: self.lib.indexer.index_track(c,row)
        svc = manager_for(self.lib); self.addCleanup(svc.close)
        params = {'albumId':'mora-example','provider':'mora','url':'https://mora.jp/package/00000175/TCJPR0000393903/','field':'credits'}
        with patch('backend.extensions.catalog.mora.metadata', return_value=(data,raw)) as fetch:
            for _ in range(2):
                result = svc.fetch_metadata(params)
                self.assertEqual([r['credits']['Composer'] for r in result['trackCredits']], expected)
                self.assertEqual(result['raw'], raw)
            lyricist = svc.fetch_metadata(params)
            self.assertEqual([r['credits']['Lyricist'] for r in lyricist['trackCredits']], [['鎖那','mikito'],['鎖那'],['鎖那'],['鎖那']])
            self.assertEqual(fetch.call_count,1)

    def test_mora_missing_disc_matching_boundaries(self):
        row = local('m','M',1,duration=100)
        track = dict(musicId='m1',title='M',trackNo=1,duration=100,composer='A,B',lyrics='Not Composer')
        def resolve(tracks, rows=(row,)):
            raw = 'moraCallback('+json.dumps({'trackList':tracks})+');'
            return match('mora',{'raw':raw,'catalogs':['CAT']},rows)
        self.assertEqual(resolve([track])[0]['composer'],['A','B'])
        self.assertTrue(resolve([dict(track,duration=103)])[0]['matched'])
        for remote in (dict(track,duration=104),dict(track,trackNo=2),dict(track,discNo=2)):
            self.assertFalse(resolve([remote])[0]['matched'])
        self.assertTrue(resolve([dict(track,title='Different')])[0]['matched'])
        self.assertTrue(resolve([dict(track,discNo=1)])[0]['matched'])
        self.assertTrue(resolve([dict(track,discNo=2)],[dict(row,disc=2)])[0]['matched'])
        self.assertFalse(resolve([track,dict(track,musicId='m2')])[0]['matched'])
        self.assertTrue(all(not r['matched'] for r in resolve([track],[row,dict(row,id='other',disc=2)])))
        self.assertFalse(resolve([track,dict(track,musicId='m2',title='Other',discNo=2)])[0]['matched'])
        self.assertEqual(resolve([dict(track,composer=None)])[0]['composer'],[])
        self.assertTrue(resolve([dict(track,composer=None)])[0]['matched'])
        # A trusted ID still works on a multi-disc album independently of duration.
        tagged = dict(row,disc=2,tags=json.dumps([(MORA_MARKER,'10006001'),(MORA_PRODUCT,'CAT-S01001'),(MORA_TRACK,'1234')]))
        native = dict(track,materialNo=1234,distPartNo='CAT-S01001')
        self.assertTrue(resolve([native],[tagged])[0]['matched'])
        self.assertTrue(resolve([dict(native,duration=104)],[tagged])[0]['matched'])

    def test_qobuz_composer_field_only(self):
        row=local('q','Q',1)
        credits='Hiroyuki Sawano, Composer - Other, ComposerLyricist'
        for field, expected in [({'composer':{'name':'澤野弘之'}}, ['澤野弘之']),
                                ({'composer':{'name':'鎖那 & samayuzame'}}, ['鎖那','samayuzame']),
                                ({'composer':{'name':'A,B、C;D'}}, ['A','B','C','D']),
                                ({}, []), ({'composer':None}, []),
                                ({'composer':{}}, []), ({'composer':{'name':''}}, []),
                                ({'composer':{'name':'  '}}, []), ({'composer':{'name':42}}, []),
                                ({'composer':'Invalid'}, [])]:
            with self.subTest(field=field):
                track=dict(id=12,title='Q',track_number=1,media_number=1,duration=100,performers=credits,**field)
                album=dict(id='album',tracks={'items':[track]})
                result=match('qobuz',{'raw':json.dumps(album),'catalogs':['album']},[row])[0]
                self.assertTrue(result['matched'])
                self.assertEqual(result['composer'],expected)
                self.assertEqual(set(result),{'id','title','disc','track','matched','composer','fieldResult'})
                if expected:
                    self.assertEqual(result['composer'],split_credit_names(qobuz_tag_values(album,track)['COMPOSER']))
        # Even when role-like local tags exist, they are not Composer tags.
        self.assertEqual(track_tags({'codec':'FLAC','tags':json.dumps([('PERFORMERS',credits)])}).get('composer',[]),[])

    def test_qobuz_composer_cached_response(self):
        aid='n41jgqoxa3swa'
        data={'id':aid,'title':'Album','artist':{'name':'Artist'},'tracks':{'items':[
            dict(id=1,title='A',track_number=1,media_number=1,duration=100,
                 composer={'name':'澤野弘之'},performers='Hiroyuki Sawano, Composer'),
            dict(id=2,title='B',track_number=2,media_number=1,duration=100,
                 performers='Another, Composer')]}}
        raw=json.dumps(data,ensure_ascii=False).encode('utf-8')
        svc=manager_for(self.lib);self.addCleanup(svc.close)
        for origin in ('cache','history'):
            with self.subTest(origin=origin), patch.object(svc.metadata.adapter('qobuz').cache,'load',return_value=(data,raw,{},origin)), patch('backend.extensions.catalog.qobuz.Client') as client:
                result=svc.fetch_metadata({'albumId':'album','provider':'qobuz','url':aid,'field':'description'})
                self.assertEqual([r['composer'] for r in match('qobuz',result,self.rows[:2])],[['澤野弘之'],[]])
                self.assertEqual(result['raw'].encode('utf-8'),raw)
                self.assertEqual(result['cacheOrigin'],origin)
                client.assert_not_called()

    def test_product_isrc_preview_compares_only_valid_unambiguous_matched_tags(self):
        from backend.extensions.catalog.track_credits import isrc_preview
        from backend.library.sources import MORA_ISRC
        rows = [local('a','A',1,[(MORA_ISRC,'jp-abc-25-12345'),('ISRC','USABC2512345')]),
                local('b','B',2,[('ISRC','JPABC2512346')]),
                local('c','C',3), local('d','D',4,[('ISRC','JPABC2512347')]),
                local('e','E',5,[('ISRC','JPABC2512345'),('ISRC','JPABC2512346')]),
                local('f','F',6,[('ISRC','JPABC2512348')]),
                local('g','G',7,[('ISRC','invalid')]), local('h','H',8)]
        songs = [apple_song(str(i),r['title'],r['track'],isrc=v) for i,(r,v) in enumerate(zip(rows,['USABC2512345','jp-abc-25-12346','USABC2512346',None,'USABC2512347','USABC2512348','USABC2512349',None]),1)]
        songs[5]['attributes']['durationInMillis']=200000  # different recording; no match
        result={'raw':json.dumps(apple_response(songs)), 'catalogs':['123']}
        from backend.extensions.catalog.metadata import OnlineMetadata
        metadata=OnlineMetadata()
        preview=isrc_preview(metadata,'apple',result,rows)
        self.assertEqual(preview['isrcConflicts'],[dict(id='a',title='A',disc=1,track=1,tagIsrc='JPABC2512345',remoteIsrc='USABC2512345')])
        self.assertEqual([t['isrc'] for t in preview['productTracks']],['USABC2512345','JPABC2512346','USABC2512346','','USABC2512347','USABC2512348','USABC2512349',''])
        self.assertEqual(isrc_preview(metadata,'mora',result,rows),{})

    def test_isrc_preview_uses_mapping_not_matching_path_for_registered_provider(self):
        from copy import deepcopy
        from backend.extensions.catalog.track_credits import isrc_preview, cached_isrc_comparison
        from backend.extensions.catalog.registry import validate
        from backend.extensions.catalog.metadata import OnlineMetadata
        from backend.extensions.catalog.handlers import register_handler
        metadata=OnlineMetadata()
        cfg=deepcopy(metadata.registry.get('apple'))
        cfg['id']='example-isrc'
        cfg['matching']['remoteTrack'].pop('isrc')
        cfg['mapping']['track']['isrc']={'handler':'test.isrc219','inputs':{'code':'recordingCode'}}
        register_handler('test.isrc219',lambda code:code)
        cfg=validate(cfg)
        rows=[local('a','A',1,[('ISRC','JPABC2512345')]),local('b','B',2)]
        data=apple_response([apple_song('1','A',1,recordingCode='US-ABC-25-12345'),apple_song('2','B',2,recordingCode='bad')])
        result={'raw':json.dumps(data),'catalogs':['123'],'url':'123'}
        with patch.dict(metadata.registry.configs,{'example-isrc':cfg}):
            self.assertEqual(isrc_preview(metadata,'example-isrc',result,rows)['productTracks'],[{'title':'A','isrc':'USABC2512345'},{'title':'B','isrc':''}])
            self.assertEqual(isrc_preview(metadata,'example-isrc',result,rows)['isrcConflicts'][0]['remoteIsrc'],'USABC2512345')
            self.assertEqual(cached_isrc_comparison(metadata,'example-isrc',result,rows)[0],{'a':'USABC2512345'})
            cfg['mapping']['track']['isrc']={'path':'recordingCode','resource':'tracks_en','joinBy':'track_id'}
            with patch.object(metadata,'resource',return_value=(data,'cache')) as resource:
                self.assertEqual(isrc_preview(metadata,'example-isrc',result,rows)['productTracks'][0]['isrc'],'USABC2512345')
                resource.assert_called_once_with('example-isrc','tracks_en','123',cache_only=True)
            with patch.object(metadata,'resource',side_effect=FileNotFoundError('missing')):
                self.assertEqual(isrc_preview(metadata,'example-isrc',result,rows)['isrcConflicts'],[])

    def test_provider_diagnostic_matching_does_not_follow_local_isrc(self):
        from backend.extensions.catalog.track_credits import cached_isrc_comparison
        from backend.extensions.catalog.metadata import OnlineMetadata
        metadata=OnlineMetadata()
        rows=[local('a','A',1,[('ISRC','USABC2512346')]),local('b','B',2,[('ISRC','USABC2512345')])]
        result={'raw':json.dumps(apple_response([apple_song('1','A',1,isrc='USABC2512345'),apple_song('2','B',2,isrc='USABC2512346')])), 'catalogs':['123']}
        self.assertEqual(cached_isrc_comparison(metadata,'apple',result,rows)[0],{'a':'USABC2512345','b':'USABC2512346'})

    def test_unique_isrc_and_version(self):
        row=local('a','A',4,[('ISRC','JP123')]); remote=apple_response([apple_song('1','A',2,'X',isrc='JP123')])
        self.assertTrue(match('apple',{'raw':json.dumps(remote),'catalogs':['123']},[row])[0]['matched'])
        row['duration']=120
        self.assertTrue(match('apple',{'raw':json.dumps(remote),'catalogs':['123']},[row])[0]['matched'])
        # Duplicate identities remain ambiguous; duration alone cannot resolve them.
        duplicate=apple_response([apple_song('1','A',2,'X',isrc='JP123'),apple_song('2','B',3,'Y',isrc='JP123')])
        self.assertFalse(match('apple',{'raw':json.dumps(duplicate),'catalogs':['123']},[row])[0]['matched'])
        self.assertTrue(all(not r['matched'] for r in match('apple',{'raw':json.dumps(remote),'catalogs':['123']},[row,dict(row,id='other')])))


    def test_lyricist_uses_mora_lyrics_and_shared_cache(self):
        data = {'title':'Album','artistName':'Artist','packageId':'CAT','materialNo':10649169,'trackList':[
            dict(musicId='a', title='A', trackNo=1, duration=100, composer='mikito', lyrics='鎖那,mikito'),
            dict(musicId='b', title='B', trackNo=2, duration=100, composer='鎖那', lyrics=None, lyricsKana='サナ')]}
        raw='moraCallback('+json.dumps(data,ensure_ascii=False)+');'
        svc=manager_for(self.lib);self.addCleanup(svc.close)
        params={'albumId':'album','provider':'mora','url':'https://mora.jp/package/00000175/CAT/','field':'credits'}
        with patch('backend.extensions.catalog.mora.metadata',return_value=(data,raw)) as fetch:
            composer=svc.fetch_metadata(params)
            lyricist=svc.fetch_metadata(params)
            self.assertEqual(fetch.call_count,1)
        self.assertEqual([r['credits']['Composer'] for r in composer['trackCredits']],[['mikito'],['鎖那']])
        self.assertEqual([r['credits'].get('Lyricist',[]) for r in lyricist['trackCredits']],[['鎖那','mikito'],[]])
        self.assertTrue(all(r['matched'] for r in lyricist['trackCredits']))
        self.assertEqual(lyricist['trackField'],'credits')
        with self.assertRaises(ValueError):
            svc.fetch_metadata(dict(params,field='lyricist',provider='apple',url='123'))

    def test_apple_track_genre_is_english_independent_and_cached(self):
        ja=apple_response([apple_song('1','A',1,'TK',genreNames=['J-Pop','ミュージック']),apple_song('2','B',2,'TK',genreNames=['ロック','ミュージック'])])
        ja['data'][0]['attributes']['genreNames']=['J-Pop','ミュージック']
        # English titles and order differ; genres must follow song IDs, not position or album classification.
        en=apple_response([apple_song('2','Translated B',2,'TK',genreNames=['Rock','Music','rock']),apple_song('1','Translated A',1,'TK',genreNames=['J-Pop','Music','Anime'])])
        en['data'][0]['attributes']['genreNames']=['J-Pop','Music']
        svc=manager_for(self.lib);self.addCleanup(svc.close)
        params={'albumId':'album','provider':'apple','url':'123','field':'track_genre'}
        with patch.object(svc.metadata.adapter('apple').client,'catalog',side_effect=lambda region,path,deadline: en if 'l=en-US' in path else ja) as fetch:
            first=svc.fetch_metadata(params)
            second=svc.fetch_metadata(params)
            self.assertEqual(fetch.call_count,2)
            self.assertEqual(first['cacheOrigin'],'online');self.assertEqual(second['cacheOrigin'],'cache')
            self.assertNotIn('genre',second['meta'])
            self.assertEqual([r['genre'] for r in second['trackCredits']],[['J-Pop','Music','Anime'],['Rock','Music']])
            self.assertTrue(all(r['matched'] for r in second['trackCredits']))
            # Album genre can reuse the same full English response.
            album=svc.fetch_metadata(dict(params,field='genre'))
            self.assertEqual(fetch.call_count,2);self.assertEqual(album['meta']['genre'],['J-Pop','Music'])
        mora_data={'title':'Album','artistName':'Artist','packageId':'CAT','trackList':[dict(musicId='a',title='A',trackNo=1,duration=100,composer='Not Genre')]}
        with patch('backend.extensions.catalog.mora.metadata',return_value=(mora_data,'moraCallback('+json.dumps(mora_data)+');')), patch.object(svc.metadata.adapter('apple'),'localized_resource') as localized:
            preview=svc.fetch_metadata(dict(params,provider='mora',url='https://mora.jp/package/123/CAT/'))
            localized.assert_not_called()
        self.assertFalse(preview['trackFieldSupported'])
        self.assertEqual([r['genre'] for r in preview['trackCredits']],[[],[]])
        missing=match('apple',first,self.rows[:2],field='genre',localized_genres={'1':['J-Pop']})
        self.assertEqual([r['genre'] for r in missing],[['J-Pop'],[]])
        # English album-only cache must not be mistaken for song-level data.
        svc.metadata.cache.save('apple','123','jp','en-US',json.dumps({'data':[{'id':'123','type':'albums','attributes':{'genreNames':['J-Pop']}}]}))
        with patch.object(svc.metadata.adapter('apple').client,'catalog',return_value=en) as fetch:
            self.assertEqual(svc.fetch_metadata(params)['fieldResult']['status'],'unavailable')
            self.assertEqual(fetch.call_count,0)
            self.assertEqual(svc.fetch_metadata(dict(params,refresh=True))['trackCredits'][1]['genre'],['Rock','Music'])
            self.assertEqual(fetch.call_count,2)
        with patch.object(svc.metadata.adapter('apple').client,'catalog',side_effect=ValueError('offline')):
            svc.metadata.cache.save('apple','123','jp','en-US',json.dumps({'data':[]}))
            self.assertEqual(svc.fetch_metadata(params)['fieldResult']['status'],'unavailable')

    def test_multi_field_overlay_tags_and_merge(self):
        a={'id':'a','meta':{'copyright':['A; B & C'],'genre':['Rock','rock']},'sources':{'copyright':'manual','genre':'apple'}}
        b={'id':'b','meta':{'isrc':['JPABC2512345'],'copyright':['Other']},'sources':{'isrc':'mora','copyright':'mora'}}
        save_meta(self.lib,'album',{'genre':['J-Pop']},{'genre':'manual'},[a,b])
        effective=self.lib.tracks.track('a')['track_meta']
        self.assertEqual(effective['meta'],{'copyright':['A; B & C'],'genre':['Rock']})
        self.assertEqual(effective['sources']['copyright'],'manual')
        for bad in ({'id':'a','meta':{'copyright':['A']},'sources':{'copyright':''}},{'id':'a','meta':{'genre':['Rock']},'sources':{'genre':'tag'}}):
            with self.assertRaises(ValueError):save_meta(self.lib,'album',{}, {},[bad])
        save_meta(self.lib,'album',{}, {},[{'id':'a','meta':{'lyrics':['X']},'sources':{'lyrics':'mora'}}],remove=[])
        with self.lib.database.connect() as c:
            from backend.metadata.track import metadata_conflicts
            self.assertEqual(metadata_conflicts(saved(c,'a'),saved(c,'b')),['copyright'])
            with self.assertRaises(ValueError):transfer(c,'a','b')
            transfer(c,'a','b','source')
            self.assertEqual(saved(c,'b')['meta'],{'isrc':['JPABC2512345'],'genre':['Rock'],'copyright':['A; B & C']})
            self.assertEqual(saved(c,'a')['meta'],{})
        self.assertEqual(self.lib.tracks.tracks(album='album')['album_meta']['meta']['genre'],['J-Pop'])

    def test_one_click_reuses_provider_data_and_never_saves(self):
        svc=manager_for(self.lib)
        url='https://mora.jp/package/00000175/CAT/'
        mora_data={'title':'Album','artistName':'Artist','packageId':'CAT','trackList':[
            dict(musicId='a',title='A',trackNo=1,duration=100,composer='New A',lyrics='Writer'),
            dict(musicId='b',title='B',trackNo=2,duration=100,composer='New B')]}
        ja=apple_response([apple_song('1','A',1),apple_song('2','B',2)])
        ja['data'][0]['attributes'].update(releaseDate='2020-01-01',copyright='℗ Label',editorialNotes={'standard':'Apple intro'})
        en=apple_response([apple_song('1','Translated A',1,genreNames=['J-Pop','Music','Anime']),apple_song('2','Translated B',2,genreNames=['Rock','Music'])])
        en['data'][0]['attributes']['genreNames']=['J-Pop','Music']
        save_meta(self.lib,'album',{'copyright':'Old'},{'copyright':'qobuz'},[change('a',['Old'])],identifier_changes=normalize_links({'apple':'123','qobuz':'oldq'}, registry_for()))
        pending={'mora':url}
        with patch('backend.extensions.catalog.mora.metadata',return_value=(mora_data,'moraCallback('+json.dumps(mora_data)+');')) as mora_fetch, \
             patch.object(svc.metadata.adapter('apple').client,'catalog',side_effect=lambda region,path,deadline:en if 'l=en-US' in path else ja) as apple_fetch, \
             patch.object(svc.metadata.adapter('qobuz'),'candidate',return_value={'url':'https://play.qobuz.com/album/oldq','raw':json.dumps({'id':'oldq','tracks':{'items':[]}}),'meta':{}}) as qobuz_fetch:
            album_result=svc.batch_metadata({'albumId':'album','scope':'album','pendingLinks':pending})
            result=svc.batch_metadata({'albumId':'album','scope':'track','pendingLinks':pending})
            self.assertEqual(set(album_result['results']),{'description','release_date','copyright','genre','release_type'})
            self.assertEqual(set(result['results']),{'composer','lyricist','arranger','producer','credits','track_genre','track_copyright','isrc','track_release_date'})
            self.assertEqual(result['missing'],{})
            self.assertEqual(set(album_result['missing']),{'record_label'})
            self.assertEqual(album_result['results']['description']['source'],'apple')
            self.assertEqual(result['results']['credits']['trackCredits'][0]['credits'].get('Lyricist'), None)
            self.assertEqual(result['results']['track_genre']['trackCredits'][1]['genre'],['Rock','Music'])
            mora_fetch.assert_called_once();qobuz_fetch.assert_called_once();self.assertEqual(apple_fetch.call_count,2)
        from backend.metadata.repository import get_meta
        with self.lib.database.connect() as c:
            self.assertEqual(get_meta(c,'album')['meta'],{'copyright':'Old'})
            self.assertEqual(saved(c,'a')['meta']['genre'],['Old'])
            self.assertNotIn('mora',links_for(c,'album', registry_for()))

    def test_one_click_allows_partial_associations_and_provider_failure_is_isolated(self):
        svc=manager_for(self.lib)
        ja=apple_response([apple_song('1','A',1),apple_song('2','B',2)])
        ja['data'][0]['attributes'].update(releaseDate='2020-01-01',copyright='℗ Label',genreNames=['Rock'],editorialNotes={'standard':'Apple intro'})
        for song in ja['data'][0]['relationships']['tracks']['data']:
            song['attributes']['genreNames']=['Rock']
        with patch.object(svc.metadata,'search') as search, patch.object(svc.metadata,'candidate') as candidate:
            result=svc.batch_metadata({'albumId':'album','scope':'album'})
            self.assertEqual(set(result['missingProviders']),{'apple','mora','qobuz'})
            self.assertFalse(result['results']);search.assert_not_called();candidate.assert_not_called()
        save_meta(self.lib,'album',{}, {},identifier_changes=normalize_links({'apple':'123','qobuz':'q1'}, registry_for()))
        with patch.object(svc.metadata,'search') as search, patch.object(svc.metadata.adapter('apple').client,'catalog',return_value=ja), patch.object(svc.metadata.adapter('qobuz'),'candidate',side_effect=ValueError('offline')), patch('backend.extensions.catalog.mora.metadata') as mora_fetch:
            result=svc.batch_metadata({'albumId':'album','scope':'album'})
            self.assertNotIn('missingProviders',result)
            self.assertEqual(set(result['results']),{'release_date','copyright','genre','release_type'})
            self.assertEqual(set(result['missing']),{'description','record_label'})
            self.assertIn('offline',result['missing']['description'])
            track=svc.batch_metadata({'albumId':'album','scope':'track'})
            self.assertEqual(set(track['results']),{'credits','track_genre','isrc','track_release_date'})
            self.assertEqual(set(track['missing']),{'composer','lyricist','arranger','producer','track_copyright'})
            self.assertIn('未关联',track['missing']['track_copyright'])
            search.assert_not_called();mora_fetch.assert_not_called()
            # Missing Qobuz must not block Apple, including the configured Description fallback.
            result=svc.batch_metadata({'albumId':'album','scope':'album','pendingLinks':{'qobuz':None}})
            self.assertNotIn('missingProviders',result)
            self.assertEqual(result['results']['description']['meta']['description'],'Apple intro')
            self.assertEqual(set(result['missing']),{'record_label'})
            search.assert_not_called();mora_fetch.assert_not_called()
        with patch.object(svc.metadata,'candidate',side_effect=ValueError('offline')) as candidate:
            result=svc.batch_metadata({'albumId':'album','scope':'track','pendingLinks':{'apple':None,'mora':'https://mora.jp/package/123/CAT/'}})
            self.assertNotIn('missingProviders',result)
            self.assertEqual({c.args[0]['provider'] for c in candidate.call_args_list},{'mora'})
            self.assertIn('未关联',result['missing']['track_genre'])
            result=svc.batch_metadata({'albumId':'album','scope':'track','pendingLinks':{'apple':None}})
            self.assertEqual(set(result['missingProviders']),{'apple','mora'})

    def test_track_batch_requires_only_track_providers_and_never_fetches_album_fields(self):
        svc=manager_for(self.lib)
        url='https://mora.jp/package/123/CAT/'
        with patch.object(svc.metadata,'candidate') as candidate:
            result=svc.batch_metadata({'albumId':'album','scope':'track'})
            self.assertEqual(set(result['missingProviders']),{'apple','mora'})
            candidate.assert_not_called()
        save_meta(self.lib,'album',{'copyright':'Keep'},{'copyright':'apple'},identifier_changes=normalize_links({'apple':'123','mora':url}, registry_for()))
        with patch.object(svc.metadata,'candidate',side_effect=lambda params,local,**kwargs: {'url':params['url'],'meta':{},'raw':'{}'}) as candidate, \
             patch.object(svc,'_fetch',side_effect=lambda params,local,data,**kwargs: {'url':data['url'],'trackCredits':[]}) as fetch, \
             patch.object(svc.metadata,'search') as search:
            result=svc.batch_metadata({'albumId':'album','scope':'track'})
            self.assertEqual(set(result['results']),{'composer','lyricist','arranger','producer','credits','track_genre','track_copyright','isrc','track_release_date'})
            self.assertEqual(result['missing'],{})
            self.assertEqual([c.args[0]['provider'] for c in candidate.call_args_list],['apple','mora'])
            self.assertEqual({c.args[0]['field'] for c in fetch.call_args_list},{'composer','lyricist','arranger','producer','credits','track_genre','track_copyright','isrc','track_release_date'})
            search.assert_not_called()
            candidate.reset_mock();fetch.reset_mock()
            result=svc.batch_metadata({'albumId':'album','scope':'track','pendingLinks':{'apple':None}})
            self.assertNotIn('missingProviders',result)
            self.assertEqual(set(result['results']),{'composer','lyricist','arranger','producer','track_copyright'})
            self.assertIn('未关联',result['missing']['track_genre'])
            self.assertEqual([c.args[0]['provider'] for c in candidate.call_args_list],['mora'])
            search.assert_not_called()
        with patch.object(svc.metadata,'candidate',side_effect=ValueError('offline')) as candidate:
            result=svc.batch_metadata({'albumId':'album','scope':'album'})
            self.assertNotIn('missingProviders',result)
            self.assertEqual({c.args[0]['provider'] for c in candidate.call_args_list},{'apple','mora'})
            self.assertEqual(set(result['missing']),{'description','release_date','copyright','genre','record_label','release_type'})
            with self.assertRaises(ValueError):svc.batch_metadata({'albumId':'album','scope':'invalid'})
        from backend.metadata.repository import get_meta
        with self.lib.database.connect() as c:
            self.assertEqual(get_meta(c,'album')['meta'],{'copyright':'Keep'})
            self.assertEqual(set(links_for(c,'album', registry_for())),{'apple','mora'})

    def test_multidisc_mora_and_apple_bonus_track_matching(self):
        # The reported local release has two discs, 16 + 10 songs; Apple release has 27.
        # Titles come from the report, durations and remote ordering are synthetic.
        discs=[['kanazawan','film A moment ( film edition )','haze','contrast','unravel','Fantastic Magic','Secret Sensation','Signal','Wonder Palette','katharsis','memento','P.S. RED I','蝶の飛ぶ水槽','yesworld','will-ill','daylily'],
               ['white silence ( film edition )','Shinkiro','Shandy','moving on','melt','copy light','彩脳 - Sui Side -','unravel ( n-buna from ヨルシカ Remix )','Future Tone Bender','Super bloom']]
        rows=[local(f'{disc}-{num}',title,num,disc=disc,duration=100+num,album='multi') for disc,titles in enumerate(discs,1) for num,title in enumerate(titles,1)]
        for row in rows:row['source']='Qobuz'
        tracks=[dict(musicId=str(i),title=row['title'],trackNo=i+1,duration=row['duration'],composer='Composer',lyrics='Writer') for i,row in enumerate(rows)]
        def mora_result(items):return {'raw':'moraCallback('+json.dumps({'trackList':items})+');','catalogs':['CAT']}
        for field in ('composer','lyricist'):
            self.assertTrue(all(r['matched'] for r in match('mora',mora_result(tracks),rows,field=field)))
        # Repeated disc-local numbering also works without guessing disc from order.
        for t,row in zip(tracks,rows):t['trackNo']=row['track']
        self.assertTrue(all(r['matched'] for r in match('mora',mora_result(list(reversed(tracks))),rows)))
        # Ambiguous title/duration, conflicting ISRC and duration mismatch are rejected.
        duplicate=tracks+[dict(tracks[0],musicId='dup')]
        self.assertFalse(match('mora',mora_result(duplicate),rows)[0]['matched'])
        wrong=[dict(tracks[0],duration=500),*tracks[1:]]
        self.assertFalse(match('mora',mora_result(wrong),rows)[0]['matched'])
        duplicate_local=[*rows,dict(rows[0],id='dup',disc=2)]
        self.assertFalse(match('mora',mora_result(tracks),duplicate_local)[0]['matched'])
        songs=[]
        for i,row in enumerate(rows):
            song=apple_song(str(i),row['title'],row['track']);song['attributes'].update(discNumber=row['disc'],durationInMillis=row['duration']*1000)
            if row['disc']==2 and row['track']>=5:song['attributes']['trackNumber']+=1
            songs.append(song)
        bonus=apple_song('bonus','Bonus',5);bonus['attributes']['discNumber']=2;songs.append(bonus)
        result={'raw':json.dumps(apple_response(songs)),'catalogs':['123']}
        genres={s['id']:['Rock','Music'] for s in songs}
        matched=match('apple',result,rows,field='genre',localized_genres=genres)
        self.assertEqual(len(matched),26);self.assertTrue(all(r['genre']==['Rock','Music'] for r in matched))
        # No positional fallback to a different title or an incompatible duration.
        songs[20]['attributes']['durationInMillis']=999000
        result['raw']=json.dumps(apple_response(songs))
        self.assertFalse(match('apple',result,rows,field='genre',localized_genres=genres)[20]['matched'])

    def test_batch_reports_each_unmatched_track_even_if_all_fail(self):
        svc=manager_for(self.lib)
        url='https://mora.jp/package/123/CAT/'
        save_meta(self.lib,'album',{}, {},identifier_changes=normalize_links({'mora':url,'apple':'123','qobuz':'q1'}, registry_for()))
        mora_data={'title':'Album','artistName':'Artist','packageId':'CAT','trackList':[dict(musicId='x',title='Wrong',trackNo=1,duration=180,composer='X',lyrics='Y')]}
        ja=apple_response([apple_song('1','A',1),apple_song('2','B',2)])
        with patch('backend.extensions.catalog.mora.metadata',return_value=(mora_data,'moraCallback('+json.dumps(mora_data)+');')), patch.object(svc.metadata.adapter('apple').client,'catalog',return_value=ja), patch.object(svc.metadata.adapter('qobuz'),'candidate',return_value={'url':'q1','meta':{}}):
            result=svc.batch_metadata({'albumId':'album','scope':'track'})
            for field in ('track_copyright',):
                self.assertEqual(len(result['results'][field]['trackCredits']),2)
                self.assertTrue(all(not r['matched'] for r in result['results'][field]['trackCredits']))
                self.assertNotIn(field,result['missing'])

    def test_egomaniac_feedback_actual_provider_fields(self):
        # Relevant fields from the two user-supplied responses, all 27 tracks.
        # Local title/position from the reported 26 tracks; local durations are
        # simulated using mora seconds, not read from the user's audio files.
        mora_fields = [
            (1, 'kanazawan', 169, 'TK', None, 'PX0030527203'),
            (2, 'film A moment ( film edition )', 466, 'TK', 'TK', 'PX0030527206'),
            (3, 'haze', 246, 'TK', 'TK', 'PX0030527208'),
            (4, 'contrast', 302, 'TK', 'TK', 'PX0030527210'),
            (5, 'unravel', 243, 'TK', 'TK', 'PX0030527212'),
            (6, 'Fantastic Magic', 250, 'TK', 'TK', 'PX0030527214'),
            (7, 'Secret Sensation', 298, 'TK', 'TK', 'PX0030527216'),
            (8, 'Signal', 325, 'TK', 'TK', 'PX0030527218'),
            (9, 'Wonder Palette', 305, 'TK', 'TK', 'PX0030527220'),
            (10, 'katharsis', 266, 'TK', 'TK', 'PX0030527222'),
            (11, 'memento', 396, 'TK', 'TK', 'PX0030527224'),
            (12, 'P.S. RED I', 261, 'TK', 'TK', 'PX0030527226'),
            (13, '蝶の飛ぶ水槽', 365, 'TK', 'TK', 'PX0030527228'),
            (14, 'yesworld', 291, 'TK', 'TK', 'PX0030527230'),
            (15, 'will-ill', 310, 'TK', 'TK', 'PX0030527232'),
            (16, 'daylily', 158, 'TK', 'TK', 'PX0030527234'),
            (17, 'white silence ( film edition )', 437, 'TK', 'TK', 'PX0030527236'),
            (18, 'Shinkiro', 304, 'TK', 'TK', 'PX0030527238'),
            (19, 'Shandy', 275, 'TK', 'TK', 'PX0030527240'),
            (20, 'moving on', 280, 'TK', 'TK', 'PX0030527242'),
            (21, 'melt', 286, 'TK', 'TK', 'PX0030527244'),
            (22, 'copy light', 305, 'TK', 'TK', 'PX0030527246'),
            (23, '彩脳 - Sui Side -', 278, 'TK', '石田スイ', 'PX0030527248'),
            (24, 'unravel ( n-buna from ヨルシカ Remix )', 236, 'TK', 'TK', 'PX0030527250'),
            (25, 'Future Tone Bender', 232, 'TK', 'TK', 'PX0030527252'),
            (26, 'Super bloom', 253, 'TK', 'TK', 'PX0030527254'),
            (27, '掌の世界', 254, 'TK', 'TK', 'PX0030527256'),
        ]
        apple_fields = [
            ('1588285498', 1, 1, 'kanazawan', 169040, 'JPU902102647'),
            ('1588285599', 1, 2, 'film A moment ( film edition )', 466240, 'JPU902102648'),
            ('1588285600', 1, 3, 'haze', 246453, 'JPU902102649'),
            ('1588285601', 1, 4, 'contrast', 302440, 'JPU902102650'),
            ('1588285604', 1, 5, 'unravel', 243600, 'JPU902102651'),
            ('1588285616', 1, 6, 'Fantastic Magic', 250320, 'JPU902102652'),
            ('1588285617', 1, 7, 'Secret Sensation', 298267, 'JPU902102653'),
            ('1588285619', 1, 8, 'Signal', 325219, 'JPU902102654'),
            ('1588285620', 1, 9, 'Wonder Palette', 305325, 'JPU902102655'),
            ('1588285621', 1, 10, 'katharsis', 266173, 'JPU902102656'),
            ('1588285622', 1, 11, 'memento', 396053, 'JPU902102657'),
            ('1588285624', 1, 12, 'P.S. RED I', 261867, 'JPU902102658'),
            ('1588285647', 1, 13, '蝶の飛ぶ水槽', 365560, 'JPU902102659'),
            ('1588285648', 1, 14, 'yesworld', 291560, 'JPU902102660'),
            ('1588285650', 1, 15, 'will-ill', 310453, 'JPU902102661'),
            ('1588285651', 1, 16, 'daylily', 158309, 'JPU902102662'),
            ('1588285652', 2, 1, 'white silence ( film edition )', 437173, 'JPU902102663'),
            ('1588285655', 2, 2, 'Shinkiro', 304667, 'JPU902102664'),
            ('1588285776', 2, 3, 'Shandy', 275427, 'JPU902102665'),
            ('1588285779', 2, 4, 'moving on', 280040, 'JPU902102666'),
            ('1588285780', 2, 5, 'melt (with suis)', 286093, 'JPU902102667'),
            ('1588285781', 2, 6, 'copy light', 305067, 'JPU902102668'),
            ('1588285783', 2, 7, '彩脳 - Sui Side -', 278013, 'JPU902102669'),
            ('1588285784', 2, 8, 'unravel ( n-buna from ヨルシカ Remix )', 236960, 'JPU902102670'),
            ('1588285785', 2, 9, 'Future Tone Bender (with milet)', 232107, 'JPU902102671'),
            ('1588285786', 2, 10, 'Super bloom (with 阿部芙蓉美)', 253053, 'JPU902102672'),
            ('1588285787', 2, 11, '掌の世界 (with 斎藤宏介 from UNISON SQUARE GARDEN)', 0, 'JPU902102673'),
        ]
        tracks = [dict(trackNo=n,title=title,duration=seconds,composer=composer,lyrics=lyrics,musicId=mid)
                  for n,title,seconds,composer,lyrics,mid in mora_fields]
        rows = [local(str(n),title,n if n<=16 else n-16,disc=1 if n<=16 else 2,duration=seconds,album='egomaniac')
                for n,title,seconds,_,_,_ in mora_fields[:26]]
        raw = 'moraCallback('+json.dumps({'trackList':tracks})+');'
        result = {'raw':raw,'catalogs':['AICL04124B00Z']}
        for field in ('composer','lyricist'):
            for local_rows in (rows,[dict(r,duration=0) for r in rows]):
                values = match('mora',result,local_rows,field=field)
                self.assertEqual(sum(r['matched'] for r in values),26)
                self.assertEqual(sum(bool(r[field]) for r in values),26 if field=='composer' else 25)
                if field=='lyricist':
                    self.assertEqual(values[0][field],[])
                    self.assertEqual(values[22][field],['石田スイ'])
        songs = [dict(id=mid,type='songs',attributes=dict(discNumber=d,trackNumber=n,name=title,durationInMillis=ms,isrc=isrc))
                 for mid,d,n,title,ms,isrc in apple_fields]
        genres = {mid:['Rock','Music'] for mid,*_ in apple_fields}
        def resolve(local_rows):
            return match('apple',{'raw':json.dumps(apple_response(songs)),'catalogs':['1588285495']},local_rows,field='genre',localized_genres=genres)
        self.assertEqual(sum(r['matched'] for r in resolve(rows)),26)
        for title in ('melt','Future Tone Bender','Super bloom'):
            self.assertEqual(next(r['genre'] for r in resolve(rows) if r['title']==title),['Rock','Music'])
        # Position/duration mismatch still prevents assignment when no trusted ID matches.
        for bad in (dict(rows[20],track=6),dict(rows[20],duration=999),dict(rows[20],duration=0)):
            self.assertFalse(resolve([bad])[0]['matched'])
        self.assertTrue(resolve([dict(rows[20],tags=json.dumps([('ISRC','WRONG')]))])[0]['matched'])
        songs[20]['attributes']['name']='melt (Remix)'
        self.assertTrue(resolve(rows)[20]['matched'])

    def test_flowering_position_duration_ignores_title_annotations(self):
        # Japanese Apple response supplied for flowering (1535615300).
        # Local positions/titles from the failure report; timings and ISRCs
        # are copied from the remote response for an isolated title test.
        actual = [
            ('1535615301', 'flower', 279680, 'JPN301200401'),
            ('1535615302', 'Abnormal trick', 241293, 'JPN301200402'),
            ('1535615303', 'haze', 238853, 'JPN301200403'),
            ('1535615304', 'phase to phrase', 209773, 'JPN301200404'),
            ('1535615305', 'white silence', 418213, 'JPN301200405'),
            ('1535615306', '12th laser', 158107, 'JPN301200406'),
            ('1535615307', 'film A moment', 431013, 'JPN301200407'),
            ('1535615308', 'daylily', 155120, 'JPN301200408'),
            ('1535615310', 'fourth', 268560, 'JPN301200409'),
            ('1535615311', 'sound_am326 (secret track)', 153720, 'JPN301200481'),
        ]
        titles = {5:'white silence (album version)', 7:'film A moment (album version)',
                  10:'sound_am326 (secret track) (Secret Track)'}
        songs, rows = [], []
        for i, (sid, title, ms, isrc) in enumerate(actual, 1):
            song = apple_song(sid, title, i, 'TK', isrc=isrc)
            song['attributes']['durationInMillis'] = ms
            songs.append(song)
            rows.append(local(str(i), titles.get(i, title), i, [('ISRC', isrc)], duration=ms/1000))
        genres = {sid:['Rock','Music'] for sid, *_ in actual}
        def resolve(local_rows):
            return match('apple', {'raw':json.dumps(apple_response(songs)), 'catalogs':['1535615300']}, local_rows,
                         field='genre', localized_genres=genres)
        self.assertEqual(sum(r['matched'] for r in resolve(rows)), 10)
        self.assertTrue(all(r['genre'] == ['Rock','Music'] for r in resolve(rows)))
        # Matching track position and duration outweigh title and cross-provider ISRC differences.
        self.assertTrue(resolve([dict(rows[4], duration=422)])[0]['matched'])
        self.assertFalse(resolve([dict(rows[4], duration=422,tags='[]')])[0]['matched'])
        self.assertTrue(resolve([dict(rows[4], tags=json.dumps([('ISRC','WRONG')]))])[0]['matched'])
        songs[4]['attributes']['name'] = 'white silence (single version)'
        self.assertTrue(resolve(rows)[4]['matched'])
        # Synthetic mora cases exercise the same common matcher, not a claim
        # about the as-yet-unavailable flowering mora product response.
        row = rows[-1]
        track = dict(musicId='10', title='sound_am326 (secret track)', trackNo=10, duration=154, composer='TK', lyrics=None)
        def mora_result(items, local_rows, field='composer'):
            return match('mora', {'raw':'moraCallback('+json.dumps({'trackList':items})+');', 'catalogs':['CAT']}, local_rows, field=field)
        for title in ('sound_am326 (secret track)', 'sound_am326', 'sound_am326 （ Secret Track ）'):
            result = mora_result([dict(track,title=title)], [row])[0]
            self.assertTrue(result['matched']); self.assertEqual(result['composer'], ['TK'])
        result = mora_result([track],[row],field='lyricist')[0]
        self.assertTrue(result['matched']); self.assertEqual(result['lyricist'],[])
        for wrong in (dict(track,duration=160),dict(track,trackNo=9)):
            self.assertFalse(mora_result([wrong],[row])[0]['matched'])
        self.assertFalse(mora_result([track,dict(track,musicId='other')],[row])[0]['matched'])

    def test_aimer_blanc_positional_match_ignores_japanese_punctuation(self):
        # Qobuz attachment: disc 1, track 3, 362 seconds, JPN101200581.
        # Apple row is synthetic; actual Apple response was not supplied.
        row=local('aimer','あなたに出会わなければ～夏雪冬花～',3,[('ISRC','JPN101200581')],duration=362)
        song=apple_song('a3','あなたに出会わなければ ~夏雪冬花~',3,isrc='SYNTHETIC')
        song['attributes']['durationInMillis']=362100
        result={'raw':json.dumps(apple_response([song])),'catalogs':['123']}
        def resolve(rows):
            return match('apple',result,rows,field='genre',localized_genres={'a3':['J-Pop']})
        self.assertEqual(resolve([row])[0]['genre'],['J-Pop'])
        for bad in (dict(row,track=4),dict(row,disc=2),dict(row,duration=366),dict(row,duration=0)):
            self.assertFalse(resolve([bad])[0]['matched'])
        self.assertTrue(all(not r['matched'] for r in resolve([row,dict(row,id='dup')])))

    def test_rye_global_and_disc_local_track_numbers(self):
        # Apple product 1862907111: names, song IDs, positions, durations
        # and ISRCs transcribed from the supplied response. Local durations
        # are simulated from those values; local numbering is the reported 1–14.
        fixture = [
            ('1862907449','「Q」&「A」',256285,'JPTE01809830'),
            ('1862907455','春に落ちて',298993,'JPTE01803660'),
            ('1862907462','さよなら、アダムとイヴ',261188,'JPTE01809840'),
            ('1862907749','なんで',219655,'JPTE01809850'),
            ('1862908016','loop loop loop',260729,'JPTE01809860'),
            ('1862908023','HOPE',268201,'JPTE01808960'),
            ('1862908030','Paddling Blue',249909,'JPTE01809870'),
            ('1862908042','ハロ/ハワユ',298048,'JPTE01809880'),
            ('1862908231','想像フォレスト',272541,'JPTE01809890'),
            ('1862908244','六兆年と一夜物語',222250,'JPTE01809900'),
            ('1862908345','小夜子',253595,'JPTE01809910'),
            ('1862908349','メリーメリー',262974,'JPTE01809920'),
            ('1862908353','クライヤ',254795,'JPTE01809930'),
            ('1862908358','ピエロ',254459,'JPTE01809940'),
        ]
        rows=[]; songs=[]
        for n,(sid,title,ms,isrc) in enumerate(fixture,1):
            disc=1 if n<=7 else 2
            row=local(f'rye-{n}',title,n,disc=disc,duration=ms/1000,album='rye')
            rows.append(dict(row,source='Qobuz'))
            song=apple_song(sid,title,(n-1)%7+1,isrc=isrc,genreNames=['J-Pop','ミュージック'])
            song['attributes'].update(discNumber=disc,durationInMillis=ms)
            songs.append(song)
        ja=apple_response(songs)
        ja['data'][0].update(id='1862907111')
        ja['data'][0]['attributes'].update(name='rye',artistName='鹿乃',url='https://music.apple.com/jp/album/rye/1862907111')
        genres={sid:['J-Pop','Music'] for sid,*_ in fixture}
        def resolve(local_rows, remote_songs=songs):
            result={'raw':json.dumps(apple_response(remote_songs)), 'catalogs':['1862907111']}
            return match('apple',result,local_rows,field='genre',localized_genres=genres)
        self.assertEqual(sum(r['matched'] for r in resolve(rows)),14)
        # Order and title spelling are irrelevant; preserve the original local coordinates.
        shuffled=resolve(list(reversed(rows)),list(reversed(songs)))
        self.assertEqual([(r['disc'],r['track'],r['genre']) for r in shuffled],
                         [(r['disc'],r['track'],['J-Pop','Music']) for r in reversed(rows)])
        self.assertTrue(all(r['matched'] for r in resolve([dict(r,title='Local '+r['title']) for r in rows])))
        # Opposite numbering direction also works, without a provider-specific branch.
        local_reset=[dict(r,track=(r['track']-1)%7+1) for r in rows]
        remote_global=[dict(s,attributes=dict(s['attributes'],trackNumber=n)) for n,s in enumerate(songs,1)]
        self.assertTrue(all(r['matched'] for r in resolve(local_reset,remote_global)))
        wrong=[dict(r,duration=r['duration']+4) if r['track']==8 else r for r in rows]
        self.assertFalse(resolve(wrong)[7]['matched'])
        dup=[*songs,dict(songs[7],id='duplicate')]
        self.assertFalse(resolve(rows,dup)[7]['matched'])
        # Missing positions cannot establish a continuous-number conversion.
        self.assertFalse(resolve([dict(rows[7],title='Different')])[0]['matched'])
        # mora with no discNumber and global numbering works for both local schemes.
        mora_tracks=[dict(musicId=s['id'],title=r['title'],trackNo=n,duration=round(r['duration']),composer='C',lyrics='L') for n,(r,s) in enumerate(zip(rows,songs),1)]
        mora_result={'raw':'moraCallback('+json.dumps({'trackList':mora_tracks})+');','catalogs':['CAT']}
        for local_rows in (rows,local_reset):
            for field in ('composer','lyricist'):
                self.assertTrue(all(r['matched'] for r in match('mora',mora_result,local_rows,field=field)))
        # Actual single-field and batch service paths use the same normalized positions.
        with self.lib.database.connect() as c:
            for row in rows:self.lib.indexer.index_track(c,dict(row,album='rye',artist='鹿乃',albumartist='鹿乃'))
        save_meta(self.lib,'rye',{}, {},identifier_changes=normalize_links({'apple':'1862907111'}, registry_for()))
        en=json.loads(json.dumps(ja))
        for song in en['data'][0]['relationships']['tracks']['data']:
            song['attributes']['genreNames']=['J-Pop','Music']
        svc=manager_for(self.lib);self.addCleanup(svc.close)
        with patch.object(svc.metadata.adapter('apple').client,'catalog',side_effect=lambda region,path,deadline: en if 'l=en-US' in path else ja) as fetch:
            single=svc.fetch_metadata({'albumId':'rye','provider':'apple','url':'1862907111','field':'track_genre'})
            batch=svc.batch_metadata({'albumId':'rye','scope':'track'})
            self.assertEqual(sum(r['matched'] for r in single['trackCredits']),14)
            self.assertEqual([r['genre'] for r in batch['results']['track_genre']['trackCredits']],[['J-Pop','Music']]*14)
            self.assertEqual(fetch.call_count,2)
        with self.lib.database.connect() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM track_meta').fetchone()[0],0)

    def test_field_candidates_separate_album_and_track_values_from_linked_products(self):
        from backend.extensions.catalog.identifiers import cache_key
        svc = manager_for(self.lib)
        mora_url = 'https://mora.jp/package/123/CAT/'
        save_meta(self.lib, 'album', {}, {}, identifier_changes=normalize_links(
            {'apple':'123', 'mora':mora_url}, svc.metadata.registry))
        with self.lib.database.connect() as c:
            for i in range(3, 11):
                self.lib.indexer.index_track(c, local(str(i), str(i), i))
        songs = [apple_song(str(i), title, i, genreNames=['Rock', 'Music'], releaseDate='2020-01-02')
                 for i, title in enumerate(['A', 'B', *map(str, range(3, 11))], 1)]
        apple = apple_response(songs)
        apple['data'][0]['attributes'].update(genreNames=['Jazz', 'Music'], copyright='Apple album', releaseDate='2019-03-04')
        for locale in ('ja', 'en-US'):
            svc.metadata.cache.save('apple', '123', 'jp', locale, json.dumps(apple))
        mora = dict(title='Album', artistName='Artist', packageId='CAT', master='mora album',
                    trackList=[dict(musicId='1', title='A', trackNo=1, duration=100, master='mora track')])
        svc.metadata.cache.save(*cache_key('mora', mora_url), 'moraCallback('+json.dumps(mora)+');')

        def candidates(scope, field):
            result = svc.field_candidates(dict(albumId='album', scope=scope, field=field))
            self.assertEqual((result['scope'], result['field'], result['failures']), (scope, field, {}))
            return result['candidates']

        with patch.object(svc.metadata.adapter('apple').client, 'catalog', side_effect=AssertionError('unexpected request')), \
             patch('backend.extensions.catalog.mora.metadata', side_effect=AssertionError('unexpected request')):
            self.assertEqual(candidates('album', 'copyright'), {'apple':'Apple album', 'mora':'mora album'})
            self.assertEqual(candidates('track', 'copyright'), {'mora':{'a':['mora track']}})
            self.assertEqual(candidates('album', 'release_date')['apple'], '2019-03-04')
            self.assertEqual(candidates('track', 'release_date')['apple']['b'], ['2020-01-02'])
            self.assertEqual(candidates('album', 'genre')['apple'], ['Jazz', 'Music'])
            genres = candidates('track', 'genre')['apple']
            self.assertEqual(len(genres), 10)
            self.assertTrue(all(value == ['Rock', 'Music'] for value in genres.values()))
            self.assertEqual(candidates('album', 'copyright'), {'apple':'Apple album', 'mora':'mora album'})

    def test_field_candidates_require_scope_and_canonical_field(self):
        svc = manager_for(self.lib)
        for params in [dict(field='genre'), dict(scope=[], field='genre'), dict(scope='album', field='isrc'),
                       dict(scope='track', field='track_genre'), dict(scope='track', field='description')]:
            with self.subTest(params=params), self.assertRaises(ValueError):
                svc.field_candidates(dict(albumId='album', **params))

    def test_fixed_sources_and_tag_recommendations_with_cached_products(self):
        from backend.library.sources import MORA_ISRC
        from backend.metadata.track import isrc_tags
        from backend.extensions.catalog.identifiers import cache_key
        from backend.metadata.repository import get_meta
        svc = manager_for(self.lib)
        mora_url = 'https://mora.jp/package/123/CAT/'
        with self.lib.database.connect() as c:
            c.execute('UPDATE tracks SET tags=? WHERE id=?', (json.dumps([[MORA_ISRC.upper(), 'JP-ABC-25-12345'], ['ISRC', 'USABC2512345']]), 'a'))
        self.assertEqual(isrc_tags({'tags':json.dumps([['ISRC','bad'],[MORA_ISRC,'bad']])}), [])
        self.assertEqual(isrc_tags({'tags':json.dumps([['isrc','usxyz2412345']])}), ['USXYZ2412345'])
        ja = apple_response([apple_song('1','A',1,isrc='JPZZZ2512345'),apple_song('2','B',2,isrc='USXYZ2412345')])
        ja['data'][0]['attributes'].update(name='Remote - EP', isCompilation=False, copyright='Apple album rights', recordLabel='Apple label')
        en = json.loads(json.dumps(ja))
        for song in en['data'][0]['relationships']['tracks']['data']:
            song['attributes']['genreNames']=['Rock']
        en['data'][0]['attributes']['genreNames']=['Rock']
        mora_data={'title':'Album','artistName':'Artist','packageId':'CAT','labelcompanyname':'mora label','master':'mora album rights','trackList':[
            {'musicId':'1','title':'A','trackNo':1,'duration':100,'master':'℗ A & B / C'},
            {'musicId':'2','title':'B','trackNo':2,'duration':100}]}
        svc.metadata.cache.save(*('apple','123','jp','ja'),json.dumps(ja))
        svc.metadata.cache.save('apple','123','jp','en-US',json.dumps(en))
        svc.metadata.cache.save(*cache_key('mora',mora_url),'moraCallback('+json.dumps(mora_data)+');')
        save_meta(self.lib,'album',{'copyright':'Old'}, {'copyright':'apple'}, [dict(id='a',meta={'isrc':['USABC2512345']},sources={'isrc':'custom'})],identifier_changes=normalize_links({'apple':'123','mora':mora_url,'qobuz':'q1'}, registry_for()))
        with patch.object(svc.metadata.adapter('apple').client,'catalog',side_effect=AssertionError('unexpected Apple network')), \
             patch('backend.extensions.catalog.mora.metadata',side_effect=AssertionError('unexpected mora network')), \
             patch.object(svc.metadata.adapter('qobuz'),'candidate',return_value={'url':'https://play.qobuz.com/album/q1','meta':{'copyright':'Qobuz rights','record_label':'Wrong'}}) as qobuz:
            album = svc.batch_metadata({'albumId':'album','scope':'album'})['results']
            self.assertEqual(album['copyright']['meta'],{'copyright':'Apple album rights'})
            self.assertEqual(album['record_label']['meta'],{'record_label':'mora label'})
            self.assertEqual(album['release_type']['meta'],{'release_type':'EP'})
            result = svc.batch_metadata({'albumId':'album','scope':'track'})['results']
            self.assertEqual([r['copyright'] for r in result['track_copyright']['trackCredits']],[['℗ A & B / C'],[]])
            self.assertEqual([r['isrc'] for r in result['isrc']['trackCredits']],[['JPZZZ2512345'],['USXYZ2412345']])
            self.assertEqual(result['isrc']['source'],'apple')
            qobuz.assert_called_once()  # Description only; never a fallback for new fields.
            partial = svc.batch_metadata({'albumId':'album','scope':'album','pendingLinks':{'mora':None}})
            self.assertNotIn('record_label',partial['results'])
            partial = svc.batch_metadata({'albumId':'album','scope':'track','pendingLinks':{'apple':None}})
            self.assertEqual(partial['results']['track_copyright']['source'],'mora')
            self.assertNotIn('isrc',partial['results'])
            self.assertIn('isrc',partial['missing'])
        row=album_tracks(self.lib,'album')[0]
        self.assertEqual(row['saved_track_meta']['meta']['isrc'],['USABC2512345'])
        self.assertNotIn('tag_meta',row)
        self.assertEqual(row['track_meta']['meta']['isrc'],['USABC2512345'])
        self.assertEqual(row['track_meta']['sources']['isrc'],'custom')
        with self.lib.database.connect() as c:
            self.assertEqual(get_meta(c,'album')['meta'],{'copyright':'Old'})
            self.assertEqual(saved(c,'b')['meta'],{})
        save_meta(self.lib,'album',{'copyright':'Apple album rights','record_label':'mora label','release_type':'EP'}, {}, [dict(id='b',meta={'copyright':['℗ A & B / C'],'isrc':['US-XYZ-24-12345']},sources={'copyright':'mora','isrc':'apple'})])
        credits=self.lib.tracks.track('b',True)['credits']
        self.assertEqual(credits['record_label'],['mora label'])
        self.assertEqual(credits['copyright'],['℗ A & B / C'])
        self.assertEqual(self.lib.tracks.track('b')['track_meta']['meta']['isrc'],['USXYZ2412345'])
        for field, values in [('isrc',['wrong']),('isrc',['USXYZ2412345','JPABC2512345']),('copyright',['one','two'])]:
            with self.assertRaises(ValueError):
                save_meta(self.lib,'album',{}, {}, [dict(id='b',meta={field:values},sources={field:'custom'})])
