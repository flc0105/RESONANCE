import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.album_meta import save_meta
from backend.library import Library
from backend.track_meta import album_tracks, credit_values, split_credit_names, saved, transfer, tag_composer
from backend.extensions.metadata_manager.service import MetadataManager
from backend.extensions.catalog.track_credits import match
from backend.extensions.qobuz.tagging import values as qobuz_tag_values
from backend.sources import MORA_TRACK, MORA_PRODUCT


def change(tid, values, source='apple'):
    return {'id':tid,'meta':{'composer':values},'sources':{'composer':source}}


def local(tid, title, track, tags=(), disc=1, duration=100, album='album'):
    return dict(id=tid,root='root',rel=tid+'.flac',album_id=album,artist='Artist',albumartist='Artist',album='Album',title=title,disc=disc,track=track,duration=duration,source='mora',available=1,tags=json.dumps(tags),search=title)


def apple_song(tid, title, track, composer=None, **kw):
    return {'id':tid,'type':'songs','attributes':dict(name=title,discNumber=1,trackNumber=track,composerName=composer,durationInMillis=100000,**kw)}


def apple_response(songs):
    return {'data':[{'id':'123','type':'albums','attributes':{'name':'Album','artistName':'Artist','url':'https://music.apple.com/jp/album/a/123','trackCount':len(songs)},'relationships':{'tracks':{'data':songs}}}]}


class TrackMetaTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        base=Path(temp.name);self.lib=Library(base/'data',base/'config.json')
        self.rows=[local('a','A',1,[('COMPOSER','Local'),('COMPOSER','Earth, Wind & Fire')]),local('b','B',2),local('c','C',1,album='other')]
        with self.lib.db() as c:
            for row in self.rows:self.lib.index_track(c,row)

    def test_tag_names_and_separators(self):
        self.assertEqual(split_credit_names('鎖那 & samayuzame, A&B、A;Ｂ'),['鎖那','samayuzame','A','B','Ｂ'])
        self.assertEqual(split_credit_names('Earth, Wind & Fire & A',['Earth, Wind & Fire']),['Earth, Wind & Fire','A'])
        self.assertEqual(credit_values([' e\u0301 ','É','B','b']),['e\u0301','B'])
        self.assertEqual(tag_composer([('©wrt','A,B')]),['A','B'])
        self.assertEqual(tag_composer([('TCOM','A & B')]),['A','B'])
        self.assertEqual(tag_composer([('COMPOSER','X'*300)]),[])

    def test_shared_overlay_atomic_save_and_reset(self):
        self.assertEqual(album_tracks(self.lib,'album')[0]['track_meta']['meta']['composer'],['Local','Earth, Wind & Fire'])
        with self.lib.db() as c:self.assertEqual(c.execute('SELECT count(*) FROM track_meta').fetchone()[0],0)
        save_meta(self.lib,'album',{'genre':['Rock'],'copyright':'© Label'},{},[change('b',['A','a','B'])])
        self.assertEqual(self.lib.track('b')['track_meta']['meta'],{'composer':['A','B']})
        playlist=self.lib.create_playlist('P')['id'];self.lib.add_items(playlist,['b'])
        self.assertEqual(self.lib.playlist(playlist)['items'][0]['track_meta'],self.lib.track('b')['track_meta'])
        with self.assertRaises(ValueError):save_meta(self.lib,'album',{'genre':['Pop']},{},[change('a',['Changed']),change('c',['Wrong'])])
        self.assertEqual(self.lib.tracks(album='album')['album_meta']['meta']['genre'],['Rock'])
        self.assertEqual(self.lib.track('a')['track_meta']['sources']['composer'],'tag')
        save_meta(self.lib,'album',{'genre':['Rock']},{},[change('a',[],'manual')])
        self.assertEqual(self.lib.track('a')['track_meta']['meta'],{'composer':[]})
        self.assertEqual(self.lib.track('a',True)['tags'],json.loads(self.rows[0]['tags']))
        save_meta(self.lib,'album',{'genre':['Rock']},{},[{'id':'a','meta':{},'sources':{}}])
        self.assertEqual(self.lib.track('a')['track_meta']['sources']['composer'],'tag')
        with self.lib.db() as c:self.lib.index_track(c,self.rows[1])
        self.assertEqual(self.lib.track('b')['track_meta']['meta']['composer'],['A','B'])
        for changes in ([change('b',['A']),change('b',['B'])],[change('b','A')],[change('b',['A'],'tag')]):
            with self.assertRaises(ValueError):save_meta(self.lib,'album',{}, {},changes)

    def test_transfer_conflicts_and_cleanup(self):
        save_meta(self.lib,'album',{}, {},[change('a',['A']),change('b',['B'])])
        with self.assertRaises(ValueError):
            with self.lib.db() as c:transfer(c,'a','b')
        with self.lib.db() as c:
            self.assertEqual(saved(c,'a')['meta']['composer'],['A'])
            transfer(c,'a','b','source')
            self.assertEqual(saved(c,'a')['meta'],{})
            self.assertEqual(saved(c,'b')['meta']['composer'],['A'])
            c.execute("UPDATE tracks SET available=0 WHERE id='b'")
        self.assertEqual(self.lib.removal_preview(['b'])['personal'],1)
        self.lib.remove_unavailable(['b'],False,1)
        with self.lib.db() as c:self.assertEqual(saved(c,'b')['meta'],{})

    def test_apple_match_and_shared_cache(self):
        songs=[apple_song('2','B',2,'鎖那 & samayuzame'),apple_song('1','A',1,'First'),apple_song('3','Extra',3,'X')]
        data=apple_response(songs)
        svc=MetadataManager(self.lib);self.addCleanup(svc.close)
        url='https://music.apple.com/jp/album/a/123'
        with patch.object(svc.metadata.apple.client,'catalog',return_value=data) as fetch:
            svc.fetch_metadata({'albumId':'album','provider':'apple','url':url,'field':'description'})
            result=svc.fetch_metadata({'albumId':'album','provider':'apple','url':url,'field':'description'})
            self.assertEqual(fetch.call_count,1)
        self.assertEqual([r['composer'] for r in match('apple',result,self.rows[:2])],[['First'],['鎖那','samayuzame']])
        # Duplicate remote positions and a different title never become automatic candidates.
        bad=apple_response([apple_song('1','A',1,'X'),apple_song('2','A',1,'Y'),apple_song('3','Different',2,'Z')])
        result=match('apple',{'raw':json.dumps(bad),'catalogs':['123']},self.rows[:2])
        self.assertTrue(all(not r['matched'] for r in result))

    def test_mora_identity(self):
        row=local('m','M',8,[(MORA_PRODUCT,'CAT'),(MORA_TRACK,'m1')])
        raw='moraCallback('+json.dumps({'trackList':[{'musicId':'m1','title':'M','composer':'A,B'}]})+');'
        self.assertEqual(match('mora',{'raw':raw,'catalogs':['CAT']},[row])[0]['composer'],['A','B'])
        self.assertFalse(match('mora',{'raw':raw,'catalogs':['WRONG']},[row])[0]['matched'])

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
        with self.lib.db() as c:
            for row in rows: self.lib.index_track(c,row)
        svc = MetadataManager(self.lib); self.addCleanup(svc.close)
        params = {'albumId':'mora-example','provider':'mora','url':'https://mora.jp/package/00000175/TCJPR0000393903/','field':'composer'}
        with patch('backend.extensions.catalog.mora.metadata', return_value=(data,raw)) as fetch:
            for _ in range(2):
                result = svc.fetch_metadata(params)
                self.assertEqual([r['composer'] for r in result['trackCredits']], expected)
                self.assertEqual(result['raw'], raw)
            lyricist = svc.fetch_metadata(dict(params, field='lyricist'))
            self.assertEqual([r['lyricist'] for r in lyricist['trackCredits']], [['鎖那','mikito'],['鎖那'],['鎖那'],['鎖那']])
            self.assertEqual(fetch.call_count,1)

    def test_mora_missing_disc_matching_boundaries(self):
        row = local('m','M',1,duration=100)
        track = dict(musicId='m1',title='M',trackNo=1,duration=100,composer='A,B',lyrics='Not Composer')
        def resolve(tracks, rows=(row,)):
            raw = 'moraCallback('+json.dumps({'trackList':tracks})+');'
            return match('mora',{'raw':raw,'catalogs':['CAT']},rows)
        self.assertEqual(resolve([track])[0]['composer'],['A','B'])
        self.assertTrue(resolve([dict(track,duration=103)])[0]['matched'])
        for remote in (dict(track,duration=104),dict(track,title='Different'),dict(track,trackNo=2),dict(track,discNo=2)):
            self.assertFalse(resolve([remote])[0]['matched'])
        self.assertTrue(resolve([dict(track,discNo=1)])[0]['matched'])
        self.assertTrue(resolve([dict(track,discNo=2)],[dict(row,disc=2)])[0]['matched'])
        self.assertFalse(resolve([track,dict(track,musicId='m2')])[0]['matched'])
        self.assertTrue(all(not r['matched'] for r in resolve([track],[row,dict(row,id='other',disc=2)])))
        self.assertFalse(resolve([track,dict(track,musicId='m2',title='Other',discNo=2)])[0]['matched'])
        self.assertEqual(resolve([dict(track,composer=None)])[0]['composer'],[])
        self.assertTrue(resolve([dict(track,composer=None)])[0]['matched'])
        # A trusted ID still works on a multi-disc album, subject to duration validation.
        tagged = dict(row,disc=2,tags=json.dumps([(MORA_PRODUCT,'CAT'),(MORA_TRACK,'m1')]))
        self.assertTrue(resolve([track],[tagged])[0]['matched'])
        self.assertFalse(resolve([dict(track,duration=104)],[tagged])[0]['matched'])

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
                self.assertEqual(set(result),{'id','title','disc','track','matched','composer'})
                if expected:
                    self.assertEqual(result['composer'],split_credit_names(qobuz_tag_values(album,track)['COMPOSER']))
        # Even when role-like local tags exist, they are not Composer tags.
        self.assertEqual(tag_composer([('PERFORMERS',credits)]),[])

    def test_qobuz_composer_cached_response(self):
        aid='n41jgqoxa3swa'
        data={'id':aid,'title':'Album','artist':{'name':'Artist'},'tracks':{'items':[
            dict(id=1,title='A',track_number=1,media_number=1,duration=100,
                 composer={'name':'澤野弘之'},performers='Hiroyuki Sawano, Composer'),
            dict(id=2,title='B',track_number=2,media_number=1,duration=100,
                 performers='Another, Composer')]}}
        raw=json.dumps(data,ensure_ascii=False).encode('utf-8')
        svc=MetadataManager(self.lib);self.addCleanup(svc.close)
        for origin in ('cache','history'):
            with self.subTest(origin=origin), patch.object(svc.metadata.qobuz.cache,'load',return_value=(data,raw,{},origin)), patch('backend.extensions.catalog.qobuz.Client') as client:
                result=svc.fetch_metadata({'albumId':'album','provider':'qobuz','url':aid,'field':'description'})
                self.assertEqual([r['composer'] for r in match('qobuz',result,self.rows[:2])],[['澤野弘之'],[]])
                self.assertEqual(result['raw'].encode('utf-8'),raw)
                self.assertEqual(result['cacheOrigin'],origin)
                client.assert_not_called()

    def test_unique_isrc_and_version(self):
        row=local('a','A',4,[('ISRC','JP123')]); remote=apple_response([apple_song('1','A',2,'X',isrc='JP123')])
        self.assertTrue(match('apple',{'raw':json.dumps(remote),'catalogs':['123']},[row])[0]['matched'])
        row['duration']=120
        self.assertFalse(match('apple',{'raw':json.dumps(remote),'catalogs':['123']},[row])[0]['matched'])


    def test_lyricist_uses_mora_lyrics_and_shared_cache(self):
        data = {'title':'Album','artistName':'Artist','packageId':'CAT','materialNo':10649169,'trackList':[
            dict(musicId='a', title='A', trackNo=1, duration=100, composer='mikito', lyrics='鎖那,mikito'),
            dict(musicId='b', title='B', trackNo=2, duration=100, composer='鎖那', lyrics=None, lyricsKana='サナ')]}
        raw='moraCallback('+json.dumps(data,ensure_ascii=False)+');'
        svc=MetadataManager(self.lib);self.addCleanup(svc.close)
        params={'albumId':'album','provider':'mora','url':'https://mora.jp/package/00000175/CAT/','field':'composer'}
        with patch('backend.extensions.catalog.mora.metadata',return_value=(data,raw)) as fetch:
            composer=svc.fetch_metadata(params)
            lyricist=svc.fetch_metadata(dict(params,field='lyricist'))
            self.assertEqual(fetch.call_count,1)
        self.assertEqual([r['composer'] for r in composer['trackCredits']],[['mikito'],['鎖那']])
        self.assertEqual([r['lyricist'] for r in lyricist['trackCredits']],[['鎖那','mikito'],[]])
        self.assertTrue(all(r['matched'] for r in lyricist['trackCredits']))
        self.assertEqual(lyricist['trackField'],'lyricist')
        with self.assertRaises(ValueError):svc.fetch_metadata(dict(params,field='lyricist',provider='apple',url='123'))

    def test_apple_track_genre_is_english_independent_and_cached(self):
        ja=apple_response([apple_song('1','A',1,'TK',genreNames=['J-Pop','ミュージック']),apple_song('2','B',2,'TK',genreNames=['ロック','ミュージック'])])
        ja['data'][0]['attributes']['genreNames']=['J-Pop','ミュージック']
        # English titles and order differ; genres must follow song IDs, not position or album classification.
        en=apple_response([apple_song('2','Translated B',2,'TK',genreNames=['Rock','Music','rock']),apple_song('1','Translated A',1,'TK',genreNames=['J-Pop','Music','Anime'])])
        en['data'][0]['attributes']['genreNames']=['J-Pop','Music']
        svc=MetadataManager(self.lib);self.addCleanup(svc.close)
        params={'albumId':'album','provider':'apple','url':'123','field':'track_genre'}
        with patch.object(svc.metadata.apple.client,'catalog',side_effect=lambda region,path,deadline: en if 'l=en-US' in path else ja) as fetch:
            first=svc.fetch_metadata(params)
            second=svc.fetch_metadata(params)
            self.assertEqual(fetch.call_count,2)
            self.assertEqual(first['cacheOrigin'],'online');self.assertEqual(second['cacheOrigin'],'cache')
            self.assertEqual(second['meta']['genre'],['J-Pop','ミュージック'])
            self.assertEqual([r['genre'] for r in second['trackCredits']],[['J-Pop','Music','Anime'],['Rock','Music']])
            self.assertTrue(all(r['matched'] for r in second['trackCredits']))
            # Album genre can reuse the same full English response.
            album=svc.fetch_metadata(dict(params,field='genre'))
            self.assertEqual(fetch.call_count,2);self.assertEqual(album['meta']['genre'],['J-Pop','Music'])
        with self.assertRaises(ValueError):svc.fetch_metadata(dict(params,provider='mora'))
        missing=match('apple',first,self.rows[:2],field='genre',localized_genres={'1':['J-Pop']})
        self.assertEqual([r['genre'] for r in missing],[['J-Pop'],[]])
        # English album-only cache must not be mistaken for song-level data.
        svc.metadata.cache.save('apple','123','jp','en-US',json.dumps({'data':[{'id':'123','type':'albums','attributes':{'genreNames':['J-Pop']}}]}))
        with patch.object(svc.metadata.apple.client,'catalog',return_value=en) as fetch:
            self.assertEqual(svc.fetch_metadata(params)['trackCredits'][1]['genre'],['Rock','Music'])
            self.assertEqual(fetch.call_count,1)
        with patch.object(svc.metadata.apple.client,'catalog',side_effect=ValueError('offline')):
            svc.metadata.cache.save('apple','123','jp','en-US',json.dumps({'data':[]}))
            with self.assertRaisesRegex(ValueError,'英文曲目分类获取失败'):svc.fetch_metadata(params)

    def test_multi_field_overlay_tags_and_merge(self):
        a={'id':'a','meta':{'lyricist':['A; B','C & D'],'genre':['Rock','rock']},'sources':{'lyricist':'manual','genre':'apple'}}
        b={'id':'b','meta':{'composer':['B'],'lyricist':['Other']},'sources':{'composer':'mora','lyricist':'mora'}}
        save_meta(self.lib,'album',{'genre':['J-Pop']},{'genre':'manual'},[a,b])
        effective=self.lib.track('a')['track_meta']
        self.assertEqual(effective['meta'],{'composer':['Local','Earth, Wind & Fire'],'lyricist':['A; B','C & D'],'genre':['Rock']})
        self.assertEqual(effective['sources']['composer'],'tag')
        for bad in ({'id':'a','meta':{'lyricist':['A']},'sources':{'lyricist':''}},{'id':'a','meta':{'genre':['Rock']},'sources':{'genre':'tag'}},{'id':'a','meta':{'lyrics':['X']},'sources':{'lyrics':'mora'}}):
            with self.assertRaises(ValueError):save_meta(self.lib,'album',{}, {},[bad])
        with self.lib.db() as c:
            from backend.track_meta import metadata_conflicts
            self.assertEqual(metadata_conflicts(saved(c,'a'),saved(c,'b')),['lyricist'])
            with self.assertRaises(ValueError):transfer(c,'a','b')
            transfer(c,'a','b','source')
            self.assertEqual(saved(c,'b')['meta'],{'composer':['B'],'genre':['Rock'],'lyricist':['A; B','C & D']})
            self.assertEqual(saved(c,'a')['meta'],{})
        self.assertEqual(self.lib.tracks(album='album')['album_meta']['meta']['genre'],['J-Pop'])

    def test_one_click_reuses_provider_data_and_never_saves(self):
        svc=MetadataManager(self.lib)
        url='https://mora.jp/package/00000175/CAT/'
        mora_data={'title':'Album','artistName':'Artist','packageId':'CAT','trackList':[
            dict(musicId='a',title='A',trackNo=1,duration=100,composer='New A',lyrics='Writer'),
            dict(musicId='b',title='B',trackNo=2,duration=100,composer='New B')]}
        ja=apple_response([apple_song('1','A',1),apple_song('2','B',2)])
        ja['data'][0]['attributes'].update(releaseDate='2020-01-01',copyright='℗ Label',editorialNotes={'standard':'Apple intro'})
        en=apple_response([apple_song('1','Translated A',1,genreNames=['J-Pop','Music','Anime']),apple_song('2','Translated B',2,genreNames=['Rock','Music'])])
        en['data'][0]['attributes']['genreNames']=['J-Pop','Music']
        save_meta(self.lib,'album',{'copyright':'Old'},{'copyright':'qobuz'},[change('a',['Old'])],links={'apple':'123','qobuz':'oldq'})
        pending={'mora':url}
        with patch('backend.extensions.catalog.mora.metadata',return_value=(mora_data,'moraCallback('+json.dumps(mora_data)+');')) as mora_fetch, \
             patch.object(svc.metadata.apple.client,'catalog',side_effect=lambda region,path,deadline:en if 'l=en-US' in path else ja) as apple_fetch, \
             patch.object(svc.metadata.qobuz,'candidate',return_value={'url':'https://play.qobuz.com/album/oldq','meta':{}}) as qobuz_fetch:
            result=svc.batch_metadata({'albumId':'album','pendingLinks':pending})
            self.assertEqual(set(result['results']),{'description','release_date','copyright','genre','composer','lyricist','track_genre'})
            self.assertEqual(result['missing'],{})
            self.assertEqual(result['results']['description']['source'],'apple')
            self.assertEqual([r['lyricist'] for r in result['results']['lyricist']['trackCredits']],[['Writer'],[]])
            self.assertEqual(result['results']['track_genre']['trackCredits'][1]['genre'],['Rock','Music'])
            mora_fetch.assert_called_once();qobuz_fetch.assert_called_once();self.assertEqual(apple_fetch.call_count,2)
        from backend.album_meta import get_meta, links_for
        with self.lib.db() as c:
            self.assertEqual(get_meta(c,'album')['meta'],{'copyright':'Old'})
            self.assertEqual(saved(c,'a')['meta']['composer'],['Old'])
            self.assertNotIn('mora',links_for(c,'album'))

    def test_one_click_requires_associations_and_provider_failure_is_isolated(self):
        svc=MetadataManager(self.lib)
        ja=apple_response([apple_song('1','A',1),apple_song('2','B',2)])
        ja['data'][0]['attributes'].update(releaseDate='2020-01-01',copyright='℗ Label',genreNames=['Rock'])
        for song in ja['data'][0]['relationships']['tracks']['data']:
            song['attributes']['genreNames']=['Rock']
        with patch.object(svc.metadata,'search') as search, patch.object(svc.metadata,'candidate') as candidate:
            result=svc.batch_metadata({'albumId':'album'})
            self.assertEqual(set(result['missingProviders']),{'apple','mora','qobuz'})
            self.assertFalse(result['results']);search.assert_not_called();candidate.assert_not_called()
        save_meta(self.lib,'album',{}, {},links={'apple':'123','qobuz':'q1'})
        with patch.object(svc.metadata,'search') as search, patch.object(svc.metadata.apple.client,'catalog',return_value=ja), patch.object(svc.metadata.qobuz,'candidate',side_effect=ValueError('offline')), patch('backend.extensions.catalog.mora.metadata') as mora_fetch:
            result=svc.batch_metadata({'albumId':'album'})
            self.assertEqual(result['missingProviders'],['mora'])
            result=svc.batch_metadata({'albumId':'album','linkedOnly':True})
            self.assertEqual(set(result['results']),{'release_date','copyright','genre','track_genre'})
            self.assertEqual(set(result['missing']),{'description','composer','lyricist'})
            self.assertIn('offline',result['missing']['description']);self.assertIn('未关联',result['missing']['composer'])
            search.assert_not_called();mora_fetch.assert_not_called()
        with patch.object(svc.metadata,'candidate') as candidate:
            result=svc.batch_metadata({'albumId':'album','pendingLinks':{'apple':None,'mora':'https://mora.jp/package/123/CAT/'}})
            self.assertEqual(result['missingProviders'],['apple']);candidate.assert_not_called()

    def test_multidisc_mora_and_apple_bonus_track_matching(self):
        # The reported local release has two discs, 16 + 10 songs; Apple audit has 27.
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
        svc=MetadataManager(self.lib)
        url='https://mora.jp/package/123/CAT/'
        save_meta(self.lib,'album',{}, {},links={'mora':url,'apple':'123','qobuz':'q1'})
        mora_data={'title':'Album','artistName':'Artist','packageId':'CAT','trackList':[dict(musicId='x',title='Wrong',trackNo=1,duration=100,composer='X',lyrics='Y')]}
        ja=apple_response([apple_song('1','A',1),apple_song('2','B',2)])
        with patch('backend.extensions.catalog.mora.metadata',return_value=(mora_data,'moraCallback('+json.dumps(mora_data)+');')), patch.object(svc.metadata.apple.client,'catalog',return_value=ja), patch.object(svc.metadata.qobuz,'candidate',return_value={'url':'q1','meta':{}}):
            result=svc.batch_metadata({'albumId':'album'})
            for field in ('composer','lyricist'):
                self.assertEqual(len(result['results'][field]['trackCredits']),2)
                self.assertTrue(all(not r['matched'] for r in result['results'][field]['trackCredits']))
                self.assertNotIn(field,result['missing'])
