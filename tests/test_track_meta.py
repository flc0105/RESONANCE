import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.album_meta import save_meta
from backend.library import Library
from backend.track_meta import album_tracks, composer_values, split_composer, saved, transfer, tag_composer
from backend.extensions.organizer.service import AlbumOrganizer
from backend.extensions.organizer.track_credits import match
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
        self.assertEqual(split_composer('鎖那 & samayuzame, A&B、A;Ｂ'),['鎖那','samayuzame','A','B','Ｂ'])
        self.assertEqual(split_composer('Earth, Wind & Fire & A',['Earth, Wind & Fire']),['Earth, Wind & Fire','A'])
        self.assertEqual(composer_values([' e\u0301 ','É','B','b']),['e\u0301','B'])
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
        svc=AlbumOrganizer(self.lib);self.addCleanup(svc.close)
        url='https://music.apple.com/jp/album/a/123'
        with patch.object(svc.metadata.apple.client,'catalog',return_value=data) as fetch:
            svc.fetch_metadata({'albumId':'album','provider':'apple','url':url,'field':'description'})
            result=svc.fetch_metadata({'albumId':'album','provider':'apple','url':url,'field':'composer'})
            self.assertEqual(fetch.call_count,1)
        self.assertEqual([r['composer'] for r in result['trackCredits']],[['First'],['鎖那','samayuzame']])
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
        svc = AlbumOrganizer(self.lib); self.addCleanup(svc.close)
        params = {'albumId':'mora-example','provider':'mora','url':'https://mora.jp/package/00000175/TCJPR0000393903/','field':'composer'}
        with patch('backend.extensions.organizer.mora.metadata', return_value=(data,raw)) as fetch:
            for _ in range(2):
                result = svc.fetch_metadata(params)
                self.assertEqual([r['composer'] for r in result['trackCredits']], expected)
                self.assertEqual(result['raw'], raw)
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
                    self.assertEqual(result['composer'],split_composer(qobuz_tag_values(album,track)['COMPOSER']))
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
        svc=AlbumOrganizer(self.lib);self.addCleanup(svc.close)
        for origin in ('cache','history'):
            with self.subTest(origin=origin), patch.object(svc.metadata.qobuz.cache,'load',return_value=(data,raw,{},origin)), patch('backend.extensions.organizer.qobuz.Client') as client:
                result=svc.fetch_metadata({'albumId':'album','provider':'qobuz','url':aid,'field':'composer'})
                self.assertEqual([r['composer'] for r in result['trackCredits']],[['澤野弘之'],[]])
                self.assertEqual(result['raw'].encode('utf-8'),raw)
                self.assertEqual(result['cacheOrigin'],origin)
                client.assert_not_called()

    def test_unique_isrc_and_version(self):
        row=local('a','A',4,[('ISRC','JP123')]); remote=apple_response([apple_song('1','A',2,'X',isrc='JP123')])
        self.assertTrue(match('apple',{'raw':json.dumps(remote),'catalogs':['123']},[row])[0]['matched'])
        row['duration']=120
        self.assertFalse(match('apple',{'raw':json.dumps(remote),'catalogs':['123']},[row])[0]['matched'])
