"""Apple/Qobuz optional product details, recording evidence and native identity."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.extensions.catalog.apple import AppleMetadata, match_title
from backend.extensions.catalog.qobuz import audio_spec
from backend.extensions.catalog.metadata import OnlineMetadata
from backend.extensions.catalog.registry import preset_registry
from backend.extensions.catalog.track_credits import product_match
from backend.library import Library
from backend.extensions.catalog.context import qobuz_tag_id
from backend.sources import MORA_ISRC
from test_qobuz_metadata import CFG, AID, URL

ISRC1 = 'JPABC2300001'
ISRC2 = 'JPABC2300002'
AURL = 'https://music.apple.com/jp/album/test/123'


def local_track(n, *, tags=None, source='mora', bits=24, rate=96000):
    return dict(id='local'+str(n), title='Song '+str(n), disc=1, track=n, duration=100,
                source=source, codec='FLAC', bits=bits, rate=rate, channels=2,
                tags=json.dumps(tags if tags is not None else [[MORA_ISRC, (ISRC1, ISRC2)[n-1]]]))


def context(*rows):
    return dict(album='Album', artist='Artist', trackRows=list(rows))


def apple():
    return {'data':[{'id':'123','type':'albums','attributes':{'name':'Album - EP','artistName':'Artist','url':AURL,
        'trackCount':2,'upc':'0123456789012','audioTraits':['lossy-stereo','lossless','hi-res-lossless','atmos','spatial']},
        'relationships':{'tracks':{'data':[{'id':str(n),'type':'songs','attributes':{'name':'Song '+str(n),
        'discNumber':1,'trackNumber':n,'durationInMillis':100000,'isrc':isrc}}
        for n,isrc in ((2,ISRC2),(1,ISRC1))]}}}]}


def qobuz():
    return dict(id=AID, title='Album', artist={'name':'Artist'}, tracks_count=2,
                upc='0012345678901', maximum_bit_depth=24, maximum_sampling_rate=96,
                tracks={'total':2,'items':[dict(id=n,title='Song '+str(n),media_number=1,track_number=n,
                     duration=100,isrc=isrc,maximum_bit_depth=24,maximum_sampling_rate=rate,maximum_channel_count=2)
                    for n,isrc,rate in ((2,ISRC2,48),(1,ISRC1,96))]})


def apple_result(data):
    return AppleMetadata.summarize('123',data,json.dumps(data))


def qobuz_result(data):
    from backend.extensions.catalog.qobuz import summary_details
    return dict(title=data['title'],artist=data['artist']['name'],tracks=len(data['tracks']['items']),
                catalogs=[AID],raw=json.dumps(data),**summary_details(data))


class ProductDetailsTests(unittest.TestCase):
    def setUp(self):
        self.registry=preset_registry()
        self.apple_cfg=self.registry.get('apple')
        self.qobuz_cfg=self.registry.get('qobuz')

    def test_apple_traits_upc_and_first_position(self):
        d=apple();r=apple_result(d)
        self.assertEqual(r['audioQuality'],['Hi-Res Lossless','Dolby Atmos'])
        self.assertEqual(r['upc'],'0123456789012')
        self.assertEqual(r['firstIsrc'],ISRC1)  # reversed response order
        self.assertNotIn('bits',r);self.assertNotIn('rate',r)
        a=d['data'][0]['attributes'];a['audioTraits']=['lossy-stereo']
        self.assertEqual(apple_result(d)['audioQuality'],['AAC'])
        a['audioTraits']=['spatial','unknown'];a.pop('upc')
        d['data'][0]['relationships']['tracks']['data'][1]['attributes'].pop('isrc')
        r=apple_result(d)
        for key in ('audioQuality','upc','firstIsrc'): self.assertNotIn(key,r)

    def test_qobuz_summary_max_and_track_audio(self):
        d=qobuz();r=qobuz_result(d)
        self.assertEqual((r['codec'],r['bits'],r['rate'],r['upc'],r['firstIsrc']),('FLAC',24,96000,'0012345678901',ISRC1))
        self.assertEqual(audio_spec({'maximum_sampling_rate':44.1})['rate'],44100)
        self.assertEqual(audio_spec({'maximum_sampling_rate':88.2})['rate'],88200)
        self.assertEqual(audio_spec({'maximum_sampling_rate':'NaN'}),{})
        local=context(local_track(1),local_track(2,rate=48000))
        self.assertEqual(product_match(self.qobuz_cfg,r,local,audio_spec=audio_spec),'best_guess')
        self.assertIsNone(product_match(self.qobuz_cfg,r,context(local_track(1),local_track(2)),audio_spec=audio_spec))

    def test_apple_isrc_guess_rejects_conflicts_partial_and_weak_evidence(self):
        r=apple_result(apple());local=context(local_track(1),local_track(2))
        def match(l):return product_match(self.apple_cfg,r,l,title_key=match_title)
        self.assertEqual(match(local),'best_guess')
        self.assertIsNone(match(context(local_track(1),local_track(2,tags=[['ISRC','USABC2300002']]))))
        self.assertIsNone(match(context(local_track(2))))
        self.assertIsNone(match(context(local_track(1,tags=[]),local_track(2,tags=[]))))
        # First ISRC alone is not sufficient if remaining title/duration evidence conflicts.
        bad=local_track(2,tags=[]);bad['title']='Different'
        self.assertIsNone(match(context(local_track(1),bad)))
        good=local_track(2,tags=[])
        self.assertEqual(match(context(local_track(1),good)),'best_guess')
        self.assertIsNone(match(context(local_track(1),dict(local_track(2),track=1))))
        self.assertIsNone(match(context(local_track(1),dict(local_track(2),duration=110))))

    def test_native_identity_partial_and_edited_title(self):
        row=local_track(2,tags=[['ALBUMID','123'],['TRACKID','2']],source='Apple Music JP')
        row['title']='Edited'
        self.assertEqual(product_match(self.apple_cfg,apple_result(apple()),context(row),title_key=match_title),'exact')
        row=local_track(2,tags=[['ALBUMID',AID],['TRACKID','2'],['COMMENT',URL]],source='Qobuz',rate=48000)
        row['title']='Edited'
        r=qobuz_result(qobuz())
        self.assertEqual(product_match(self.qobuz_cfg,r,context(row),audio_spec=audio_spec),'exact')
        self.assertIsNone(product_match(self.qobuz_cfg,r,context(dict(row,rate=96000)),audio_spec=audio_spec))
        self.assertIsNone(product_match(self.qobuz_cfg,r,context(row,dict(row,id='duplicate')),audio_spec=audio_spec))
        bad=dict(row,tags=json.dumps([['ALBUMID','other'],['TRACKID','2'],['COMMENT',URL]]))
        self.assertIsNone(product_match(self.qobuz_cfg,r,context(bad),audio_spec=audio_spec))
        self.assertEqual(qobuz_tag_id({'comment':[URL],'albumid':[AID]}),AID)
        self.assertIsNone(qobuz_tag_id({'comment':[URL],'albumid':['other']}))
        self.assertIsNone(qobuz_tag_id({'albumid':[AID]}))

    def test_search_uses_only_returned_evidence_and_ties_unmarked(self):
        svc=OnlineMetadata();a=apple()['data'][0];local=context(local_track(1),local_track(2))
        with patch.object(svc.adapter('apple').client,'catalog',return_value={'results':{'albums':{'data':[a]}}}) as call:
            result=svc.search({'provider':'apple','keyword':'Album'},local)[0]
            self.assertEqual(result['match'],'best_guess');self.assertEqual(result['firstIsrc'],ISRC1)
            call.assert_called_once()
        b=copy.deepcopy(a);b['id']='456';b['attributes']['url']='https://music.apple.com/jp/album/456'
        with patch.object(svc.adapter('apple').client,'catalog',return_value={'results':{'albums':{'data':[a,b]}}}) as call:
            self.assertTrue(all('match' not in h for h in svc.search({'provider':'apple','keyword':'Album'},local)))
            call.assert_called_once()
        a.pop('relationships')
        with patch.object(svc.adapter('apple').client,'catalog',return_value={'results':{'albums':{'data':[a]}}}) as call:
            result=svc.search({'provider':'apple','keyword':'Album'},local)[0]
            self.assertIn('upc',result);self.assertNotIn('firstIsrc',result);self.assertEqual(result['match'],'best_guess')
            call.assert_called_once()
        with tempfile.TemporaryDirectory() as directory:
            svc=OnlineMetadata(Path(directory));adapter=svc.adapter('qobuz');adapter.connection.save_settings(CFG)
            d=qobuz();local=context(local_track(1),local_track(2,rate=48000))
            with patch('backend.extensions.catalog.qobuz.Client') as factory:
                client=factory.return_value.__enter__.return_value
                client.search.return_value=[d]
                hit=svc.search({'provider':'qobuz','keyword':'Album'},local)[0]
                self.assertEqual(hit['match'],'best_guess')
                d.pop('tracks');hit=svc.search({'provider':'qobuz','keyword':'Album'},local)[0]
                self.assertNotIn('firstIsrc',hit);self.assertEqual(hit['match'],'best_guess');self.assertEqual(hit['rate'],96000)
                client.catalog.assert_not_called();self.assertEqual(client.search.call_count,2)

    def test_summary_guesses_ties_and_known_partial_conflicts(self):
        svc=OnlineMetadata();a=apple()['data'][0];local=context(local_track(1),local_track(2))
        def search(items):
            with patch.object(svc.adapter('apple').client,'catalog',return_value={'results':{'albums':{'data':items}}}) as call:
                hits=svc.search({'provider':'apple','keyword':'Album'},local)
                call.assert_called_once()
                return hits
        partial=copy.deepcopy(a)
        partial['relationships']['tracks']['data']=partial['relationships']['tracks']['data'][:1]
        partial['relationships']['tracks']['next']='next'
        self.assertEqual(search([partial])[0]['match'],'best_guess')
        partial['relationships']['tracks']['data'][0]['attributes']['isrc']='USABC2300002'
        self.assertNotIn('match',search([partial])[0])
        # Summary-only and reference-only relations are both usable, but not exact.
        summary=copy.deepcopy(a);summary.pop('relationships')
        refs=copy.deepcopy(a);refs['relationships']['tracks']['data']=[{'id':'1','type':'songs'},{'id':'2','type':'songs'}]
        self.assertEqual(search([refs])[0]['match'],'best_guess')
        other=copy.deepcopy(summary);other['id']='456';other['attributes']['url']='https://music.apple.com/jp/album/456'
        self.assertTrue(all('match' not in h for h in search([summary,other])))
        other['attributes']['artistName']='Other'
        self.assertEqual(search([summary,other])[0]['match'],'best_guess')
        for key,value in (('name','Other'),('artistName','Other'),('trackCount',3)):
            wrong=copy.deepcopy(summary);wrong['attributes'][key]=value
            self.assertNotIn('match',search([wrong])[0])
        # A complete response with contradictory ISRC never falls back to summary.
        a['relationships']['tracks']['data'][0]['attributes']['isrc']='USABC2300002'
        self.assertNotIn('match',search([a])[0])
        # UPC is a positive tie-break only when all original tags agree.
        other=copy.deepcopy(summary);other['id']='456';other['attributes']['url']='https://music.apple.com/jp/album/456'
        summary['attributes']['upc']='0190295517267';other['attributes']['upc']='190295600341'
        for row in local['trackRows']:
            row['tags']=json.dumps([['UPC','190295517267']])
        self.assertEqual(search([summary,other])[0]['match'],'best_guess')
        self.assertNotIn('match',search([summary,other])[1])
        self.assertEqual(search([other])[0]['match'],'best_guess')  # different UPC is not a veto

    def test_cached_apple_conflicts_are_not_overridden_by_summary(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);lib=Library(root/'data',root/'config.json')
            svc=OnlineMetadata(lib.data);adapter=svc.adapter('apple')
            data=apple();summary=copy.deepcopy(data['data'][0]);summary.pop('relationships')
            local=context(local_track(1),local_track(2))
            def search():
                with patch.object(adapter.client,'catalog',return_value={'results':{'albums':{'data':[summary]}}}) as call:
                    hit=svc.search({'provider':'apple','keyword':'Album'},local)[0]
                    call.assert_called_once()
                    self.assertNotIn('firstIsrc',hit)  # do not add cache-only display fields
                    return hit
            self.assertEqual(search()['match'],'best_guess')
            svc.cache.save('apple','123','jp','ja',json.dumps(data))
            self.assertEqual(search()['match'],'best_guess')
            data['data'][0]['relationships']['tracks']['data'][0]['attributes']['isrc']='USABC2300002'
            svc.cache.save('apple','123','jp','ja',json.dumps(data))
            self.assertNotIn('match',search())
            self.assertEqual(json.loads(svc.cache.load('apple','123','jp','ja')[0]),data)

    def test_qobuz_summary_mixed_specs_partial_and_scoped_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);lib=Library(root/'data',root/'config.json')
            svc=OnlineMetadata(lib.data);adapter=svc.adapter('qobuz');adapter.connection.save_settings(CFG)
            data=qobuz();summary=copy.deepcopy(data);summary.pop('tracks')
            local=context(local_track(1),local_track(2,rate=48000))
            def search(item, ctx=local):
                with patch('backend.extensions.catalog.qobuz.Client') as factory:
                    client=factory.return_value.__enter__.return_value;client.search.return_value=[item]
                    hit=svc.search({'provider':'qobuz','keyword':'Album'},ctx)[0]
                    client.search.assert_called_once();client.catalog.assert_not_called()
                    return hit
            self.assertEqual(search(summary)['match'],'best_guess')
            self.assertNotIn('match',search(dict(summary,maximum_sampling_rate=48)))
            self.assertNotIn('match',search(dict(summary,maximum_bit_depth=16)))
            self.assertNotIn('match',search(dict(summary,maximum_sampling_rate=None)))
            partial=dict(summary,tracks={'total':2,'items':[copy.deepcopy(data['tracks']['items'][0])]})
            self.assertEqual(search(partial)['match'],'best_guess')
            partial['tracks']['items'][0]['maximum_sampling_rate']=96
            self.assertNotIn('match',search(partial))
            partial['tracks']['items'][0]['maximum_sampling_rate']=48
            partial['tracks']['items'][0]['isrc']='USABC2300002'
            self.assertNotIn('match',search(partial))
            def save(d):
                raw=json.dumps(d).encode()
                adapter.cache.save(adapter.connection.snapshot(),AID,raw,{'album_id':AID,'app_id':CFG['app_id'],
                    'http_status':200,'catalog_sha256':hashlib.sha256(raw).hexdigest(),'retrieved_at_utc':'2026-12-07T00:00:00+00:00'})
            save(data)
            hit=search(summary);self.assertEqual(hit['match'],'best_guess');self.assertNotIn('firstIsrc',hit)
            native=local_track(2,tags=[['ALBUMID',AID],['TRACKID','2'],['COMMENT',URL]],source='Qobuz',rate=48000)
            self.assertEqual(search(summary,context(native))['match'],'exact')
            self.assertNotIn('match',search(partial))  # fresh contradiction wins over cached guess
            data['tracks']['items'][0]['isrc']='USABC2300002';save(data)
            self.assertNotIn('match',search(summary))
            # A different account may not borrow the conflicting scoped cache.
            adapter.connection.save_settings({'token':'other-token'})
            self.assertEqual(search(summary)['match'],'best_guess')

    def test_preview_handler_adds_match_without_fetching_more(self):
        svc=OnlineMetadata();data=apple();local=context(local_track(1),local_track(2))
        with patch.object(svc.adapter('apple').client,'catalog',return_value=data) as call:
            r=svc.candidate({'provider':'apple','url':'123'},local)
            self.assertEqual(r['match'],'best_guess');self.assertEqual(r['firstIsrc'],ISRC1);call.assert_called_once()
        with tempfile.TemporaryDirectory() as directory:
            svc=OnlineMetadata(Path(directory));adapter=svc.adapter('qobuz');d=qobuz()
            with patch.object(adapter.cache,'load',return_value=(d,json.dumps(d).encode(),{},'cache')), patch('backend.extensions.catalog.qobuz.Client') as call:
                r=svc.candidate({'provider':'qobuz','url':AID},context(local_track(1),local_track(2,rate=48000)))
                self.assertEqual(r['match'],'best_guess');self.assertEqual(r['rate'],96000);call.assert_not_called()
